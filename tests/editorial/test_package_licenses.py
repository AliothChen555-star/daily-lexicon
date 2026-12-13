"""Exercise the two distribution scripts in a disposable project without building Electron."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LICENSES = {
    'GPL-3.0.txt': 'LICENSE',
    'CONTENT-LICENSE.md': 'content/LICENSE.md',
    'ECDICT-LICENSE': 'content/scope/ECDICT-LICENSE',
    'THIRD_PARTY_NOTICES.md': 'THIRD_PARTY_NOTICES.md',
}


class PackageLicenseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='lexicon-license-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ['scripts/collect-licenses.mjs', 'scripts/package-windows.mjs',
                     'README.md', *LICENSES.values()]:
            self.write(name, (ROOT / name).read_bytes())
        self.write('package.json', json.dumps({
            'name': 'daily-lexicon', 'version': '1.0.0-dev.1', 'main': 'electron/main.cjs',
            'dependencies': {'example': '1.0.0'},
        }).encode())
        self.write('node_modules/example/package.json', b'{"name":"example","version":"1.0.0"}')
        self.write('node_modules/example/LICENSE', b'third party license')
        self.write('node_modules/example/NOTICE', b'third party notice')

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)

    def run_script(self, name, *, success=True):
        result = subprocess.run(['node', f'scripts/{name}.mjs'], cwd=self.root,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

    def test_web_and_android_receive_current_licenses_and_dependency_notices(self):
        self.write('public/licenses/THIRD_PARTY_NOTICES.md', b'outdated')
        self.run_script('collect-licenses')
        public = self.root / 'public/licenses'
        for name, source in LICENSES.items():
            with self.subTest(name=name):
                self.assertEqual((public / name).read_bytes(), (self.root / source).read_bytes())
        records = json.loads((public / 'dependencies/manifest.json').read_bytes())
        self.assertCountEqual(records[0]['files'], ['example-1.0.0-LICENSE', 'example-1.0.0-NOTICE'])
        for name in records[0]['files']:
            self.assertEqual((public / 'dependencies' / name).read_bytes(),
                             (self.root / 'node_modules/example' / name.split('-')[-1]).read_bytes())

    def prepare_windows(self):
        self.run_script('collect-licenses')
        shutil.copytree(self.root / 'public', self.root / 'dist')
        self.write('dist/index.html', b'fixture')
        self.write('electron/main.cjs', b'fixture')
        self.write('node_modules/electron/package.json', b'{"version":"40.0.0"}')
        self.write('node_modules/@electron/packager/package.json',
                   b'{"type":"module","exports":"./index.mjs"}')
        self.write('node_modules/@electron/packager/index.mjs', b"""
            import { mkdir, writeFile } from 'node:fs/promises';
            import path from 'node:path';
            export async function packager({ out }) {
              await mkdir(out, { recursive: true });
              await writeFile(path.join(out, 'LICENSE'), 'Copyright Electron contributors');
              await writeFile(path.join(out, 'LICENSES.chromium.html'), 'Chromium notices');
              return [out];
            }
        """)

    def test_windows_keeps_original_electron_license_beside_project_licenses(self):
        self.prepare_windows()
        self.run_script('package-windows')
        package = self.root / 'release/windows'
        self.assertEqual((package / 'LICENSE').read_bytes(), b'Copyright Electron contributors')
        self.assertEqual((package / 'LICENSES.chromium.html').read_bytes(), b'Chromium notices')
        for name, source in LICENSES.items():
            target = 'LICENSE.app.txt' if source == 'LICENSE' else name
            self.assertEqual((package / target).read_bytes(), (self.root / source).read_bytes())

    def test_windows_refuses_a_bundle_with_obsolete_licenses(self):
        self.prepare_windows()
        self.write('dist/licenses/ECDICT-LICENSE', b'outdated')
        self.run_script('package-windows', success=False)
        self.assertFalse((self.root / 'release/windows').exists())

    def test_missing_dependency_license_blocks_collection(self):
        (self.root / 'node_modules/example/LICENSE').unlink()
        self.run_script('collect-licenses', success=False)

    def test_windows_rejects_missing_notices_and_stale_dependency_manifest(self):
        self.prepare_windows()
        dependencies = self.root / 'dist/licenses/dependencies'
        notice = dependencies / 'example-1.0.0-NOTICE'
        notice.unlink()
        self.run_script('package-windows', success=False)
        notice.write_bytes(b'third party notice')
        (dependencies / 'manifest.json').write_bytes(b'[]')
        self.run_script('package-windows', success=False)
        self.assertFalse((self.root / 'release/windows').exists())
