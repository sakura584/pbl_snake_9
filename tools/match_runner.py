"""Run one CLI match; usable from the local command and future CI/benchmarks."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from .snake_runner import ROOT, check_port, snake_server, stop

OPPONENTS = {"random": "opponents.random_bot", "champion": "opponents.champion.main"}
WIDTH = HEIGHT = 11
TIMEOUT_MS = 500


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve_cli(explicit=None):
    name = "battlesnake.exe" if os.name == "nt" else "battlesnake"
    candidate = Path(explicit).expanduser().resolve() if explicit else ROOT / name
    if not candidate.is_file() and not explicit:
        found = shutil.which(name)
        if found:
            candidate = Path(found)
    if not candidate.is_file():
        raise RuntimeError(f"Battlesnake CLI not found: {candidate}. Install it or pass --cli PATH.")
    return candidate


def read_records(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def run_match(cli, opponent, seed, directory, port=8000, opponent_port=8001, game_timeout=120,
              champion_root=None, development_root=None, *, opponent_root=None,
              names=None, reverse_order=False):
    """Save raw artifacts and return (result, replay). Errors never become wins/losses."""
    if champion_root is not None and opponent_root is not None:
        raise ValueError('Specify only one opponent source.')
    opponent_root = opponent_root if opponent_root is not None else champion_root
    development_name, opponent_name = names or ("development", "opponent")
    if development_name == opponent_name:
        raise ValueError('Snake names must be distinct.')
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    result = dict(seed=seed, opponent=opponent, status="error", outcome=None, turns=None,
                  error=None, directory=directory.name)
    if names is not None:
        result.update(development_name=development_name, opponent_name=opponent_name,
                      reverse_order=reverse_order)
    if opponent == 'champion' and opponent_root is None:
        raise ValueError('Champion must be a pinned remote-main snapshot; run duel.py to fetch it.')
    if port == opponent_port:
        raise ValueError("The two server ports must differ.")
    registrations = [(development_name, port), (opponent_name, opponent_port)]
    if reverse_order:
        registrations.reverse()
    command = [str(cli), "play"]
    for name, server_port in registrations:
        command.extend(["--name", name, "--url", f"http://127.0.0.1:{server_port}"])
    command.extend([
               "--width", str(WIDTH), "--height", str(HEIGHT), "--gametype", "standard",
               "--timeout", str(TIMEOUT_MS), "--seed", str(seed), "--delay", "0", "--duration", "0",
               "--foodSpawnChance", "15", "--minimumFood", "1",
               "--output", str(directory / "cli.jsonl")])
    result["command"] = command
    started = time.perf_counter()
    try:
        check_port(port)
        check_port(opponent_port)
        with ExitStack() as stack:
            for role, module, server_port, color, source_root in (
                ("development", "duel.main", port, "#38bdf8", development_root),
                ("opponent", "duel.main" if opponent_root else OPPONENTS[opponent],
                 opponent_port, "#fb923c", opponent_root),
            ):
                options = {"source_root": source_root} if source_root else {}
                stack.enter_context(snake_server(module, server_port, directory / f"{role}.log",
                                                directory / f"{role}.jsonl", seed, color, **options))
            with (directory / "cli.log").open("w", encoding="utf-8") as log:
                options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                           else {"start_new_session": True})
                process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, **options)
                try:
                    code = process.wait(timeout=game_timeout)
                finally:
                    stop(process)
            if code:
                raise RuntimeError(f"CLI exited with code {code}; see cli.log")
        exported = read_records(directory / "cli.jsonl")
        if not exported or "winnerId" not in exported[-1]:
            raise RuntimeError("CLI did not export a completed game; see cli.log")
        frames = [entry for entry in exported if "board" in entry]
        if not frames:
            raise RuntimeError("CLI did not export any board frames")
        final = exported[-1]
        if not final["isDraw"] and final["winnerName"] not in (development_name, opponent_name):
            raise RuntimeError("CLI returned an unexpected winner name")
        outcome = "draw" if final["isDraw"] else (
            "win" if final["winnerName"] == development_name else "loss")
        result.update(status="completed", outcome=outcome, turns=frames[-1]["turn"])
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        result["error"] = str(error)
        frames = []
        if (directory / "cli.jsonl").exists():
            try:
                frames = [entry for entry in read_records(directory / "cli.jsonl") if "board" in entry]
            except ValueError:
                pass
    result["elapsed_seconds"] = time.perf_counter() - started
    records = {role: read_records(directory / f"{role}.jsonl") for role in ("development", "opponent")}
    # CLI may continue using a previous move after an HTTP failure. Exclude such
    # matches from strategic win rates, and preserve their replay and logs.
    cli_log = (directory / "cli.log").read_text(encoding="utf-8", errors="replace") if (directory / "cli.log").exists() else ""
    issues = [entry for entries in records.values() for entry in entries if entry["error"]]
    if result["status"] == "completed" and (issues or "WARN" in cli_log or "ERROR" in cli_log):
        result.update(status="error", outcome=None, error="HTTP/strategy warning; inspect cli.log and server logs")
    for role, entries in records.items():
        result[f"{role}_decision_ms"] = [entry["elapsed_ms"] for entry in entries if entry["event"] == "move"]
    # The API's final 'you' retains the eliminated snake's body. Keep it for
    # displaying the actual death position, even though board.snakes omits it.
    endings = [entry["state"] for entries in records.values() for entry in entries if entry["event"] == "end"]
    if result["status"] == "completed" and len(endings) != 2:
        result.update(status="error", outcome=None, error="Missing /end recording; inspect server logs")
    replay = dict(result=result, frames=frames, records=records, endings=endings)
    (directory / "replay.json").write_text(json.dumps(replay, ensure_ascii=False), encoding="utf-8")
    if result['status'] == 'completed':
        from .official_board import convert_replay
        board = convert_replay(replay)
        (directory / 'official.json').write_text(json.dumps(board, ensure_ascii=False), encoding='utf-8')
    (directory / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, replay
