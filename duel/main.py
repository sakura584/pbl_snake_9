"""Small, deterministic Duel baseline; independent of Solo and evaluation bots."""
from collections import deque

DIRECTIONS = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}


def move(game_state: dict) -> dict:
    board, me = game_state["board"], game_state["you"]
    head = me["body"][0]
    # Conservatively treat every current body cell (including tails) as occupied.
    occupied = {(p["x"], p["y"]) for s in board["snakes"] for p in s["body"]}
    danger = set()
    for snake in board["snakes"]:
        if snake["id"] != me["id"] and snake["length"] >= me["length"]:
            h = snake["body"][0]
            danger.update((h["x"] + dx, h["y"] + dy) for dx, dy in DIRECTIONS.values())

    def inside(p):
        return 0 <= p[0] < board["width"] and 0 <= p[1] < board["height"]

    def area(start):
        seen, queue = {start}, deque([start])
        while queue:
            x, y = queue.popleft()
            for dx, dy in DIRECTIONS.values():
                p = (x + dx, y + dy)
                if inside(p) and p not in occupied and p not in seen:
                    seen.add(p)
                    queue.append(p)
        return len(seen)

    choices = []
    for direction, (dx, dy) in DIRECTIONS.items():
        p = (head["x"] + dx, head["y"] + dy)
        if inside(p) and p not in occupied:
            distance = min((abs(p[0] - f["x"]) + abs(p[1] - f["y"])
                            for f in board["food"]), default=0)
            choices.append(((p not in danger, area(p), -distance), direction))
    return {"move": max(choices, key=lambda item: item[0])[1] if choices else "up"}
