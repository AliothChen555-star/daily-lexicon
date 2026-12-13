import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class LexicalModelTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='lexicon-model-')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for script in ('build-content.py', 'study_scope.py', 'audio_assets.py', 'lexical_forms.py'):
            if (ROOT / 'scripts' / script).exists():
                self.write(f'scripts/{script}', (ROOT / 'scripts' / script).read_bytes())

        spellings = ['I', 'read', 'ice cream', 'résumé', 'ice-cream']
        scope = 'word\ttags\n' + ''.join(f'{word.lower()}\tzk\n' for word in spellings)
        self.write('content/scope/ecdict-words.tsv', scope)
        self.write_json('content/scope/source.json', {
            'candidateWords': len(spellings),
            'adoptedSha256': hashlib.sha256(scope.encode('utf-8')).hexdigest(),
        })
        self.write_json('content/pack.json', {
            'version': '0.7.0', 'catalogVersion': '0.7.0', 'id': 'fixture', 'title': 'Fixture',
            'license': 'CC BY-SA 4.0', 'channel': 'development', 'scopeId': 'fixture',
            'notice': 'Isolated test', 'expectedWords': len(spellings),
        })
        self.write_json('content/catalogs/0.1.0.json', {'version': '0.1.0', 'wordIds': ['dl-i']})
        self.write_json('content/batches/0.2.0.json', {
            'version': '0.2.0', 'topics': [{'words': 'I read'}],
        })
        self.write_json('content/batches/0.7.0.json', {
            'version': '0.7.0', 'audioFormat': 'ogg', 'topics': [{'words': spellings[2:]}],
        })
        self.write_json('content/semantic.json', [{
            'id': 'fixture', 'label': 'Fixture', 'subtitle': 'Fixture', 'scenes': [{
                'id': 'fixture-scene', 'label': 'Fixture scene', 'concepts': [{
                    'id': 'fixture-concept', 'label': 'Fixture concept', 'words': spellings,
                }],
            }],
        }])
        self.write('content/editorial/fixture.tsv', ''.join(
            f'{word}|/a/|n.|释义|基础|independent|{word} here::搭配;{word} there::搭配|'
            f'Say {word} here.::例句。|Say {word} there.::例句。\n' for word in spellings
        ))

    def write(self, path, value):
        destination = self.root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(value.encode('utf-8') if isinstance(value, str) else value)

    def write_json(self, path, value):
        self.write(path, json.dumps(value, ensure_ascii=False))

    def build(self):
        return subprocess.run(
            [sys.executable, self.root / 'scripts/build-content.py'],
            cwd=self.root, capture_output=True, encoding='utf-8', timeout=20,
        )

    def test_build_preserves_legacy_cards_and_adds_optional_annotations(self):
        alternate = {'form': 'ice-cream', 'note': '连字符写法。'}
        sense = {'pos': 'v.', 'meaning': '另一个义项', 'ipa': '/a/', 'note': '补充说明。'}
        use = '用法说明。'
        self.write_json('content/lexical-notes/0.7.json', {
            'ice cream': {'variants': [alternate], 'additionalSenses': [sense], 'usageNote': use},
            'read': {'forms': ['过去式 read /red/', '测试补充词形']},
        })
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stderr)
        words = json.loads((self.root / 'src/data/content.json').read_text(encoding='utf-8'))['words']
        self.assertEqual([word['id'] for word in words], ['dl-i', 'dl-read', 'dl-ice cream', 'dl-résumé', 'dl-ice-cream'])
        legacy_i, legacy_read, phrase, accented, hyphenated = words
        self.assertEqual(legacy_i['word'], 'I')
        self.assertEqual(legacy_i['audio'], 'audio/i.wav')
        self.assertEqual(legacy_i['source'], 'daily-lexicon-editorial-0.1')
        self.assertTrue({'variants', 'additionalSenses', 'usageNote'}.isdisjoint(legacy_i))
        self.assertEqual(legacy_read['examples'][0]['audio'], 'audio/read--1.wav')
        self.assertEqual(legacy_read['forms'].count('过去式 read /red/'), 1)
        self.assertEqual(legacy_read['forms'][-1], '测试补充词形')
        self.assertEqual(phrase['word'], 'ice cream')
        self.assertEqual(phrase['variants'], [alternate])
        self.assertEqual(phrase['additionalSenses'], [sense])
        self.assertEqual(phrase['usageNote'], use)
        self.assertEqual(phrase['source'], 'daily-lexicon-editorial-0.7')
        paths = [asset for word in (phrase, accented, hyphenated)
                 for asset in [word['audio'], *(example['audio'] for example in word['examples'])]]
        self.assertEqual(len(set(paths)), 9)
        self.assertTrue(all(path.startswith('audio/') and path.endswith('.ogg') for path in paths))

    def test_rejects_invalid_annotation_fields(self):
        for note in ({'forms': 'plural'}, {'variants': [{'form': ''}]}, {'additionalSenses': [{'pos': 'v.'}]},
                     {'usageNote': 1}, {'extra': 'unknown'}):
            with self.subTest(note=note):
                self.write_json('content/lexical-notes/0.7.json', {'ice cream': note})
                result = self.build()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('0.7.json', result.stderr)
                self.assertIn('ice cream', result.stderr)
