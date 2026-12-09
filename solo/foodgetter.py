import random
import typing

from .common import get_safe_moves
from .pathfinding import find_path_move

_DIRECTIONS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _in_bounds(x: int, y: int, width: int, height: int) -> bool:
    return 0 <= x < width and 0 <= y < height


def _can_continue_from(
    game_state: typing.Dict,
    next_cell: typing.Tuple[int, int],
) -> bool:
    """1手先（next_cell）へ進んだあと、次の4方向で進めるマスが1つ以上あるか確認する。"""
    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    snake = game_state["you"]
    body = snake["body"]
    my_length = snake.get("length", len(body))

    # next_cell へ1マス進んだ後の自分の体（しっぽは1マス進む想定で末尾以外をブロック）
    sim_body = [{"x": next_cell[0], "y": next_cell[1]}] + body[:-1]
    my_blocked = {(p["x"], p["y"]) for p in sim_body[:-1]}

    enemy_blocked = set()
    enemy_danger = set()
    for other in board.get("snakes", []):
        if other.get("id") == snake.get("id"):
            continue
        o_body = other.get("body", [])
        if not o_body:
            continue
        for part in o_body:
            enemy_blocked.add((part["x"], part["y"]))
        o_head = o_body[0]
        o_length = other.get("length", len(o_body))
        if o_length >= my_length:
            for dx, dy in _DIRECTIONS.values():
                nx, ny = o_head["x"] + dx, o_head["y"] + dy
                if _in_bounds(nx, ny, width, height):
                    enemy_danger.add((nx, ny))

    blocked = my_blocked | enemy_blocked | enemy_danger

    for dx, dy in _DIRECTIONS.values():
        nx, ny = next_cell[0] + dx, next_cell[1] + dy
        if not _in_bounds(nx, ny, width, height):
            continue
        if (nx, ny) not in blocked:
            return True

    return False


def choose_foodgetter_move(game_state: typing.Dict) -> typing.Dict:
    """
    commonの候補、優先とpathfindingの経路探索を受け取り、
    1. 1手先を見て無理（次が進めない）なら消す
    2. 優先手（priority_moves）があれば優先
    3. なければリンゴを優先
    """
    safe_moves, next_positions, priority_moves = get_safe_moves(game_state)
    turn = game_state.get("turn", 0)

    if not safe_moves:
        print(f"MOVE {turn}: No safe moves! Moving down")
        return {"move": "down"}

    # 1
    viable_moves = [
        move
        for move in safe_moves
        if _can_continue_from(
            game_state,
            (next_positions[move]["x"], next_positions[move]["y"]),
        )
    ]
    candidates = viable_moves if viable_moves else safe_moves

    # 2
    preferred = [move for move in candidates if move in priority_moves]
    if preferred:
        chosen = preferred[0]
        print(f"MOVE {turn}: {chosen} (priority)")
        return {"move": chosen}

    # 3
    food_cells = {
        (food["x"], food["y"])
        for food in game_state["board"].get("food", [])
    }
    if food_cells:
        path_move = find_path_move(
            game_state,
            candidates,
            food_cells,
            avoid_food=False,
        )
        if path_move is not None:
            print(f"MOVE {turn}: {path_move} (food path)")
            return {"move": path_move}

        # 経路が取れない場合はリンゴに最も近い候補を選ぶ
        nearest_dist = min(
            abs(next_positions[m]["x"] - fx) + abs(next_positions[m]["y"] - fy)
            for m in candidates
            for fx, fy in food_cells
        )
        closest_moves = [
            m
            for m in candidates
            if min(
                abs(next_positions[m]["x"] - fx) + abs(next_positions[m]["y"] - fy)
                for fx, fy in food_cells
            )
            == nearest_dist
        ]
        chosen = random.choice(closest_moves)
        print(f"MOVE {turn}: {chosen} (nearest food)")
        return {"move": chosen}

    chosen = random.choice(candidates)
    print(f"MOVE {turn}: {chosen} (fallback)")
    return {"move": chosen}