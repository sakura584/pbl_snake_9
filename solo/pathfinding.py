from collections import deque
import typing

from .common import get_safe_moves

_DIRECTIONS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def point(cell: typing.Dict) -> typing.Tuple[int, int]:
    """Convert a coordinate dictionary into an (x, y) tuple."""
    return cell["x"], cell["y"]


def find_path_move(
    game_state: typing.Dict,
    safe_moves: typing.List[str],
    targets: typing.Set[typing.Tuple[int, int]],
    avoid_food: bool = False,
) -> typing.Optional[str]:
    """自分と相手の体・危険マスを避けつつ targets への最短経路の最初の手を返す。"""
    if not safe_moves or not targets:
        return None

    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    snake = game_state["you"]
    body = [point(part) for part in snake["body"]]
    my_length = snake.get("length", len(body))

    food = {point(cell) for cell in board.get("food", [])}

    # 自分の体（しっぽ以外）、相手の体、自分以上の相手の頭隣を障害物扱い
    blocked = set(body[:-1])

    for other in board.get("snakes", []):
        if other.get("id") == snake.get("id"):
            continue
        o_body = [point(p) for p in other.get("body", [])]
        if not o_body:
            continue
        blocked.update(o_body)
        o_length = other.get("length", len(o_body))
        if o_length >= my_length:
            ox, oy = o_body[0]
            for dx, dy in _DIRECTIONS.values():
                nx, ny = ox + dx, oy + dy
                if 0 <= nx < width and 0 <= ny < height:
                    blocked.add((nx, ny))

    if avoid_food:
        blocked.update(food)

    # 目的地自体は通行可能にする
    blocked -= targets

    queue = deque([(body[0], None)])
    visited = {body[0]}

    while queue:
        cell, first_move = queue.popleft()

        if cell in targets and first_move is not None:
            return first_move

        for move, (dx, dy) in _DIRECTIONS.items():
            if first_move is None and move not in safe_moves:
                continue

            target = (cell[0] + dx, cell[1] + dy)
            inside_board = 0 <= target[0] < width and 0 <= target[1] < height
            if inside_board and target not in blocked and target not in visited:
                visited.add(target)
                queue.append((target, first_move or move))

    return None


def get_strategy_moves(
    game_state: typing.Dict,
) -> typing.Tuple[typing.List[str], typing.Dict[str, typing.Dict], typing.List[str]]:
    """
    common の結果とリンゴへの経路探索をもとに、
    優先度順に並べた候補手リスト moves を返す。
    """
    safe_moves, next_positions, priority_moves = get_safe_moves(game_state)
    if not safe_moves:
        return [], next_positions, []

    food_cells = {
        (food["x"], food["y"])
        for food in game_state["board"].get("food", [])
    }
    food_move = find_path_move(
        game_state,
        safe_moves,
        food_cells,
        avoid_food=False,
    )

    def min_food_dist(pos: typing.Dict[str, int]) -> int:
        if not food_cells:
            return 9999
        return min(
            abs(pos["x"] - fx) + abs(pos["y"] - fy)
            for fx, fy in food_cells
        )

    def move_priority(move: str) -> int:
        score = 0
        if move in priority_moves:
            score += 1000
        if move == food_move:
            score += 200
        score -= min_food_dist(next_positions[move]) * 10
        return score

    ordered_moves = sorted(safe_moves, key=move_priority, reverse=True)
    return ordered_moves, next_positions, priority_moves