"""An otherwise valid app cannot be delivered with stale attribution."""
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('delivery', SCRIPTS / 'create-delivery.py')
delivery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(delivery)


class ApkLicenses(unittest.TestCase):
    def test_changed_licenses_fail_before_database_validation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'public/licenses'
            (folder / 'dependencies').mkdir(parents=True)
            names = ['GPL-3.0.txt', 'THIRD_PARTY_NOTICES.md', 'CONTENT-LICENSE.md',
                     'ECDICT-LICENSE', 'dependencies/manifest.json', 'dependencies/an-LICENSE',
                     'Newsreader-OFL.txt', 'Noto-Serif-SC-OFL.txt', 'piper-ljspeech-model-card.txt']
            for name in names:
                (folder / name).write_bytes(b'test-license')
            (folder / 'dependencies/manifest.json').write_text(
                json.dumps([{'files':['an-LICENSE']}]), encoding='utf-8')
            for stale in names:
                with self.subTest(stale=stale):
                    apk = root / 'candidate.apk'
                    with zipfile.ZipFile(apk, 'w') as archive:
                        for member in ['AndroidManifest.xml', 'classes.dex', 'assets/public/index.html']:
                            archive.writestr(member, b'app')
                        for name in names:
                            archive.writestr('assets/public/licenses/' + name,
                                             b'outdated' if name == stale else (folder / name).read_bytes())
                    with self.assertRaisesRegex(ValueError, 'stale licenses/'):
                        delivery.check_apk(root, apk, 'unused')
