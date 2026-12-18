"""Manual PR round robin: prepare (with GitHub access), run, then report."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback

from tools.champion import file_hashes, git
from tools.match_runner import resolve_cli, run_match, sha256
from tools.pr_candidates import PullRequests, freeze_candidate, parse_pr_numbers, select_candidates
from tools.report import write_script
from tools.snake_runner import ROOT
from tools.tournament_report import matchups, write_tournament_report


def save_manifest(output, manifest):
    (output / "participants.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def prepare(args):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    manifest = dict(repository=args.repository, games_per_pair=args.games_per_pair,
                    seed=args.seed, participants=[], excluded=[], errors=[], prepared=False)
    try:
        requested = parse_pr_numbers(args.pr_numbers)
        api = PullRequests(args.repository, os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
        select_candidates(api, requested, manifest)
        if args.include_champion:
            manifest["participants"].append(dict(id="champion", name="Champion",
                                                title="main", branch="main", commit=None))
        if len(manifest["participants"]) < 2:
            manifest["errors"].append("At least two eligible candidates are required.")
        if manifest["errors"]:
            return 1
        manifest["harness_commit"] = git(ROOT, "rev-parse", "HEAD").decode().strip()
        manifest["cli_sha256"] = sha256(resolve_cli())
        for candidate in manifest["participants"]:
            freeze_candidate(candidate, output / "sources")
        manifest["prepared"] = True
        return 0
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        manifest["errors"].append(str(error))
        return 1
    finally:
        save_manifest(output, manifest)
        for candidate in manifest["participants"]:
            print(f"{candidate['name']}: {candidate.get('commit')}", flush=True)
        for candidate in manifest["excluded"]:
            print(f"Excluded {candidate['name']}: {candidate['reason']}", flush=True)
        for error in manifest["errors"]:
            print(error, file=sys.stderr)


def failed_game(directory, seed, first, second, reverse_order, error):
    """Preserve any CLI/server logs when one game fails unexpectedly."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "runner-error.log").write_text(traceback.format_exc(), encoding="utf-8")
    result = dict(directory=directory.name, seed=seed, status="error", outcome=None,
                  turns=None, opponent=second["id"], error=str(error),
                  development_name=first["name"], opponent_name=second["name"],
                  reverse_order=reverse_order)
    replay = dict(result=result, frames=[], records={}, endings=[])
    (directory / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    if not (directory / "replay.json").exists():
        (directory / "replay.json").write_text(json.dumps(replay, ensure_ascii=False), encoding="utf-8")
    return result, replay


def run_tournament(output, manifest, cli, port=8000, opponent_port=8001):
    """Run already frozen candidates, with stable roles and alternating CLI order."""
    if not manifest.get("prepared"):
        raise RuntimeError("Candidate preparation has not succeeded.")
    if manifest["cli_sha256"] != sha256(cli):
        raise RuntimeError("CLI changed after preparation.")
    for candidate in manifest["participants"]:
        source = output / "sources" / candidate["id"] / "duel"
        if file_hashes(source) != candidate["files_sha256"]:
            raise RuntimeError(f"{candidate['name']} source changed after preparation.")
    # Never overwrite a previous tournament or merge matches from different runs.
    (output / "matches").mkdir(exist_ok=False)
    total = manifest["games_per_pair"]
    for key, first, second in matchups(manifest["participants"]):
        print(f"{first['name']} vs {second['name']} ({total} games)", flush=True)
        for index in range(total):
            directory = output / "matches" / key / f"game-{index + 1:03d}"
            seed = manifest["seed"] + index
            reverse = index % 2 == 1
            try:
                result, replay = run_match(cli, second["id"], seed, directory, port, opponent_port,
                                           development_root=output / "sources" / first["id"],
                                           opponent_root=output / "sources" / second["id"],
                                           names=(first["name"], second["name"]), reverse_order=reverse)
            except Exception as error:
                result, replay = failed_game(directory, seed, first, second, reverse, error)
            write_script(directory / "replay.js", "loadReplay", replay)
            print(f"[{index + 1}/{total}] seed={seed} {result['outcome'] or 'ERROR'} "
                  f"turns={result['turns']} {result['error'] or ''}", flush=True)
        write_tournament_report(output, manifest)


def run(args):
    output = args.output.resolve()
    manifest = json.loads((output / "participants.json").read_text(encoding="utf-8"))
    if (output / "matches").exists():
        raise RuntimeError("Tournament already started. Use a new output directory or the report command.")
    # Preparation is a separate workflow step. Even a local invocation must
    # not inherit its GitHub API token in the strategy subprocesses.
    os.environ.pop("GH_TOKEN", None)
    os.environ.pop("GITHUB_TOKEN", None)
    code = 0
    try:
        run_tournament(output, manifest, resolve_cli(), args.port, args.opponent_port)
    except KeyboardInterrupt:
        manifest["errors"].append("Tournament interrupted.")
        code = 130
    except (OSError, RuntimeError, ValueError) as error:
        manifest["errors"].append(str(error))
        code = 1
    finally:
        save_manifest(output, manifest)
        summary = write_tournament_report(output, manifest)
    return code or (0 if summary["final"] else 1)


def report(args):
    output = args.output.resolve()
    manifest = json.loads((output / "participants.json").read_text(encoding="utf-8"))
    write_tournament_report(output, manifest)
    markdown = (output / "summary.md").read_text(encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as stream:
            stream.write(markdown)
    else:
        print(markdown)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    selection = commands.add_parser("prepare", help="select PRs and freeze their source")
    selection.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", "sakura584/pbl_snake_9"))
    selection.add_argument("--pr-numbers", default="")
    selection.add_argument("--games-per-pair", type=int, default=100)
    selection.add_argument("--include-champion", action="store_true")
    selection.add_argument("--seed", type=int, default=20261114)
    selection.set_defaults(handler=prepare)
    execution = commands.add_parser("run", help="run the prepared tournament without GitHub access")
    execution.add_argument("--port", type=int, default=8000)
    execution.add_argument("--opponent-port", type=int, default=8001)
    execution.set_defaults(handler=run)
    commands.add_parser("report", help="aggregate stored results, including partial runs").set_defaults(handler=report)
    for command in commands.choices.values():
        command.add_argument("--output", type=Path, default=Path("results/tournament-results"))
    args = parser.parse_args()
    if args.command == "prepare" and (args.games_per_pair < 1 or args.seed < 0
                                      or args.seed + args.games_per_pair - 1 >= 2**63):
        parser.error("Use a positive game count and nonnegative seeds within the CLI's int64 range.")
    if args.command == "run" and (not 1 <= args.port <= 65535
                                  or not 1 <= args.opponent_port <= 65535 or args.port == args.opponent_port):
        parser.error("Server ports must be distinct and between 1 and 65535.")
    try:
        return args.handler(args)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
