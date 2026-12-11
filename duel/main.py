import typing
from collections import deque
from .common import get_safe_moves


DIRECTIONS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}


def neighbors(pos):
    x, y = pos
    return [
        (x + dx, y + dy)
        for dx, dy in DIRECTIONS.values()
    ]


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def inside(pos, width, height):
    return (
        0 <= pos[0] < width
        and 0 <= pos[1] < height
    )


def flood_fill(start, blocked, width, height):
    visited = {start}
    queue = deque([start])

    while queue:
        current = queue.popleft()

        for nxt in neighbors(current):
            if not inside(nxt, width, height):
                continue

            if nxt in blocked or nxt in visited:
                continue

            visited.add(nxt)
            queue.append(nxt)

    return len(visited)


def distance_map(start, blocked, width, height):
    distances = {start: 0}
    queue = deque([start])

    while queue:
        current = queue.popleft()

        for nxt in neighbors(current):
            if not inside(nxt, width, height):
                continue

            if nxt in blocked or nxt in distances:
                continue

            distances[nxt] = distances[current] + 1
            queue.append(nxt)

    return distances


def voronoi(my_pos, enemies, blocked, width, height):
    my_dist = distance_map(
        my_pos, blocked, width, height
    )

    enemy_maps = [
        distance_map(
            enemy, blocked, width, height
        )
        for enemy in enemies
    ]

    my_area = 0
    enemy_area = 0

    for x in range(width):
        for y in range(height):
            cell = (x, y)

            if cell in blocked:
                continue

            md = my_dist.get(cell, float("inf"))

            ed = min(
                (
                    m.get(cell, float("inf"))
                    for m in enemy_maps
                ),
                default=float("inf")
            )

            if md < ed:
                my_area += 1
            elif ed < md:
                enemy_area += 1

    return my_area, enemy_area


def choose_move(game_state: typing.Dict) -> typing.Dict:
    safe_moves, next_positions = get_safe_moves(game_state)

    board = game_state["board"]
    me = game_state["you"]

    width = board["width"]
    height = board["height"]

    my_length = len(me["body"])
    my_health = me["health"]

    my_body = [
        (p["x"], p["y"])
        for p in me["body"]
    ]

    foods = {
        (f["x"], f["y"])
        for f in board["food"]
    }

    enemies = [
        snake
        for snake in board["snakes"]
        if snake["id"] != me["id"]
    ]

    enemy_heads = [
        (snake["head"]["x"], snake["head"]["y"])
        for snake in enemies
    ]

    max_enemy_length = max(
        (len(snake["body"]) for snake in enemies),
        default=0
    )

    attack_mode = (
        my_length > max_enemy_length
        and my_health > 30
        and bool(enemies)
    )

    enemy_body = set()
    danger_cells = set()
    attack_cells = set()

    for snake in enemies:
        body = [
            (p["x"], p["y"])
            for p in snake["body"]
        ]

        enemy_body.update(body)

        head = body[0]
        enemy_length = len(body)

        for cell in neighbors(head):
            if not inside(cell, width, height):
                continue

            if cell in body[:-1]:
                continue

            if enemy_length >= my_length:
                danger_cells.add(cell)
            else:
                attack_cells.add(cell)

    candidates = []

    for move in safe_moves:
        p = next_positions[move]
        pos = (p["x"], p["y"])

        if pos not in enemy_body:
            candidates.append(move)

    if not candidates:
        return {
            "move": safe_moves[0] if safe_moves else "up"
        }

    safer_candidates = [
        move for move in candidates
        if (
            next_positions[move]["x"],
            next_positions[move]["y"]
        ) not in danger_cells
    ]

    if safer_candidates:
        candidates = safer_candidates

    scores = {}

    for move in candidates:
        p = next_positions[move]
        pos = (p["x"], p["y"])

        eating = pos in foods

        if eating:
            new_body = [pos] + my_body
        else:
            new_body = [pos] + my_body[:-1]

        blocked = set(new_body[1:])
        blocked.update(enemy_body)

        space = flood_fill(
            pos, blocked, width, height
        )

        score = 0.0

        score += space * 1.5

        if space < len(new_body):
            score -= 1000

        elif space < len(new_body) * 2:
            score -= 100

        if pos in danger_cells:
            score -= 2000

        food_distances = distance_map(
            pos, blocked, width, height
        )

        food_distance = min(
            (
                food_distances[f]
                for f in foods
                if f in food_distances
            ),
            default=None
        )

        if not attack_mode:
            if food_distance is not None:
                score += 100 / (food_distance + 1)

            if eating:
                score += 150

        else:
            my_area, enemy_area = voronoi(
                pos,
                enemy_heads,
                blocked,
                width,
                height
            )

            score += my_area * 2
            score -= enemy_area * 3

            for enemy in enemies:
                head = (
                    enemy["head"]["x"],
                    enemy["head"]["y"]
                )

                enemy_space = flood_fill(
                    head,
                    blocked | {pos},
                    width,
                    height
                )

                score -= enemy_space * 1.5

                if enemy_space < len(enemy["body"]):
                    score += 300

                if len(enemy["body"]) < my_length:
                    score += 40 / (
                        distance(pos, head) + 1
                    )

            if pos in attack_cells:
                score += 80

            if eating:
                score += 40

        if my_health <= 30:
            if food_distance is not None:
                score += 300 / (
                    food_distance + 1
                )

            if eating:
                score += 300

        x, y = pos

        center_distance = (
            abs(x - (width - 1) / 2)
            + abs(y - (height - 1) / 2)
        )

        score -= center_distance * 0.5

        scores[move] = score

    best_move = max(scores, key=scores.get)

    return {"move": best_move}


# Keep PR #6's decision function unchanged and expose the standard interface.
move = choose_move


def info() -> typing.Dict:
    return {
        "apiversion": "1",
        "author": "Daichi-Hirota",
        "color": "#fb923c",
        "head": "default",
        "tail": "default",
    }


def start(game_state: typing.Dict):
    pass


def end(game_state: typing.Dict):
    pass


if __name__ == "__main__":
    from server import run_server

    run_server({"info": info, "start": start, "move": move, "end": end})
