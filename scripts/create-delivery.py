"""Stage a development delivery or copy the exact approved, stable artifacts."""
import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from delivery_artifacts import copy_approved, sha256
from source_bundle import source_files


ROOT = Path(__file__).resolve().parents[1]
NAME = '词汇日报'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def is_stable(version):
    match = re.fullmatch(r'(\d+)\.\d+\.\d+(-[0-9a-zA-Z.-]+)?(?:\+[0-9a-zA-Z.-]+)?', version)
    if not match:
        raise ValueError('Invalid package version')
    return int(match[1]) >= 1 and not match[2]


def check_folder(folder):
    if folder.resolve() != folder:
        raise ValueError(f'Redirected output directory: {folder}')
    folder.mkdir(parents=True, exist_ok=True)


def write_windows_zip(out, destination):
    folder = out / 'windows' / f'{NAME}-win32-x64'
    if not folder.is_dir() or folder.resolve() != folder:
        raise ValueError('Run npm run package:windows first')
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file in sorted(folder.rglob('*')):
            if file.resolve() != file:
                raise ValueError(f'Redirected Windows package file: {file}')
            if file.is_file():
                archive.write(file, Path(NAME) / file.relative_to(folder))


def check_windows(path):
    with zipfile.ZipFile(path) as archive:
        for name in [f'{NAME}.exe', 'resources/app.asar', 'LICENSE', 'LICENSES.chromium.html',
                     'LICENSE.app.txt', 'CONTENT-LICENSE.md', 'ECDICT-LICENSE', 'THIRD_PARTY_NOTICES.md']:
            if not archive.getinfo(f'{NAME}/{name}').file_size:
                raise ValueError(f'Empty Windows package file: {name}')
        if b'Electron' not in archive.read(f'{NAME}/LICENSE'):
            raise ValueError('Windows package is missing the Electron license')
        if archive.testzip() is not None:
            raise ValueError('Windows archive integrity check failed')


def check_apk(root, path, content_hash):
    with zipfile.ZipFile(path) as archive:
        for name in ['AndroidManifest.xml', 'classes.dex', 'assets/public/index.html']:
            if not archive.getinfo(name).file_size:
                raise ValueError(f'Empty Android package file: {name}')
        licenses = root / 'public/licenses'
        required = {'GPL-3.0.txt', 'THIRD_PARTY_NOTICES.md', 'ECDICT-LICENSE', 'CONTENT-LICENSE.md',
                    'dependencies/manifest.json', 'Newsreader-OFL.txt', 'Noto-Serif-SC-OFL.txt',
                    'piper-ljspeech-model-card.txt'}
        for record in read_json(licenses / 'dependencies/manifest.json'):
            for file in record['files']:
                if not re.fullmatch(r'[\w.-]+-(?:license|notice|copying)(?:[.-][\w.-]+)?', file, re.I):
                    raise ValueError('Invalid dependency license filename')
                required.add('dependencies/' + file)
        for name in [*('licenses/' + file for file in sorted(required)), 'audio/manifest.json']:
            if archive.read('assets/public/' + name) != (root / 'public' / name).read_bytes():
                raise ValueError(f'APK includes stale {name}')
        with closing(sqlite3.connect(':memory:')) as db:
            db.deserialize(archive.read('assets/public/lexicon.sqlite'))
            actual = db.execute("SELECT value FROM metadata WHERE key='contentHash'").fetchone()
            if not actual or json.loads(actual[0]) != content_hash:
                raise ValueError('APK includes a different vocabulary database')
        for item in read_json(root / 'public/audio/manifest.json'):
            with archive.open('assets/public/audio/' + item['file']) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != item['sha256']:
                    raise ValueError(f'APK includes stale audio: {item["file"]}')
        if archive.testzip() is not None:
            raise ValueError('Android archive integrity check failed')


def stage_platforms(root, windows, apk, version):
    if is_stable(version):
        from content_core import workspace, release_report
        policy_file = root / 'content/release-policy.json'
        policy = read_json(policy_file)
        report = release_report(workspace(root))
        if not report['ready'] or report['appVersion'] != version or policy != read_json(policy_file):
            raise ValueError('Formal release blocked. Run npm run release:check and complete the pending items.')
        approved = policy['platforms']
        for platform, destination in [('windows', windows), ('android', apk)]:
            copy_approved(root, platform, approved[platform], version, report['contentHash'], destination)
        return {windows.name: approved['windows']['artifactSha256'], apk.name: approved['android']['artifactSha256']}
    write_windows_zip(root / 'release', windows)
    shutil.copyfile(root / 'android/app/build/outputs/apk/debug/app-debug.apk', apk)
    return {}


def create_delivery(root=ROOT, windows_candidate=False):
    root = root.resolve()
    version = read_json(root / 'package.json')['version']
    is_stable(version)  # Validate before using the version as part of a filename.
    out = root / 'release'
    check_folder(out)
    with tempfile.TemporaryDirectory(dir=out, prefix='.staging-') as staging:
        stage = Path(staging)
        windows = stage / f'{NAME}-{version}-Windows-x64.zip'
        if windows_candidate:
            write_windows_zip(out, windows)
            check_windows(windows)
            check_folder(out / 'candidates')
            candidate = windows.replace(out / 'candidates' / windows.name)
            print('Windows candidate for validation:', candidate, sha256(candidate))
            return

        apk = stage / f'{NAME}-{version}-Android.apk'
        source = stage / f'{NAME}-{version}-源码.zip'
        approved = stage_platforms(root, windows, apk, version)
        check_windows(windows)
        check_apk(root, apk, read_json(root / 'src/data/content.json')['hash'])
        with zipfile.ZipFile(source, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for file in source_files(root):
                archive.write(file, Path('daily-lexicon') / file.relative_to(root))
        with zipfile.ZipFile(source) as archive:
            if archive.testzip() is not None:
                raise ValueError('Source archive integrity check failed')

        records = []
        for file in [windows, apk, source]:
            checksum = sha256(file)
            if file.name in approved and checksum != approved[file.name]:
                raise ValueError(f'Approved artifact SHA-256 changed: {file.name}')
            records.append({'file': file.name, 'bytes': file.stat().st_size, 'sha256': checksum})
        checksums = json.dumps(records, ensure_ascii=False, indent=2) + '\n'
        for name in ['SHA256.json', f'SHA256-{version}.json']:
            (stage / name).write_text(checksums, encoding='utf-8', newline='\n')
        shutil.copyfile(root / 'README.md', stage / '使用说明.md')
        shutil.copyfile(root / 'docs/验证记录.md', stage / '验证记录.md')
        for record in records:
            file = (stage / record['file']).replace(out / record['file'])
            if sha256(file) != record['sha256']:
                raise ValueError(f'Final SHA-256 mismatch: {file.name}')
            print(file.name, round(record['bytes'] / 1048576, 1), 'MB', flush=True)
        for file in stage.iterdir():
            file.replace(out / file.name)


def main(argv=None):
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--windows-candidate', action='store_true', help='Prepare a Windows ZIP for validation only')
    mode.add_argument('--check-apk', type=Path, metavar='PATH', help='Check embedded APK assets without staging a delivery')
    args = parser.parse_args(argv)
    try:
        if args.check_apk is not None:
            check_apk(ROOT, args.check_apk, read_json(ROOT / 'src/data/content.json')['hash'])
            print('Verified APK assets:', args.check_apk)
        else:
            create_delivery(windows_candidate=args.windows_candidate)
    except (ValueError, KeyError, OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == '__main__':
    main()
