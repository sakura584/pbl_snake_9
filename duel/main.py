import typing

from server import run_server
from .strategy import choose_move


def info() -> typing.Dict:
    print("INFO")
    return {
        "apiversion": "1",
        "author": "",
        "color": "#888888",
        "head": "default",
        "tail": "default",
    }


def start(game_state: typing.Dict):
    print("GAME START")


def end(game_state: typing.Dict):
    print("GAME OVER\n")


def move(game_state: typing.Dict) -> typing.Dict:
    """Choose the next move for a Duel Battlesnake."""
    return choose_move(game_state)


if __name__ == "__main__":
    run_server({"info": info, "start": start, "move": move, "end": end})