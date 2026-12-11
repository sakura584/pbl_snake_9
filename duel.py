"""One command to run local Duel matches and save a browser report."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

from tools.match_runner import ROOT, resolve_cli, run_match, sha256
from tools.champion import prepare_champion, snapshot_development
from tools.official_board import serve_replay
from tools.report import summarize, write_report, write_script


def main():
    parser = argparse.ArgumentParser(description="11x11 Duel / 500ms / local replay and statistics")
    parser.add_argument("--opponent", choices=['champion'], default="champion", help="Champion is remote origin/main fetched at the start")
    parser.add_argument("--list", action="store_true", help="list available opponents")
    parser.add_argument("--games", type=int, default=100, help="number of attempts (default: 100)")
    parser.add_argument("--seed", type=int, default=20261114, help="first seed; incremented for each match")
    parser.add_argument("--no-browser", action="store_true", help="save results and exit; use replay.py later for the official viewer")
    parser.add_argument("--browser", action="store_true", help="open the saved-match gallery after the batch (default)")
    parser.add_argument("--cli", help="Battlesnake CLI executable path")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--opponent-port", type=int, default=8001)
    parser.add_argument("--game-timeout", type=float, default=120, help="whole-game limit in seconds (error if exceeded)")
    parser.add_argument("--output", type=Path, help="new result directory (must not already exist)")
    args = parser.parse_args()
    if args.list:
        print("champion  : origin/main, fetched once and pinned for the entire batch")
        return 0
    if args.games < 1 or args.game_timeout <= 0:
        parser.error("--games and --game-timeout must be positive")
    if args.browser and args.no_browser:
        parser.error('--browser and --no-browser cannot be combined')
    if not (1 <= args.port <= 65535 and 1 <= args.opponent_port <= 65535) or args.port == args.opponent_port:
        parser.error("server ports must be distinct and between 1 and 65535")
    output = (args.output or ROOT / "results" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")).resolve()
    results = []
    try:
        cli = resolve_cli(args.cli)
        output.mkdir(parents=True, exist_ok=False)
        print('Fetching Champion from origin/main...', flush=True)
        champion_root = output / 'champion-source'
        champion = prepare_champion(champion_root)
        development_root = output / 'development-source'
        development = snapshot_development(development_root)
        metadata = dict(board=[11, 11], rules="standard", timeout_ms=500, cli=str(cli),
                        cli_sha256=sha256(cli), first_seed=args.seed, python=sys.version,
                        development=development, champion=champion,
                        opponent=args.opponent,
                        development_sha256=sha256(development_root / 'duel/main.py'),
                        opponent_sha256=sha256(champion_root / 'duel/main.py'))
        print(f"Champion: origin/main @ {champion['commit']}", flush=True)
        print(f"11x11 standard Duel / 500ms / {args.games} game(s)", flush=True)
        print(f"Results: {output}", flush=True)
        interrupted = False
        try:
            for index in range(args.games):
                result, replay = run_match(cli, args.opponent, args.seed + index,
                                           output / f"game-{index + 1:03d}", args.port,
                                           args.opponent_port, args.game_timeout,
                                           champion_root=champion_root, development_root=development_root)
                write_script(output / result["directory"] / "replay.js", "loadReplay", replay)
                results.append(result)
                print(f"[{index + 1}/{args.games}] seed={result['seed']} {result['outcome'] or 'ERROR'} turns={result['turns']} {result['error'] or ''}", flush=True)
                write_report(output, results, summarize(results, args.games), metadata)
        except KeyboardInterrupt:
            interrupted = True
            print("Interrupted; child processes stopped. Completed games are preserved.")
        finally:
            summary = summarize(results, args.games)
            write_report(output, results, summary, metadata)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"Replay: {output / 'index.html'}")
        print(f'Official saved replay: python replay.py "{output}"')
        if not args.no_browser and not interrupted:
            serve_replay(output)
        return 130 if interrupted else (1 if summary["errors"] else 0)
    except KeyboardInterrupt:
        print('Interrupted before the batch completed.', file=sys.stderr)
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
