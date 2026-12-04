from contextlib import contextmanager, ExitStack
import copy
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request

from duel import main as daichi

ROOT = Path(__file__).resolve().parent.parent


def state():
    me = dict(id="a", name="Daichi", health=80, length=3,
              body=[dict(x=1, y=1), dict(x=1, y=0), dict(x=0, y=0)], head=dict(x=1, y=1))
    enemy = dict(id="b", name="Solo", health=80, length=3,
                 body=[dict(x=8, y=8), dict(x=8, y=9), dict(x=9, y=9)], head=dict(x=8, y=8))
    return dict(turn=0, game={"id": "duel-test"}, you=me,
                board=dict(width=11, height=11, snakes=[me, enemy], food=[dict(x=5, y=5)], hazards=[]))


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def temporary_directory():
    directory = tempfile.TemporaryDirectory()
    try:
        yield Path(directory.name)
    finally:
        # Windows may briefly retain a terminated venv process's log handle.
        deadline = time.monotonic() + 2
        while True:
            try:
                directory.cleanup()
                break
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.05)


@contextmanager
def running_server(module, port, log_path):
    env = {**os.environ, "PORT": str(port), "FLASK_DEBUG": "0"}
    options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
               else {"start_new_session": True})
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen([sys.executable, "-m", module], cwd=ROOT, env=env,
                                   stdout=log, stderr=subprocess.STDOUT, **options)
        try:
            opener = build_opener(ProxyHandler({}))
            deadline = time.monotonic() + 15
            while True:
                if process.poll() is not None:
                    raise AssertionError(log_path.read_text(encoding="utf-8", errors="replace"))
                try:
                    with opener.open(f"http://127.0.0.1:{port}/", timeout=.3) as response:
                        metadata = json.load(response)
                    break
                except (URLError, OSError):
                    if time.monotonic() >= deadline:
                        raise AssertionError(f"Server did not become ready: {log_path}")
                    time.sleep(.05)
            yield metadata
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
            process.wait()


class StrategyTests(unittest.TestCase):
    def test_move_preserves_input_and_supports_food_and_attack_modes(self):
        for health, longer in ((80, False), (10, False), (80, True)):
            with self.subTest(health=health, longer=longer):
                value = state()
                value["you"]["health"] = health
                if longer:
                    value["you"].update(length=5, head=dict(x=1, y=4),
                                        body=[dict(x=1, y=y) for y in range(4, -1, -1)])
                before = copy.deepcopy(value)
                self.assertIn(daichi.move(value)["move"], ("up", "down", "left", "right"))
                self.assertEqual(value, before)

    def test_no_import_dependency_on_mutable_solo_strategy(self):
        with patch("solo.common.get_safe_moves", side_effect=AssertionError("Solo dependency")):
            self.assertIn(daichi.move(state())["move"], ("up", "down", "left", "right"))

    def test_final_request_after_opponent_death(self):
        value = state()
        value["board"]["snakes"] = [value["you"]]
        self.assertIn(daichi.move(value)["move"], ("up", "down", "left", "right"))

    def test_only_available_direction(self):
        value = state()
        value["you"].update(head=dict(x=0, y=0),
                            body=[dict(x=0, y=0), dict(x=0, y=1), dict(x=1, y=1)])
        self.assertEqual(daichi.move(value)["move"], "right")


class ServerTests(unittest.TestCase):
    def test_module_entry_point_and_all_http_routes(self):
        port = free_port()
        with temporary_directory() as directory:
            with running_server("duel.main", port, directory / "server.log") as metadata:
                self.assertEqual(metadata["apiversion"], "1")
                self.assertEqual(metadata["author"], "Daichi-Hirota")
                opener = build_opener(ProxyHandler({}))
                for event in ("start", "move", "end"):
                    request = Request(f"http://127.0.0.1:{port}/{event}",
                                      data=json.dumps(state()).encode(), headers={"Content-Type": "application/json"})
                    with opener.open(request, timeout=2) as response:
                        self.assertEqual(response.status, 200)
                        if event == "move":
                            self.assertIn(json.load(response)["move"], ("up", "down", "left", "right"))

    def test_three_actual_duel_matches_against_existing_solo(self):
        name = "battlesnake.exe" if os.name == "nt" else "battlesnake"
        cli = ROOT / name
        if not cli.is_file():
            found = shutil.which(name)
            if not found:
                self.skipTest("Install the Battlesnake CLI to run real-match verification")
            cli = Path(found)
        port, other_port = free_port(), free_port()
        while port == other_port:
            other_port = free_port()
        with temporary_directory() as directory:
            with ExitStack() as stack:
                stack.enter_context(running_server("duel.main", port, directory / "daichi.log"))
                stack.enter_context(running_server("solo.main", other_port, directory / "solo.log"))
                for seed in (20261114, 20261115, 20261116):
                    with self.subTest(seed=seed):
                        output = directory / f"{seed}.jsonl"
                        result = subprocess.run([str(cli), "play", "--name", "Daichi", "--url", f"http://127.0.0.1:{port}",
                                                 "--name", "Solo", "--url", f"http://127.0.0.1:{other_port}",
                                                 "--width", "11", "--height", "11", "--gametype", "standard",
                                                 "--timeout", "500", "--seed", str(seed), "--delay", "0", "--duration", "0",
                                                 "--output", str(output)], capture_output=True, text=True, timeout=60)
                        logs = result.stdout + result.stderr
                        self.assertEqual(result.returncode, 0, logs)
                        self.assertNotIn("WARN", logs)
                        self.assertNotIn("ERROR", logs)
                        exported = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
                        first = next(entry for entry in exported if "board" in entry)
                        self.assertEqual((first["board"]["width"], first["board"]["height"]), (11, 11))
                        self.assertEqual(len(first["board"]["snakes"]), 2)
                        self.assertEqual(first["game"]["timeout"], 500)
                        self.assertEqual(first["game"]["ruleset"]["name"], "standard")
                        self.assertIn("winnerId", exported[-1])


if __name__ == "__main__":
    unittest.main()
