import typing

from .pathfinding import get_strategy_moves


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
    turn = game_state.get("turn", 0)
    ordered_moves, _, _ = get_strategy_moves(game_state)

    if ordered_moves:
        chosen = ordered_moves[0]
        print(f"MOVE {turn}: {chosen}")
        return {"move": chosen}

    print(f"MOVE {turn}: No safe moves! Moving down")
    return {"move": "down"}


if __name__ == "__main__":
    from server import run_server

    run_server({"info": info, "start": start, "move": move, "end": end})