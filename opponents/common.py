"""Conservative one-turn collision filtering for the fixed bots."""
DIRECTIONS = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}


def safe_moves(state):
    board, me = state["board"], state["you"]
    head = me["body"][0]
    occupied = {(p["x"], p["y"]) for s in board["snakes"] for p in s["body"]}
    danger = set()
    for snake in board["snakes"]:
        if snake["id"] != me["id"] and snake["length"] >= me["length"]:
            h = snake["body"][0]
            danger.update((h["x"] + dx, h["y"] + dy) for dx, dy in DIRECTIONS.values())
    free = {}
    for name, (dx, dy) in DIRECTIONS.items():
        p = head["x"] + dx, head["y"] + dy
        if 0 <= p[0] < board["width"] and 0 <= p[1] < board["height"] and p not in occupied:
            free[name] = p
    cautious = {name: p for name, p in free.items() if p not in danger}
    return cautious or free
