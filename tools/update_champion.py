"""Retired manual snapshot command. Champion now always comes from remote main."""
import sys


def main():
    print('Manual Champion updates are retired. Run python duel.py; it fetches and pins origin/main automatically.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
