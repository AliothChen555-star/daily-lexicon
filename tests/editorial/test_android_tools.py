"""Exercise Android preflight with disposable SDK/JDK placeholders, never Gradle."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SHELL = shutil.which('pwsh') or shutil.which('powershell')


@unittest.skipUnless(SHELL, 'PowerShell required for Android preflight')
class AndroidToolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='lexicon-android-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / 'scripts').mkdir()
        (self.root / 'android').mkdir()
        for script in (ROOT / 'scripts').glob('*android*.ps1'):
            shutil.copyfile(script, self.root / 'scripts' / script.name)
        self.jdk = self.root / 'java 21'
        self.sdk = self.root / '安卓 SDK'
        for file in [self.jdk / 'bin/java.exe', self.jdk / 'bin/javac.exe',
                     self.sdk / 'platforms/android-36/android.jar',
                     self.sdk / 'build-tools/36.0.0/aapt2.exe',
                     self.sdk / 'build-tools/36.0.0/zipalign.exe',
                     self.sdk / 'build-tools/36.0.0/apksigner.bat',
                     self.sdk / 'cmdline-tools/latest/bin/sdkmanager.bat']:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        (self.jdk / 'release').write_text('JAVA_VERSION="21.0.9"\n', encoding='ascii')
        self.local = self.root / 'android/local.properties'

    def preflight(self, *args, script='build-android.ps1', success=True):
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(('DAILY_LEXICON_', 'ANDROID_', 'JAVA_HOME'))}
        result = subprocess.run([SHELL, '-NoProfile', '-NonInteractive', '-File',
                                 str(self.root / 'scripts' / script), '-CheckOnly', *args],
                                cwd=self.root, env=env, capture_output=True, timeout=25)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_explicit_paths_and_existing_unicode_local_properties_survive(self):
        original = ('# Keep these settings\r\nsdk.dir=' + self.sdk.as_posix() +
                    '\r\ncustom=保留这个字段\r\n').encode()
        self.local.write_bytes(original)
        self.preflight('-JavaHome', self.jdk, '-AndroidHome', self.sdk)
        self.assertEqual(self.local.read_bytes(), original)
        self.preflight('-JavaHome', self.jdk)
        self.assertEqual(self.local.read_bytes(), original)

    def test_paths_json_and_sdk_install_preflight_do_not_create_config_or_keys(self):
        tools = self.root / '.toolchain'
        tools.mkdir()
        (tools / 'paths.json').write_text(json.dumps({'java': str(self.jdk), 'android': str(self.sdk)}))
        self.preflight()
        self.preflight(script='install-android-tools.ps1')
        self.assertFalse(self.local.exists())
        self.assertEqual(list(self.root.rglob('*.keystore')), [])

    def test_release_without_signing_inputs_and_wrong_jdk_fail_before_build(self):
        args = ['-JavaHome', self.jdk, '-AndroidHome', self.sdk]
        output = self.preflight(*args, '-BuildType', 'Release', success=False)
        self.assertIn(b'DAILY_LEXICON_KEYSTORE', output)
        (self.jdk / 'release').write_text('JAVA_VERSION="24"\n', encoding='ascii')
        self.assertIn(b'JDK 21', self.preflight(*args, success=False))
        self.assertFalse(self.local.exists())

    def test_signed_apk_also_requires_an_asset_check(self):
        # Stub the native executables so neither Gradle nor a real signing key is used.
        for path in [self.root / 'android/gradlew.bat', self.sdk / 'build-tools/36.0.0/apksigner.bat']:
            path.write_bytes(b'@echo off\r\nexit /b 0\r\n' if os.name == 'nt' else b'#!/bin/sh\nexit 0\n')
            path.chmod(0o755)
        apk = self.root / 'android/app/build/outputs/apk/debug/app-debug.apk'
        apk.parent.mkdir(parents=True)
        (self.root / 'scripts/create-delivery.py').write_text("""
import sys
from pathlib import Path
assert sys.argv[1] == '--check-apk'
if Path(sys.argv[2]).read_bytes() != b'valid':
    raise SystemExit('stale asset')
""")
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(('DAILY_LEXICON_', 'ANDROID_', 'JAVA_HOME'))}
        env['PYTHON'] = sys.executable
        for data, success in [(b'invalid', False), (b'valid', True)]:
            apk.write_bytes(data)
            result = subprocess.run([SHELL, '-NoProfile', '-NonInteractive', '-File',
                                     str(self.root / 'scripts/build-android.ps1'),
                                     '-JavaHome', self.jdk, '-AndroidHome', self.sdk],
                                    cwd=self.root, env=env, capture_output=True, timeout=25)
            self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
            if not success:
                self.assertIn(b'stale asset', result.stdout + result.stderr)
