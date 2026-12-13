"""The release gate and the delivery step must verify the same bytes."""
import hashlib
import re
import shutil
from pathlib import Path, PureWindowsPath


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def approved_artifact(root, platform, result, version, content_hash):
    """Return the verified file, or fail closed for incomplete or stale evidence."""
    if not isinstance(result, dict) or platform not in ('windows', 'android'):
        raise ValueError('Invalid platform approval')
    name = result.get('artifactFile')
    evidence = result.get('evidence')
    if (result.get('status') != 'approved' or result.get('appVersion') != version
            or result.get('contentHash') != content_hash
            or not isinstance(evidence, str) or len(evidence.strip()) < 10
            or not isinstance(name, str) or not name or '\0' in name):
        raise ValueError(f'{platform}: incomplete or stale artifact approval')
    path = PureWindowsPath(name)
    if path.anchor or '..' in path.parts or ':' in name:
        raise ValueError(f'{platform}: use a project-relative artifact path')
    relative = Path(*path.parts)
    allowed = relative.is_relative_to('release')
    if platform == 'android':
        allowed |= relative.is_relative_to('android/app/build/outputs/apk/release')
        if re.search(r'(^|[/._-])(debug|unsigned)([/._-]|$)', relative.as_posix(), re.I):
            raise ValueError('Android release cannot use a debug or unsigned APK')
    suffix = '.apk' if platform == 'android' else '.zip'
    if not allowed or relative.suffix.lower() != suffix:
        raise ValueError(f'{platform}: expected an approved {suffix} in an output directory')
    artifact = Path(root).resolve() / relative
    try:
        if (not artifact.is_file() or artifact.resolve(strict=True) != artifact
                or sha256(artifact) != result.get('artifactSha256')):
            raise ValueError(f'{platform}: artifact missing, redirected or changed')
    except (OSError, RuntimeError) as error:
        raise ValueError(f'{platform}: cannot read approved artifact') from error
    return artifact


def copy_approved(root, platform, result, version, content_hash, destination):
    source = approved_artifact(root, platform, result, version, content_hash)
    shutil.copyfile(source, destination)
    if sha256(destination) != result['artifactSha256']:
        raise ValueError(f'{platform}: staged artifact SHA-256 does not match approval')
