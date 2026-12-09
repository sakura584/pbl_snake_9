import copy
import typing

from .pathfinding import get_strategy_moves

LOOKAHEAD_TURNS = 2

_DIRECTIONS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _simulate_move(
    game_state: typing.Dict,
    move: str,
) -> typing.Optional[typing.Dict]:
    # コピーして進める
    next_state = copy.deepcopy(game_state)
    snake = next_state["you"]
    body = snake["body"]
    head = body[0]
    dx, dy = _DIRECTIONS[move]
    next_head = {
        "x": head["x"] + dx,
        "y": head["y"] + dy,
    }

    next_health = snake["health"] - 1
    food = next_state["board"].get("food", [])
    eaten_food = any(
        cell["x"] == next_head["x"] and cell["y"] == next_head["y"]
        for cell in food
    )
    # 食べたならしっぽを動かさない
    if eaten_food:
        next_health = 100
        next_state["board"]["food"] = [
            cell
            for cell in food
            if not (cell["x"] == next_head["x"] and cell["y"] == next_head["y"])
        ]
        next_body = [next_head] + body
    else:
        next_body = [next_head] + body[:-1]

    # 体力が0になるならダメ
    if next_health <= 0:
        return None

    snake["body"] = next_body
    snake["head"] = next_head
    snake["length"] = len(next_body)
    snake["health"] = next_health
    next_state["turn"] = next_state.get("turn", 0) + 1

    return next_state


def _max_survival_turns(
    game_state: typing.Dict,
    remaining_turns: int,
) -> int:
    """残りターンで生き残れる最大ターン数を返す。"""
    if remaining_turns == 0:
        return 0

    moves, _, _ = get_strategy_moves(game_state)
    if not moves:
        return 0

    # moveを全通り試す
    best_survival = 0
    for move in moves:
        next_state = _simulate_move(game_state, move)
        if next_state is None:
            continue
        survival = 1 + _max_survival_turns(next_state, remaining_turns - 1)
        if survival > best_survival:
            best_survival = survival
    # すすめないなら0、進めるが詰んでるなら1、進めて詰まないなら2
    return best_survival


def choose_move(game_state: typing.Dict) -> typing.Dict:
    """pathfindingで作ったmoves候補をもとに、lookaheadで最終的な1手を決める。"""
    moves, _, priority_moves = get_strategy_moves(game_state)

    if not moves:
        print(f"MOVE {game_state.get('turn', 0)}: No safe moves! Moving down")
        return {"move": "down"}

    best_move = moves[0]
    best_survival = -1

    for move in moves:
        next_state = _simulate_move(game_state, move)
        if next_state is None:
            survival = 0
        else:
            survival = 1 + _max_survival_turns(next_state, LOOKAHEAD_TURNS - 1)

        # 2手先でも詰まないなら採用（優先順のため採用した時点で詰まない＋判定的に良い手）
        if survival > best_survival:
            best_survival = survival
            best_move = move

    print(
        f"MOVE {game_state.get('turn', 0)}: {best_move} "
        f"(survival={best_survival}/{LOOKAHEAD_TURNS}, priority={best_move in priority_moves})"
    )
    return {"move": best_move}