import typing

_DIRECTIONS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def _in_bounds(x: int, y: int, width: int, height: int) -> bool:
    return 0 <= x < width and 0 <= y < height


def get_safe_moves(
    game_state: typing.Dict,
) -> typing.Tuple[
    typing.List[str],
    typing.Dict[str, typing.Dict],
    typing.List[str],
]:
    is_move_safe = {"up": True, "down": True, "left": True, "right": True}

    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    snake = game_state["you"]
    body = snake["body"]
    my_head = body[0]
    my_neck = body[1] if len(body) > 1 else my_head
    my_length = snake.get("length", len(body))

    # リンゴの座標
    food_cells = {
        (food["x"], food["y"])
        for food in board.get("food", [])
    }

    next_positions = {
        "up": {"x": my_head["x"], "y": my_head["y"] + 1},
        "down": {"x": my_head["x"], "y": my_head["y"] - 1},
        "left": {"x": my_head["x"] - 1, "y": my_head["y"]},
        "right": {"x": my_head["x"] + 1, "y": my_head["y"]},
    }

    # 自分の体（しっぽ以外）
    occupied_body = {(part["x"], part["y"]) for part in body[:-1]}

    # 相手の体・危険マス・自分が長いときの頭隣接マス
    enemy_occupied = set()
    enemy_danger_cells = set()
    longer_than_cells = set()

    for other in board.get("snakes", []):
        if other.get("id") == snake.get("id"):
            continue

        # 相手の体を記録
        other_body = other.get("body", [])
        if not other_body:
            continue

        for part in other_body:
            enemy_occupied.add((part["x"], part["y"]))

        o_head = other_body[0]
        o_length = other.get("length", len(other_body))

        for dx, dy in _DIRECTIONS.values():
            nx, ny = o_head["x"] + dx, o_head["y"] + dy
            if not _in_bounds(nx, ny, width, height):
                continue

            if o_length >= my_length:
                # 相手が自分と同じか長い：頭隣は危険マス
                enemy_danger_cells.add((nx, ny))
            elif my_length > o_length:
                # 自分の方が長い：頭隣は優先マス
                longer_than_cells.add((nx, ny))

    for move, position in next_positions.items():
        cell = (position["x"], position["y"])
        outside_board = not _in_bounds(cell[0], cell[1], width, height)

        if (
            outside_board
            or cell in occupied_body
            or cell in enemy_occupied
            or cell in enemy_danger_cells
        ):
            is_move_safe[move] = False

    # 逆走
    if my_neck["x"] < my_head["x"]:
        is_move_safe["left"] = False
    elif my_neck["x"] > my_head["x"]:
        is_move_safe["right"] = False
    elif my_neck["y"] < my_head["y"]:
        is_move_safe["down"] = False
    elif my_neck["y"] > my_head["y"]:
        is_move_safe["up"] = False

    safe_moves = [move for move, ok in is_move_safe.items() if ok]

    # safe_moves のうち、相手より長いときの頭隣マスを優先
    priority_moves = [
        move
        for move in safe_moves
        if (next_positions[move]["x"], next_positions[move]["y"])
        in longer_than_cells
    ]

    return safe_moves, next_positions, priority_moves