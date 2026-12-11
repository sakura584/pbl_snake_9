"""Replay an already saved match in the official Battlesnake viewer."""
import argparse
from pathlib import Path
import sys

from tools.official_board import serve_replay


def main():
    parser = argparse.ArgumentParser(description='Replay saved results using the official Battlesnake board (no new game).')
    parser.add_argument('path', type=Path, help='results/BATCH or results/BATCH/game-001')
    parser.add_argument('--no-browser', action='store_true', help='print the URL without opening a browser')
    args = parser.parse_args()
    try:
        serve_replay(args.path, open_browser=not args.no_browser)
        return 0
    except (OSError, ValueError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
