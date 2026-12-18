"""Freeze the current remote main without checking out or changing local code."""
import hashlib
import io
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import zipfile

from .snake_runner import ROOT


def git(repository, *args):
    try:
        return subprocess.check_output(["git", *args], cwd=repository, stderr=subprocess.PIPE, timeout=120)
    except (OSError, subprocess.SubprocessError) as error:
        detail = getattr(error, "stderr", b"") or b""
        raise RuntimeError(f"Git {' '.join(args)} failed. {detail.decode('utf-8', errors='replace').strip()}") from error


def file_hashes(directory):
    return {str(path.relative_to(directory)).replace('\\', '/'): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(directory).rglob('*'))
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc'}


def export_revision(destination, revision, repository=ROOT, duel_only=False):
    """Export a pinned commit without modifying the current working tree."""
    repository, destination = Path(repository), Path(destination)
    paths = ('duel',) if duel_only else ()
    archive = git(repository, 'archive', '--format=zip', revision, *paths)
    destination.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(archive)) as snapshot:
        for entry in snapshot.infolist():
            path = PurePosixPath(entry.filename)
            if path.is_absolute() or '..' in path.parts or '\\' in entry.filename:
                raise RuntimeError('Unsafe path in Champion snapshot')
        snapshot.extractall(destination)
    if not (destination / 'duel/main.py').is_file():
        raise RuntimeError(f'Commit {revision} has no duel/main.py')
    return file_hashes(destination / 'duel')


def prepare_champion(destination, repository=ROOT):
    """Fetch once and export the entire remote main at that SHA."""
    git(repository, 'fetch', '--no-tags', 'origin', 'main')
    revision = git(repository, 'rev-parse', 'FETCH_HEAD^{commit}').decode().strip()
    hashes = export_revision(destination, revision, repository)
    return dict(remote='origin', branch='main', commit=revision,
                files_sha256=hashes)


def snapshot_development(destination, source=ROOT / 'duel'):
    """Include uncommitted files and freeze them for this batch."""
    destination = Path(destination)
    shutil.copytree(source, destination / 'duel', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    return dict(source='working tree duel/ (including uncommitted edits)',
                files_sha256=file_hashes(destination / 'duel'))
