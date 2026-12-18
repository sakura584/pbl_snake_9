import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from urllib.request import urlopen

from test_local_duel import free_port, temporary_directory
from test_remote_champion import git, repository
from tools.champion import file_hashes
from tools.match_runner import resolve_cli, sha256
from tools.official_board import board_server
from tools.pr_candidates import PullRequests, freeze_candidate, parse_pr_numbers, select_candidates
from tools.tournament_report import write_tournament_report
from tournament import run_tournament


REPO = "team/project"


def pr(number, **overrides):
    value = dict(number=number, title=f"Candidate {number}", user={"login": "member"},
                 state="open", draft=False, labels=[{"name": "duel-candidate"}],
                 head=dict(ref=f"candidate-{number}", sha=f"{number:040x}", repo={"full_name": REPO}),
                 base=dict(ref="main", sha="a" * 40), changed_files=1)
    value.update(overrides)
    return value


class FakeAPI:
    repository = REPO

    def __init__(self, prs, files):
        self.prs = {p["number"]: p for p in prs}
        self.files = files

    def get(self, path, **query):
        return copy.deepcopy(self.prs[int(path.split("/")[1])])

    def pages(self, path, **query):
        if path == "pulls":
            return [copy.deepcopy(p) for p in self.prs.values() if p["state"] == "open"]
        return self.files[int(path.split("/")[1])]


def manifest():
    return dict(participants=[], excluded=[], errors=[], games_per_pair=2, seed=42, prepared=False)


