import base64
import hashlib
from http.server import ThreadingHTTPServer
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from fixtures import make_fixture
from content_core import atomic_json, digest, read_json, workspace
from test_production import server_module


# A 0.3-second mono Opus stream encoded by FFmpeg from synthetic silence.
OGG_OPUS = base64.b64decode(
    'T2dnUwACAAAAAAAAAADzdFfrAAAAAOEKwvIBE09wdXNIZWFkAQE4AcBdAAAAAABPZ2dT'
    'AAAAAAAAAAAAAPN0V+sBAAAAbBTHQgE8T3B1c1RhZ3MMAAAATGF2ZjYzLjYuMTAwAQAA'
    'ABwAAABlbmNvZGVyPUxhdmM2My44LjEwMSBsaWJvcHVzT2dnUwAEeDkAAAAAAADzdFfr'
    'AgAAAILILMMQEBIREREREREREREREREREWgL5ME27MWNjElIQlcxeWhoB8lyJ+FE6lXx8'
    'MDRDH+g2DBoB8l5yMlXwKISI/pHXzJcSGgHyXnIyVfAohIj+kdfMlxIaAfJecjJV8Ci'
    'EiP6R18yXEhoB8l5yMlXwKISI/pHXzJcSGgHyXnIyVfAohIj+kdfMlxIaAfJecjJV8Ci'
    'EiP6R18yXEhoB8l5yMlXwKISI/pHXzJcSGgHyXnIyVfAohIj+kdfMlxIaAfJecjJV8Ci'
    'EiP6R18yXEhoB8l5yMlXwKISI/pHXzJcSGgHyXnIyVfAohIj+kdfMlxIaAfJecjJV8Ci'
    'EiP6R18yXEhoB8l5yMlXwKISI/pHXzJcSGgHyXnIyVfAohIj+kdfMlxI'
)


