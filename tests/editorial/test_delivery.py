"""Release tests use disposable files, never the project's real release directory."""
import hashlib
import json
import sys
import tempfile
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from delivery_artifacts import approved_artifact


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='lexicon-shipping-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def write(self, name, data=b'fixture'):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def approval(self, path):
        file = self.write(path)
        return dict(status='approved', appVersion='1.0.0', contentHash='test-content',
                    evidence='Isolated evidence only', artifactFile=path,
                    artifactSha256=hashlib.sha256(file.read_bytes()).hexdigest())

    def approved(self, platform, result):
        return approved_artifact(self.root, platform, result, '1.0.0', 'test-content')

    def test_check_apk_runs_only_the_verifier_with_the_current_content_hash(self):
        spec = spec_from_file_location('delivery', SCRIPTS / 'create-delivery.py')
        delivery = module_from_spec(spec)
        spec.loader.exec_module(delivery)
        apk = self.write('测试包/app debug.apk')
        self.write('src/data/content.json', b'{"hash":"test-content"}')
        with patch.object(delivery, 'ROOT', self.root), patch.object(delivery, 'check_apk') as verify, \
             patch.object(delivery, 'create_delivery') as create, patch('builtins.print'):
            delivery.main(['--check-apk', str(apk)])
            verify.assert_called_once_with(self.root, apk, 'test-content')
            verify.side_effect = ValueError('stale asset')
            with self.assertRaisesRegex(SystemExit, 'stale asset'):
                delivery.main(['--check-apk', str(apk)])
            create.assert_not_called()
        self.assertFalse((self.root / 'release').exists())

    def test_only_approved_platform_file_for_the_same_build_can_ship(self):
        for platform, name in [('windows', 'release/verified/windows.zip'),
                               ('android', 'android/app/build/outputs/apk/release/app-release.apk'),
                               ('android', 'release/android.apk')]:
            result = self.approval(name)
            self.assertEqual(self.approved(platform, result), self.root / name)
            for change in [dict(status='pending'), dict(appVersion='1.0.1'),
                           dict(contentHash='different'), dict(evidence=''),
                           dict(artifactSha256='a' * 64), dict(artifactFile='release/missing.zip')]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    self.approved(platform, result | change)
            (self.root / name).write_bytes(b'changed')
            with self.assertRaises(ValueError):
                self.approved(platform, result)

    def test_approved_copy_is_byte_identical_and_checks_bytes_after_copy(self):
        from delivery_artifacts import copy_approved
        result = self.approval('release/verified/windows.zip')
        dest = self.root / 'staged.zip'
        args = self.root, 'windows', result, '1.0.0', 'test-content', dest
        copy_approved(*args)
        self.assertEqual(dest.read_bytes(), b'fixture')
        with patch('shutil.copyfile', side_effect=lambda src, dst: dst.write_bytes(b'changed')):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                copy_approved(*args)

    def test_debug_unsigned_wrong_platform_and_external_files_are_rejected(self):
        for platform, name in [('android', 'release/windows.zip'), ('windows', 'release/android.apk'),
                               ('android', 'android/app/build/outputs/apk/debug/app-debug.apk'),
                               ('android', 'release/app-release-unsigned.apk'),
                               ('android', 'release/debug/android.apk'),
                               ('windows', 'android/app/build/outputs/windows.zip'),
                               ('windows', 'tmp/windows.zip')]:
            result = self.approval(name)
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.approved(platform, result)
        result = self.approval('release/windows.zip')
        for path in ['release/../release/windows.zip', str(self.root / 'release/windows.zip')]:
            with self.assertRaises(ValueError):
                self.approved('windows', result | dict(artifactFile=path))

    def test_source_allowlist_includes_new_content_and_excludes_private_files(self):
        from source_bundle import source_files
        public = ['package.json', 'android/gradle/wrapper/gradle-wrapper.jar',
                  'android/app/src/main/res/xml/file_paths.xml', 'tests/ui/desktop.spec.ts',
                  'scripts/new-file.py', 'content/editorial/animals.tsv', 'content/groups-v0.7.json',
                  'content/batches/0.7.0.json', 'content/lexical-notes/0.7.0.json',
                  'public/audio/abandon.ogg', 'public/audio/see--2.wav',
                  'public/licenses/dependencies/react-19.3.1-LICENSE']
        private = ['.env', '.env.dev', 'recovery.json', 'credentials.pem', 'user-key.key',
                   'android/signing.properties', 'android/app/google-services.json',
                   'android/app/src/main/assets/public/index.html', 'android/local.properties',
                   'android/release.jks', 'android/release.keystore', 'android/app/build/foo.apk',
                   'release/files.zip', '.toolchain/token.json', 'scripts/.env.py', 'scripts/private-key.py',
                   'node_modules/react/LICENSE', 'docs/backup.json', 'content/editorial/personal.json',
                   'tests/fixtures/词汇日报-学习备份-2026-12-12.json', 'public/audio/unlisted.wav',
                   'public/licenses/dependencies/private.key', 'public/licenses/secret.pem',
                   'content/reports/private.json', 'src/data/backup.json']
        for name in public + private:
            self.write(name)
        manifests = {
            'public/audio/manifest.json': [{'file': 'abandon.ogg'}, {'file': 'see--2.wav'}],
            'public/licenses/dependencies/manifest.json': [{'files': ['react-19.3.1-LICENSE']}],
        }
        for name, data in manifests.items():
            self.write(name, json.dumps(data).encode())
        actual = {item.relative_to(self.root).as_posix() for item in source_files(self.root)}
        self.assertEqual(actual, set(public) | set(manifests))

    def test_manifest_must_not_grant_access_to_other_paths(self):
        from source_bundle import source_files
        self.write('public/audio/manifest.json', b'[{"file":"../private.ogg"}]')
        self.write('public/licenses/dependencies/manifest.json', b'[]')
        self.write('public/private.ogg')
        with self.assertRaises(ValueError):
            list(source_files(self.root))
