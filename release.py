"""Verify release provenance and export immutable source from Git."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def verified_revision(root, fetch=True):
    root = Path(root).resolve()
    if Path(git(root, 'rev-parse', '--show-toplevel')).resolve() != root:
        raise RuntimeError('Release directory must be the repository root')
    if git(root, 'branch', '--show-current') != 'main':
        raise RuntimeError('Release only from main')
    if git(root, 'status', '--porcelain'):
        raise RuntimeError('Release requires a clean working tree')
    if fetch:
        subprocess.run(['git', '-C', str(root), 'fetch', '--quiet', 'origin',
                        'refs/heads/main:refs/remotes/origin/main'], check=True)
    revision = git(root, 'rev-parse', 'HEAD')
    if revision != git(root, 'rev-parse', 'refs/remotes/origin/main'):
        raise RuntimeError('Local main must match origin/main')
    return revision


def export_source(root, revision, destination):
    """Archive committed blobs, never a copy of potentially private working files."""
    destination = Path(destination)
    if destination.exists():
        raise RuntimeError('Release destination already exists; use a new directory')
    data = subprocess.check_output(['git', '-C', str(root), 'archive', revision])
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(destination, filter='data')
    files = {p.relative_to(destination).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(destination.rglob('*')) if p.is_file()}
    manifest = {'revision': revision, 'files': files}
    destination.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest


def verify_source(directory, manifest):
    mismatches = []
    for name, expected in manifest['files'].items():
        path = Path(directory) / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            mismatches.append(name)
    if mismatches:
        raise RuntimeError('Release source differs: '+', '.join(mismatches))
