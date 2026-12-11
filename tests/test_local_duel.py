import copy
from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from werkzeug.test import Client
from werkzeug.wrappers import Response

from duel.main import move
from opponents.common import safe_moves
from opponents.random_bot import move as random_move
from tools.match_runner import ROOT, read_records, resolve_cli, run_match, sha256
from tools.report import describe, summarize, write_script
from tools.snake_runner import check_port, snake_server
from server import create_app


def state():
    me = dict(id="a", health=80, length=3, body=[dict(x=1, y=1), dict(x=1, y=0), dict(x=0, y=0)])
    other = dict(id="b", health=80, length=3, body=[dict(x=3, y=3), dict(x=3, y=4), dict(x=4, y=4)])
    for snake in (me, other):
        snake["head"] = snake["body"][0]
    return dict(turn=4, game={"id": "test"}, you=me,
                board=dict(width=11, height=11, snakes=[me, other], food=[dict(x=7, y=7)], hazards=[]))


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def temporary_directory():
    directory = tempfile.TemporaryDirectory()
    try:
        yield directory.name
    finally:
        deadline = time.monotonic() + 2
        while True:
            try:
                directory.cleanup()
                break
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.05)


class StrategyTests(unittest.TestCase):
    def test_no_input_mutation_and_no_neck_collision(self):
        original = state()
        before = copy.deepcopy(original)
        for strategy in (move, random_move):
            self.assertIn(strategy(original)["move"], safe_moves(original))
        self.assertEqual(original, before)
        self.assertNotIn("down", safe_moves(original))

    def test_equal_head_collision_is_avoided_when_possible(self):
        value = state()
        value["board"]["snakes"][1]["body"][0] = dict(x=1, y=3)
        self.assertNotIn("up", safe_moves(value))

    def test_random_policy_reproducible_without_uuids(self):
        value = state()
        with patch.dict(os.environ, {"MATCH_SEED": "42"}):
            chosen = random_move(value)
            value["game"]["id"] = "another-uuid"
            self.assertEqual(chosen, random_move(value))

    def test_trapped_snake_returns_valid_fallback(self):
        value = state()
        value["board"].update(width=1, height=1)
        self.assertIn(random_move(value)["move"], ("up", "down", "left", "right"))

    def test_legacy_champion_fixture_is_unchanged(self):
        metadata = json.loads((ROOT / "opponents/champion/version.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["sha256"], sha256(ROOT / "opponents/champion/main.py"))


class ReportTests(unittest.TestCase):
    def test_known_statistics(self):
        data = describe([1, 2, 3, 4])
        self.assertEqual(data["mean"], 2.5)
        self.assertEqual(data["median"], 2.5)
        self.assertEqual(data["p95"], 3.8499999999999996)
        self.assertAlmostEqual(data["std_population"], 1.11803398875)
        self.assertIsNone(describe([1])["std_sample"])
        self.assertIsNone(describe([]))

    def test_errors_excluded_and_no_division_by_zero(self):
        valid = dict(status="completed", outcome="win", turns=10)
        invalid = dict(status="error", outcome=None, turns=999)
        summary = summarize([valid, invalid], 2)
        self.assertEqual(summary["win_rate"], 1)
        self.assertEqual(summary["turns"]["mean"], 10)
        self.assertEqual(summary["errors"], 1)
        self.assertIsNone(summarize([], 100)["win_rate"])

    def test_script_payload_cannot_close_script(self):
        with temporary_directory() as temp:
            path = Path(temp) / "replay.js"
            write_script(path, "loadReplay", {"text": "</script>\u2028"})
            self.assertNotIn("</script>", path.read_text(encoding="utf-8"))


class ProcessTests(unittest.TestCase):
    def test_existing_solo_handlers_work_with_shared_routes(self):
        from solo import main as solo
        app = create_app({name: getattr(solo, name) for name in ("info", "start", "move", "end")})
        client = Client(app, Response)
        self.assertEqual(client.get("/").get_json()["apiversion"], "1")
        value = state()
        self.assertEqual(client.post("/start", json=value).status_code, 200)
        self.assertIn(client.post("/move", json=value).get_json()["move"], ("up", "down", "left", "right"))
        self.assertEqual(client.post("/end", json=value).status_code, 200)

    def test_http_connection_is_actually_reused(self):
        port = free_port()
        with temporary_directory() as temp:
            directory = Path(temp)
            with snake_server("opponents.random_bot", port, directory / "log", directory / "record", 1, "#888888"):
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    connection.request("GET", "/")
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    response.read()
                    first_socket = connection.sock
                    connection.request("GET", "/")
                    connection.getresponse().read()
                    self.assertIsNotNone(first_socket)
                    self.assertIs(connection.sock, first_socket)
                finally:
                    connection.close()

    def test_keyboard_interrupt_stops_cli_and_both_servers(self):
        cli = resolve_cli()
        original = subprocess.Popen
        launched = []

        def launch(command, **kwargs):
            child = original(command, **kwargs)
            launched.append(child)
            if command[0] == str(cli):
                real_wait = child.wait

                def interrupted_wait(timeout=None):
                    if timeout == 120:
                        raise KeyboardInterrupt()
                    return real_wait(timeout=timeout)

                child.wait = interrupted_wait
            return child

        first, second = free_port(), free_port()
        while first == second:
            second = free_port()
        with temporary_directory() as temp:
            with patch("tools.match_runner.subprocess.Popen", side_effect=launch):
                with self.assertRaises(KeyboardInterrupt):
                    run_match(cli, "random", 42, Path(temp) / "match", first, second)
        self.assertEqual(len(launched), 3)
        self.assertTrue(all(child.poll() is not None for child in launched))
        check_port(first)
        check_port(second)

    def test_missing_cli_is_actionable(self):
        with self.assertRaisesRegex(RuntimeError, "CLI not found"):
            resolve_cli(ROOT / "missing-cli-for-test")

    def test_busy_port_is_rejected(self):
        with socket.socket() as sock:
            sock.bind(("0.0.0.0", 0))
            sock.listen()
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                check_port(sock.getsockname()[1])

    def test_failed_server_is_stopped(self):
        port = free_port()
        with temporary_directory() as temp:
            directory = Path(temp)
            with self.assertRaisesRegex(RuntimeError, "exited"):
                with snake_server("not_a_real_snake_module", port, directory / "server.log", directory / "records.jsonl", 1, "#888888"):
                    self.fail("Invalid module should not become ready")
        check_port(port)

    def test_keyboard_interrupt_stops_server(self):
        port = free_port()
        with temporary_directory() as temp:
            directory = Path(temp)
            with self.assertRaises(KeyboardInterrupt):
                with snake_server("opponents.random_bot", port, directory / "server.log", directory / "records.jsonl", 1, "#888888") as process:
                    raise KeyboardInterrupt()
            self.assertIsNotNone(process.poll())
        check_port(port)

    def test_actual_match_conditions_export_and_cleanup(self):
        first, second = free_port(), free_port()
        while first == second:
            second = free_port()
        with temporary_directory() as temp:
            directory = Path(temp) / "match"
            # Both roles use the same orange strategy; the runner must still
            # give them different colors in the actual saved game state.
            result, replay = run_match(resolve_cli(), "champion", 42, directory, first, second,
                                       champion_root=ROOT)
            self.assertEqual(result["status"], "completed", result["error"])
            self.assertIn(result["outcome"], ("win", "loss", "draw"))
            start = next(e["state"] for e in replay["records"]["development"] if e["event"] == "start")
            self.assertEqual((start["board"]["width"], start["board"]["height"]), (11, 11))
            self.assertEqual(len(start["board"]["snakes"]), 2)
            colors = {snake["name"]: snake["customizations"]["color"]
                      for snake in start["board"]["snakes"]}
            self.assertEqual(colors, {"development": "#38bdf8", "opponent": "#fb923c"})
            self.assertEqual(start["game"]["timeout"], 500)
            self.assertEqual(start["game"]["ruleset"]["name"], "standard")
            self.assertEqual(len(replay["endings"]), 2)
            self.assertIn("winnerId", read_records(directory / "cli.jsonl")[-1])
        check_port(first)
        check_port(second)

    def test_whole_game_timeout_stops_both_servers(self):
        first, second = free_port(), free_port()
        while first == second:
            second = free_port()
        with temporary_directory() as temp:
            result, _ = run_match(resolve_cli(), "random", 42, Path(temp) / "match", first, second, .001)
            self.assertEqual(result["status"], "error")
            self.assertIsNone(result["outcome"])
        check_port(first)
        check_port(second)


if __name__ == "__main__":
    unittest.main()
