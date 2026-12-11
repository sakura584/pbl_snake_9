from pathlib import Path
import subprocess
import unittest

from tools.champion import prepare_champion, snapshot_development
from tools.snake_runner import snake_server
from test_local_duel import free_port, temporary_directory
from urllib.request import build_opener, ProxyHandler, Request
import json


def git(directory, *args):
    return subprocess.check_output(['git', *args], cwd=directory, stderr=subprocess.PIPE).decode().strip()


def repository(directory):
    remote, client = directory / 'remote', directory / 'client'
    remote.mkdir()
    client.mkdir()
    git(remote, 'init', '--initial-branch=main')
    (remote / 'duel').mkdir()
    (remote / 'duel/__init__.py').write_text('', encoding='utf-8')
    (remote / 'duel/main.py').write_text('from .helper import direction\ndef move(state): return {"move": direction}\n', encoding='utf-8')
    (remote / 'duel/helper.py').write_text('direction = "left"\n', encoding='utf-8')
    git(remote, 'add', 'duel')
    git(remote, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-m', 'initial')
    git(client, 'init', '--initial-branch=development')
    git(client, 'remote', 'add', 'origin', str(remote))
    (client / 'duel').mkdir()
    (client / 'duel/main.py').write_text('uncommitted development\n', encoding='utf-8')
    return remote, client


class ChampionTests(unittest.TestCase):
    def test_fetch_freezes_entire_source_and_preserves_working_tree(self):
        with temporary_directory() as temp:
            root = Path(temp)
            remote, client = repository(root)
            destination = root / 'snapshot'
            metadata = prepare_champion(destination, repository=client)
            self.assertEqual(metadata['commit'], git(remote, 'rev-parse', 'HEAD'))
            self.assertEqual((destination / 'duel/helper.py').read_text(), 'direction = "left"\n')
            self.assertEqual(git(client, 'symbolic-ref', '--short', 'HEAD'), 'development')
            self.assertEqual((client / 'duel/main.py').read_text(), 'uncommitted development\n')
            (remote / 'duel/helper.py').write_text('direction = "right"\n', encoding='utf-8')
            git(remote, 'add', 'duel/helper.py')
            git(remote, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-m', 'next')
            self.assertNotEqual(metadata['commit'], git(remote, 'rev-parse', 'HEAD'))
            self.assertEqual((destination / 'duel/helper.py').read_text(), 'direction = "left"\n')
            next_metadata = prepare_champion(root / 'next-snapshot', repository=client)
            self.assertEqual(next_metadata['commit'], git(remote, 'rev-parse', 'HEAD'))

    def test_fetch_failure_never_falls_back_to_cached_main(self):
        with temporary_directory() as temp:
            root = Path(temp)
            _, client = repository(root)
            prepare_champion(root / 'old', repository=client)
            git(client, 'remote', 'set-url', 'origin', str(root / 'missing-remote'))
            with self.assertRaisesRegex(RuntimeError, 'fetch'):
                prepare_champion(root / 'new', repository=client)
            self.assertFalse((root / 'new').exists())

    def test_development_includes_uncommitted_helpers_and_is_fixed(self):
        with temporary_directory() as temp:
            root = Path(temp)
            source = root / 'working-duel'
            source.mkdir()
            (source / 'main.py').write_text('draft', encoding='utf-8')
            (source / 'new_helper.py').write_text('untracked helper', encoding='utf-8')
            (source / '__pycache__').mkdir()
            (source / '__pycache__/ignored.pyc').write_bytes(b'not source')
            metadata = snapshot_development(root / 'fixed', source=source)
            (source / 'main.py').write_text('new draft', encoding='utf-8')
            self.assertEqual((root / 'fixed/duel/main.py').read_text(), 'draft')
            self.assertIn('new_helper.py', metadata['files_sha256'])
            self.assertFalse((root / 'fixed/duel/__pycache__').exists())

    def test_snapshot_imports_its_own_helper_in_a_real_server(self):
        with temporary_directory() as temp:
            root = Path(temp)
            _, client = repository(root)
            snapshot = root / 'snapshot'
            prepare_champion(snapshot, repository=client)
            port = free_port()
            with snake_server('duel.main', port, root / 'server.log', root / 'record.jsonl', 1, '#fff', source_root=snapshot):
                request = Request(f'http://127.0.0.1:{port}/move', data=b'{}', headers={'Content-Type': 'application/json'})
                with build_opener(ProxyHandler({})).open(request, timeout=2) as response:
                    self.assertEqual(json.load(response), {'move': 'left'})

    def test_snapshot_project_modules_do_not_reuse_harness_imports(self):
        with temporary_directory() as temp:
            root = Path(temp)
            remote, client = repository(root)
            (remote / 'server.py').write_text('DIRECTION = "right"\n', encoding='utf-8')
            (remote / 'tools').mkdir()
            (remote / 'tools/__init__.py').write_text('HEALTHY = True\n', encoding='utf-8')
            (remote / 'duel/main.py').write_text('from server import DIRECTION\nfrom tools import HEALTHY\ndef move(state): return {"move": DIRECTION if HEALTHY else "down"}\n', encoding='utf-8')
            git(remote, 'add', 'duel/main.py', 'server.py', 'tools')
            git(remote, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-m', 'root helpers')
            snapshot = root / 'snapshot'
            prepare_champion(snapshot, repository=client)
            port = free_port()
            with snake_server('duel.main', port, root / 'server.log', root / 'record.jsonl', 1, '#fff', source_root=snapshot):
                request = Request(f'http://127.0.0.1:{port}/move', data=b'{}', headers={'Content-Type': 'application/json'})
                with build_opener(ProxyHandler({})).open(request, timeout=2) as response:
                    self.assertEqual(json.load(response), {'move': 'right'})
