import typing

DIRECTIONS: typing.Dict[str, typing.Tuple[int, int]] = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def point(cell: typing.Dict) -> typing.Tuple[int, int]:
    """Convert a coordinate dict into an (x, y) tuple."""
    return cell["x"], cell["y"]


def in_bounds(x: int, y: int, width: int, height: int) -> bool:
    """Return True if (x, y) is inside the board."""
    return 0 <= x < width and 0 <= y < height


def get_enemy(game_state: typing.Dict) -> typing.Optional[typing.Dict]:
    """Return the opponent snake in a Duel game, if present."""
    my_id = game_state["you"]["id"]
    for snake in game_state["board"].get("snakes", []):
        if snake["id"] != my_id:
            return snake
    return None


def get_enemy_body_cells(game_state: typing.Dict) -> typing.Set[typing.Tuple[int, int]]:
    """Return enemy body cells excluding the tail that may move away."""
    enemy = get_enemy(game_state)
    if enemy is None or not enemy.get("body"):
        return set()
    return {point(part) for part in enemy["body"][:-1]}


def get_enemy_head_danger_cells(
    game_state: typing.Dict,
) -> typing.Set[typing.Tuple[int, int]]:
    """Return cells adjacent to an equal-or-longer enemy head."""
    enemy = get_enemy(game_state)
    if enemy is None or not enemy.get("body"):
        return set()

    you = game_state["you"]
    if enemy["length"] < you["length"]:
        return set()

    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    enemy_head = enemy["body"][0]
    body_cells = {point(part) for part in enemy["body"]}

    danger: typing.Set[typing.Tuple[int, int]] = set()
    for dx, dy in DIRECTIONS.values():
        nx = enemy_head["x"] + dx
        ny = enemy_head["y"] + dy
        if in_bounds(nx, ny, width, height) and (nx, ny) not in body_cells:
            danger.add((nx, ny))

    return danger