class SelectionTests(unittest.TestCase):
    def test_only_ready_labeled_prs_with_duel_python_changes(self):
        fork = pr(6)
        fork["head"]["repo"]["full_name"] = "another/project"
        other_base = pr(7)
        other_base["base"]["ref"] = "develop"
        api = FakeAPI([pr(1), pr(2, labels=[]), pr(3, draft=True), pr(4),
                       pr(5, state="closed"), fork, other_base, pr(8), pr(9)],
                      {1: [{"filename": "duel/main.py"}], 4: [{"filename": "tests/test_local_duel.py"}],
                       8: [{"filename": "duel/helper.py"}], 9: [{"filename": "duel/LICENSE"}]})
        result = manifest()
        select_candidates(api, None, result)
        self.assertEqual([p["number"] for p in result["participants"]], [1, 8])
        self.assertEqual({p["number"] for p in result["excluded"]}, {2, 3, 4, 6, 7, 9})
        self.assertEqual(result["errors"], [])

    def test_explicit_prs_still_have_to_meet_conditions(self):
        api = FakeAPI([pr(1), pr(2, state="closed"), pr(3, labels=[])],
                      {1: [{"filename": "duel/main.py"}]})
        result = manifest()
        select_candidates(api, parse_pr_numbers("2,3,2"), result)
        self.assertEqual(result["participants"], [])
        self.assertEqual(len(result["errors"]), 2)
        self.assertIn("closed", result["errors"][0])
        self.assertIn("missing", result["errors"][1])
        with self.assertRaises(ValueError):
            parse_pr_numbers("1,invalid")

    def test_selection_fails_if_pr_changes_during_file_listing(self):
        api = FakeAPI([pr(1)], {1: [{"filename": "duel/main.py"}]})
        changed = pr(1)
        changed["head"]["sha"] = "b" * 40
        with patch.object(api, "get", side_effect=[pr(1), changed]):
            result = manifest()
            select_candidates(api, None, result)
        self.assertEqual(result["participants"], [])
        self.assertIn("changed during", result["errors"][0])

    def test_pagination_reads_all_pages(self):
        api = PullRequests(REPO)
        api.get = Mock(side_effect=[list(range(100)), [100]])
        self.assertEqual(list(api.pages("pulls", state="open")), list(range(101)))
        self.assertEqual(api.get.call_args_list[-1].kwargs["page"], 2)

    def test_freeze_uses_pr_head_and_detects_ref_updates(self):
        with temporary_directory() as temp:
            root = Path(temp)
            remote, client = repository(root)
            (remote / "extra.py").write_text("x = 1", encoding="utf-8")
            git(remote, "add", "extra.py")
            git(remote, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-m", "extra")
            commit = git(remote, "rev-parse", "HEAD")
            git(remote, "update-ref", "refs/pull/1/head", commit)
            candidate = dict(id="pr-1", name="PR #1", number=1, commit=commit)
            freeze_candidate(candidate, root / "sources", repository=client)
            snapshot = root / "sources/pr-1"
            self.assertTrue((snapshot / "duel/helper.py").is_file())
            self.assertFalse((snapshot / "extra.py").exists())
            self.assertEqual(file_hashes(snapshot / "duel"), candidate["files_sha256"])
            git(remote, "update-ref", "refs/pull/1/head", "HEAD^")
            with self.assertRaisesRegex(RuntimeError, "changed after selection"):
                freeze_candidate(candidate, root / "other-sources", repository=client)
            self.assertEqual((client / "duel/main.py").read_text(), "uncommitted development\n")


class TournamentTests(unittest.TestCase):
    def create_sources(self, output, cli):
        data = manifest()
        data.update(prepared=True, cli_sha256=sha256(cli))
        for index, direction in enumerate(("up", "down", "left"), 1):
            candidate = dict(id=f"pr-{index}", name=f"PR #{index}", commit=f"{index:040x}")
            directory = output / "sources" / candidate["id"] / "duel"
            directory.mkdir(parents=True)
            (directory / "__init__.py").write_text("", encoding="utf-8")
            (directory / "main.py").write_text(
                f'def move(state): return {{"move": "{direction}"}}\n'
                'def info(): return {"color": "#fb923c", "apiversion": "1"}\n', encoding="utf-8")
            candidate["files_sha256"] = file_hashes(directory)
            data["participants"].append(candidate)
        return data

    def test_real_three_candidate_round_robin_and_official_replay(self):
        cli = resolve_cli()
        port, other = free_port(), free_port()
        while port == other:
            other = free_port()
        with temporary_directory() as temp:
            output = Path(temp)
            data = self.create_sources(output, cli)
            run_tournament(output, data, cli, port, other)
            summary = write_tournament_report(output, data)
            self.assertTrue(summary["final"], summary)
            self.assertEqual(summary["completed"], 6)
            self.assertEqual(len(summary["matchups"]), 3)
            self.assertTrue(all(row["completed"] == 4 for row in summary["standings"]))
            for pair in summary["matchups"]:
                directory = output / pair["directory"]
                for index in (1, 2):
                    game = directory / f"game-{index:03d}"
                    replay = json.loads((game / "replay.json").read_text(encoding="utf-8"))
                    result = replay["result"]
                    registered_names = [result["command"][i + 1] for i, arg in enumerate(result["command"])
                                        if arg == "--name"]
                    expected = [result["development_name"], result["opponent_name"]]
                    self.assertEqual(registered_names, expected if index == 1 else expected[::-1])
                    board = json.loads((game / "official.json").read_text(encoding="utf-8"))
                    colors = {s["Name"]: s["Color"] for s in board["events"][0]["Data"]["Snakes"]}
                    self.assertEqual(colors, {expected[0]: "#38bdf8", expected[1]: "#fb923c"})
                    final = json.loads((game / "cli.jsonl").read_text(encoding="utf-8").splitlines()[-1])
                    if not final["isDraw"]:
                        self.assertEqual(result["outcome"], "win" if final["winnerName"] == expected[0] else "loss")
            with board_server(output / "matches/pr-1-vs-pr-2") as server:
                with urlopen(server.engine, timeout=2) as response:
                    html = response.read().decode("utf-8")
                self.assertIn("水色＝PR #1", html)
                self.assertIn("オレンジ＝PR #2", html)

    def test_error_and_unplayed_games_keep_rankings_provisional(self):
        with temporary_directory() as temp:
            output = Path(temp)
            data = manifest()
            data.update(prepared=True, participants=[dict(id="pr-1", name="PR #1"),
                                                     dict(id="pr-2", name="PR #2"),
                                                     dict(id="pr-3", name="PR #3")])
            pair = output / "matches/pr-1-vs-pr-2"
            for i, (status, outcome) in enumerate((("completed", "win"), ("error", None)), 1):
                game = pair / f"game-{i:03d}"
                game.mkdir(parents=True)
                (game / "result.json").write_text(json.dumps(
                    dict(status=status, outcome=outcome, turns=10, seed=i, directory=game.name,
                         development_decision_ms=[1, 2], opponent_decision_ms=[3, 4])), encoding="utf-8")
            result = write_tournament_report(output, data)
            self.assertFalse(result["final"])
            self.assertEqual((result["requested"], result["completed"], result["errors"]), (6, 1, 1))
            self.assertEqual(result["standings"][0]["win_rate"], 1)
            self.assertIsNone(result["standings"][-1]["win_rate"])
            self.assertIn("暫定結果", (output / "summary.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
