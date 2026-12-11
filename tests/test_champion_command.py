from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import Mock, patch

from tools.snake_runner import ROOT
from test_local_duel import temporary_directory


class CommandTests(unittest.TestCase):
    def test_default_100_uses_one_pinned_champion_and_opens_saved_gallery(self):
        main = runpy.run_path(str(ROOT / 'duel.py'))['main']

        def prepare(path):
            (path / 'duel').mkdir(parents=True)
            (path / 'duel/main.py').write_text('def move(state): return {"move": "up"}\n', encoding='utf-8')
            return dict(commit='a' * 40, remote='origin', branch='main')

        calls = []

        def match(cli, opponent, seed, directory, *args, **kwargs):
            calls.append((opponent, seed, kwargs['champion_root'], kwargs['development_root']))
            directory.mkdir()
            result = dict(directory=directory.name, seed=seed, status='completed',
                          opponent=opponent, outcome='loss', turns=1, error=None)
            return result, dict(result=result, frames=[], endings=[], records={})

        prepared, gallery = Mock(side_effect=prepare), Mock()
        with temporary_directory() as temp:
            output = Path(temp) / 'run'
            with patch.object(sys, 'argv', ['duel.py', '--output', str(output)]), \
                 patch.dict(main.__globals__, {'prepare_champion': prepared, 'run_match': match, 'serve_replay': gallery}), \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertEqual(prepared.call_count, 1)
            self.assertEqual(len(calls), 100)
            self.assertEqual(len({row[2] for row in calls}), 1)
            self.assertEqual(len({row[3] for row in calls}), 1)
            self.assertEqual(calls[-1][1] - calls[0][1], 99)
            summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
            self.assertEqual(summary['summary']['completed'], 100)
            self.assertEqual(summary['metadata']['champion']['commit'], 'a' * 40)
            gallery.assert_called_once_with(output)

    def test_fetch_failure_does_not_start_a_match(self):
        main = runpy.run_path(str(ROOT / 'duel.py'))['main']
        match = Mock()
        with temporary_directory() as temp:
            with patch.object(sys, 'argv', ['duel.py', '--no-browser', '--output', str(Path(temp) / 'run')]), \
                 patch.dict(main.__globals__, {'prepare_champion': Mock(side_effect=RuntimeError('fetch failed')), 'run_match': match}), \
                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main(), 1)
        match.assert_not_called()