class AudioAssetsTests(unittest.TestCase):
    def test_names_keep_legacy_ascii_and_encode_punctuation_without_collisions(self):
        from audio_assets import asset_path, audio_filename

        self.assertEqual(asset_path('I', 'wav'), 'audio/i.wav')
        self.assertEqual(asset_path('café', 'ogg', 1), 'audio/x_636166c3a9--1.ogg')
        self.assertEqual(asset_path('by-law', 'ogg'), 'audio/x_62792d6c6177.ogg')
        self.assertEqual(asset_path('by law', 'ogg'), 'audio/x_6279206c6177.ogg')
        self.assertEqual(asset_path('con', 'ogg'), 'audio/x_636f6e.ogg')
        for path in ('audio/../a.wav', 'audio/con.wav', 'audio/x_61.ogg', 'audio/x_ff.ogg', 'audio/x_abcdef.oga', 'a.wav'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                audio_filename(path)
        self.assertEqual(audio_filename('audio/x_636166c3a9--1.ogg'), 'x_636166c3a9--1.ogg')

    def test_ogg_duration_uses_end_granule_minus_pre_skip_and_rejects_truncation(self):
        from audio_assets import audio_duration

        self.assertAlmostEqual(audio_duration(OGG_OPUS, '.ogg'), 0.3)
        for malformed in (OGG_OPUS[:-2], OGG_OPUS.replace(b'OpusHead', b'TestHead', 1), OGG_OPUS[:-1] + b'\0'):
            with self.subTest(size=len(malformed)), self.assertRaises(ValueError):
                audio_duration(malformed, '.ogg')

    def test_workspace_accepts_mixed_formats_and_checks_the_manifest_duration(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_fixture(Path(temp))
            data_path = root / 'src/data/content.json'
            data = read_json(data_path)
            data['words'][0]['audio'] = 'audio/see.ogg'
            data['hash'] = digest({key: value for key, value in data.items() if key != 'hash'})
            atomic_json(data_path, data)
            (root / 'public/audio/see.ogg').write_bytes(OGG_OPUS)
            manifest_path = root / 'public/audio/manifest.json'
            manifest = read_json(manifest_path)
            row = next(item for item in manifest if item['file'] == 'see.wav')
            row.update(file='see.ogg', sha256=hashlib.sha256(OGG_OPUS).hexdigest(), seconds=0.3)
            atomic_json(manifest_path, manifest)
            self.assertEqual(workspace(root)['audioIssues'], [])
            row['seconds'] = 0.31
            atomic_json(manifest_path, manifest)
            self.assertIn('audio-format-or-duration', [issue['issue'] for issue in workspace(root)['audioIssues']])

    def test_wav_checks_old_overrides_and_declared_synthesis_settings(self):
        from audio_assets import matching_wav_synthesis

        phones = list('ɹˈiːd.')
        legacy = {'synthesisText': 'reed.', 'phonemes': [phones]}
        self.assertTrue(matching_wav_synthesis(legacy, 'reed.', phones))
        self.assertFalse(matching_wav_synthesis(legacy, 'reed.', list('ɹˈɛd.')))
        self.assertFalse(matching_wav_synthesis({**legacy, 'phonemeOverride': phones}, 'reed.', None))
        self.assertFalse(matching_wav_synthesis({**legacy, 'phonemizer': 'en-gb'}, 'reed.', phones))

    def test_workspace_rejects_stale_wav_synthesis_even_when_file_hash_matches(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_fixture(Path(temp))
            path = root / 'public/audio/manifest.json'
            self.assertEqual(workspace(root)['audioIssues'], [])
            original = read_json(path)
            for field, value in [('phonemeOverride', ['x']), ('synthesisText', 'sea.'), ('phonemizer', 'en-gb')]:
                with self.subTest(field=field):
                    manifest = [{**row, field: value} if row['file'] == 'see.wav' else row for row in original]
                    atomic_json(path, manifest)
                    self.assertIn('audio-missing-or-changed', [i['issue'] for i in workspace(root)['audioIssues']])

    def test_explicit_synthesis_override_requeues_only_the_changed_clip(self):
        generator_path = Path(__file__).resolve().parents[2] / 'scripts/generate-audio.py'
        spec = spec_from_file_location('lexicon_audio_generator', generator_path)
        generator = module_from_spec(spec)
        with patch.dict(sys.modules, {spec.name: generator}):
            spec.loader.exec_module(generator)

        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            expected = list('ɐpˈɑːɹtmənt.')
            content = {'words': [{
                'word': 'apt.', 'audio': 'audio/x_6170742e.ogg', 'source': 'test',
                'synthesisText': 'apartment.', 'audioPhonemes': expected,
                'examples': [{'en': 'I found the apt. in May.', 'synthesisText': 'I found the apartment in May.', 'audio': 'audio/x_6170742e--1.ogg'}],
            }]}
            saved = {}
            for name, text, synthesis_text in [
                ('x_6170742e.ogg', 'apt..', 'apt..'),
                ('x_6170742e--1.ogg', 'I found the apt. in May.', 'I found the apartment in May.'),
            ]:
                (directory / name).write_bytes(OGG_OPUS)
                saved[name] = {
                    'file': name, 'text': text, 'synthesisText': synthesis_text, 'seconds': 0.3,
                    'sha256': hashlib.sha256(OGG_OPUS).hexdigest(),
                }
            _, pending = generator.scan_targets(content, directory, saved)
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0].text, 'apt..')
            self.assertEqual(pending[0].synthesis_text, 'apartment.')
            self.assertEqual(pending[0].override, expected)

    def test_editorial_serves_canonical_opus_filenames_and_correct_media_type(self):
        with tempfile.TemporaryDirectory() as temp:
            root = make_fixture(Path(temp))
            (root / 'public/audio/x_636166c3a9--1.ogg').write_bytes(OGG_OPUS)
            with ThreadingHTTPServer(('127.0.0.1', 0), server_module.handler_for(root, 'test')) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f'http://127.0.0.1:{server.server_port}/audio/'
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                try:
                    with opener.open(base + 'x_636166c3a9--1.ogg', timeout=2) as response:
                        self.assertEqual(response.headers.get_content_type(), 'audio/ogg')
                        self.assertEqual(response.read(), OGG_OPUS)
                    with opener.open(base + 'see.wav', timeout=2) as response:
                        self.assertEqual(response.headers.get_content_type(), 'audio/wav')
                    for route in ('x_61.ogg', '%2e%2e%2fmanifest.json', '%5csee.wav', 'missing.ogg'):
                        with self.subTest(route=route), self.assertRaises(urllib.error.HTTPError) as error:
                            opener.open(base + route, timeout=2)
                        with error.exception as response:
                            self.assertEqual(response.code, 404)
                finally:
                    server.shutdown()
                    thread.join()
