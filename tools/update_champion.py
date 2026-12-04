"""Explicitly snapshot the self-contained development entry point."""
import argparse
import ast
import json
import subprocess

from .match_runner import ROOT, sha256


def main():
    parser = argparse.ArgumentParser(description="Copy duel/main.py into the frozen champion; never change duel/.")
    parser.add_argument("--label", required=True, help="team-approved version name, e.g. week-02")
    args = parser.parse_args()
    source = ROOT / "duel/main.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").split(".")[0] in {"duel", "solo", "opponents"}):
            parser.error("Snapshot requires a self-contained main.py. Copy its helper modules into champion/ and adjust imports manually.")
        if isinstance(node, ast.Import) and any(n.name.split(".")[0] in {"duel", "solo", "opponents"} for n in node.names):
            parser.error("main.py depends on mutable project modules; freeze the full strategy manually.")
    target = ROOT / "opponents/champion/main.py"
    try:
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        revision = None
    # Preserve exactly the bytes being evaluated, including uncommitted edits.
    target.write_bytes(source.read_bytes())
    metadata = dict(label=args.label, source="duel/main.py (working tree)",
                    source_git_head=revision, sha256=sha256(target))
    target.with_name("version.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated champion: {args.label}\nSHA-256: {metadata['sha256']}\nShare opponents/champion/ through your normal Git review process.")


if __name__ == "__main__":
    main()
