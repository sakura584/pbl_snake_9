import typing
from collections import deque
from functools import lru_cache
from time import perf_counter

from .common import get_safe_moves


DIRECTIONS = {
    "up": (0, 1),
    "down": (0, -1),
    "left": (-1, 0),
    "right": (1, 0),
}

TARGET_LENGTH = 12
LENGTH_MARGIN = 3
LOW_HEALTH = 20
SEARCH_DEPTH = 5
SEARCH_TIME = 0.025

RETURNING = {}


def cell(p):
    return p["x"], p["y"]


def snake_state(snake):
    return (
        tuple(cell(p) for p in snake["body"]),
        snake["health"]
    )


def next_cell(pos, move):
    dx, dy = DIRECTIONS[move]
    return pos[0] + dx, pos[1] + dy


def neighbors(pos):
    return (
        next_cell(pos, move)
        for move in DIRECTIONS
    )


def inside(pos, width, height):
    return (
        0 <= pos[0] < width
        and 0 <= pos[1] < height
    )


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def wall_distance(pos, width, height):
    x, y = pos
    return min(
        x, y,
        width - 1 - x,
        height - 1 - y
    )


def distance_map(start, blocked, width, height):
    dist = {start: 0}
    queue = deque([start])

    while queue:
        pos = queue.popleft()

        for nxt in neighbors(pos):
            if not inside(nxt, width, height):
                continue

            if nxt in blocked or nxt in dist:
                continue

            dist[nxt] = dist[pos] + 1
            queue.append(nxt)

    return dist


def advance(snake, move, foods):
    body, health = snake
    head = next_cell(body[0], move)

    new_body = (head,) + body[:-1]

    if head in foods:
        new_body += (new_body[-1],)
        health = 100
    else:
        health -= 1

    return new_body, health


def simulate_duel(
    a, b, ma, mb, foods, width, height
):
    na = advance(a, ma, foods)
    nb = advance(b, mb, foods)

    ab, ah = na
    bb, bh = nb

    ap = ab[0]
    bp = bb[0]

    av = ah > 0 and inside(ap, width, height)
    bv = bh > 0 and inside(bp, width, height)

    ad = not av or ap in ab[1:]
    bd = not bv or bp in bb[1:]

    if av and bv:
        ad = ad or ap in bb[1:]
        bd = bd or bp in ab[1:]

        if ap == bp:
            ad = ad or len(ab) <= len(bb)
            bd = bd or len(bb) <= len(ab)

    remaining = foods - {ap, bp}

    if ad and bd:
        result = -2
    elif ad:
        result = -1
    elif bd:
        result = 1
    else:
        result = 0

    return result, na, nb, remaining


def survival_filter(
    a, b, foods, width, height, candidates
):
    deadline = perf_counter() + SEARCH_TIME

    @lru_cache(maxsize=50000)
    def best_value(a, b, foods, depth):
        if depth == 0:
            return 0

        best = -1000

        for ma in DIRECTIONS:
            v = move_value(
                a, b, foods, depth, ma
            )

            best = max(best, v)

            if best == 100 + depth:
                break

        return best

    def move_value(a, b, foods, depth, ma):
        if perf_counter() >= deadline:
            raise TimeoutError

        worst = 1000

        for mb in DIRECTIONS:
            result, na, nb, remaining = simulate_duel(
                a, b, ma, mb,
                foods, width, height
            )

            if result == 1:
                value = 100 + depth

            elif result == -1:
                value = -100 - depth

            elif result == -2:
                value = -20

            else:
                value = best_value(
                    na, nb, remaining, depth - 1
                )

            worst = min(worst, value)

            if worst == -100 - depth:
                break

        return worst

    selected = list(candidates)

    for depth in range(1, SEARCH_DEPTH + 1):
        try:
            values = {
                ma: move_value(
                    a, b, foods, depth, ma
                )
                for ma in candidates
            }

        except TimeoutError:
            break

        best = max(values.values())

        selected = [
            ma for ma in selected
            if values[ma] == best
        ]

        # 深い探索で最善手が変わった場合にも対応
        selected = [
            ma for ma in candidates
            if values[ma] == best
        ]

        if best >= 100 or (best == 0 and len(selected) == 1):
            break

    return selected


def escape_count(a, b, foods, width, height):
    count = 0

    for ma in DIRECTIONS:
        safe = True

        for mb in DIRECTIONS:
            result, _, _, _ = simulate_duel(
                a, b, ma, mb,
                foods, width, height
            )

            if result not in (0, 1):
                safe = False
                break

        if safe:
            count += 1

    return count


def center_route(
    start, blocked, enemy_dist,
    longer, width, height
):
    inner = min(
        3, (min(width, height) - 1) // 2
    )

    dist = {start: 0}
    queue = deque([start])

    while queue:
        pos = queue.popleft()

        if wall_distance(pos, width, height) >= inner:
            return dist[pos]

        for nxt in neighbors(pos):
            if not inside(nxt, width, height):
                continue

            if nxt in blocked or nxt in dist:
                continue

            d = dist[pos] + 1

            ed = enemy_dist.get(
                nxt, float("inf")
            )

            if d > ed or (d == ed and not longer):
                continue

            dist[nxt] = d
            queue.append(nxt)

    return None


def position_score(
    a, b, foods, width, height,
    attack_mode, returning, ate, hungry
):
    ab, ah = a
    bb, bh = b

    pos = ab[0]
    enemy = bb[0]

    longer = len(ab) > len(bb)

    blocked = set(ab[:-1]) | set(bb[:-1])

    my_dist = distance_map(
        pos, blocked, width, height
    )

    enemy_dist = distance_map(
        enemy, blocked, width, height
    )

    my_space = len(my_dist)
    enemy_space = len(enemy_dist)

    my_exits = escape_count(
        a, b, foods, width, height
    )

    enemy_exits = escape_count(
        b, a, foods, width, height
    )

    score = my_space * 1.5

    if my_exits == 0:
        score -= 10000

    elif my_space < len(ab):
        score -= 3000

    elif (
        my_exits == 1
        and my_space < len(ab) * 2
    ):
        score -= 1500

    inner = min(
        3, (min(width, height) - 1) // 2
    )

    home = min(
        (
            d for p, d in my_dist.items()
            if wall_distance(p, width, height) >= inner
        ),
        default=None
    )

    secure_home = center_route(
        pos,
        blocked,
        enemy_dist,
        longer,
        width,
        height
    )

    # 中央への帰り道がない場合
    if (
        home is None
        and wall_distance(pos, width, height) < inner
    ):
        if (
            my_exits <= 1
            or my_space < len(ab) * 2
        ):
            score -= 1200
        else:
            score -= 250

    # 相手に中央への進路を塞がれる危険
    if (
        secure_home is None
        and wall_distance(pos, width, height) <= 1
        and my_exits <= 1
    ):
        score -= 350

    # 相手より先に取れる餌を探す
    food_distance = min(
        (
            my_dist[f]
            for f in foods
            if f in my_dist
            and my_dist[f] <= ah
            and my_dist[f] < enemy_dist.get(
                f, float("inf")
            )
        ),
        default=None
    )

    emergency_distance = food_distance

    # 体力が少ない場合は餌の条件を緩和
    if hungry and emergency_distance is None:
        emergency_distance = min(
            (
                my_dist[f]
                for f in foods
                if f in my_dist and my_dist[f] <= ah
            ),
            default=None
        )

    # 中央への復帰モード
    if returning and not hungry:
        route = (
            secure_home
            if secure_home is not None
            else home
        )

        if route is not None:
            score += 700 - 80 * min(route, 15)
        else:
            score -= 1200

        if ate:
            score += 100

    # 攻撃モード
    elif attack_mode:
        if ate:
            score += 180

        elif food_distance is not None:
            score += 180 / (food_distance + 1)

    # 成長モード
    else:
        if ate:
            score += 1150

        elif food_distance is not None:
            score += 350 + 800 / (food_distance + 1)

        elif home is not None:
            score += 220 / (home + 1)

    # 体力が少ない場合
    if hungry:
        if ate:
            score += 1500

        elif emergency_distance is not None:
            score += 1500 / (emergency_distance + 1)

        else:
            score -= 400

    # 餌を食べた後に帰り道がない場合
    if ate and home is None:
        score -= 1200

    # 領域支配
    if attack_mode:
        my_area = 0
        enemy_area = 0

        for p in my_dist.keys() | enemy_dist.keys():
            md = my_dist.get(
                p, float("inf")
            )

            ed = enemy_dist.get(
                p, float("inf")
            )

            if md < ed or (md == ed and longer):
                my_area += 1

            elif (
                ed < md
                or (md == ed and len(bb) > len(ab))
            ):
                enemy_area += 1

        score += my_area * 2
        score -= enemy_area * 3
        score -= enemy_space * 3

        if enemy_space < len(bb):
            score += 300

        # 相手の内側から接近
        if wall_distance(enemy, width, height) <= 2:
            if (
                wall_distance(pos, width, height)
                > wall_distance(enemy, width, height)
            ):
                score += 180 / (
                    distance(pos, enemy) + 1
                )

    # 相手を閉じ込める
    if my_exits >= 1 and my_space >= len(ab):

        wall_blocks = 0
        my_blocks = 0
        enemy_blocks = 0
        open_cells = []

        my_body_cells = set(ab[:-1])
        enemy_body_cells = set(bb[:-1])

        for p in neighbors(enemy):

            if not inside(p, width, height):
                wall_blocks += 1

            elif p in my_body_cells:
                my_blocks += 1

            elif p in enemy_body_cells:
                enemy_blocks += 1

            else:
                open_cells.append(p)

        if len(open_cells) == 0:
            score += 5000

        else:

            if enemy_exits == 0:
                score += 1500

            elif enemy_exits == 1:
                score += 500 if attack_mode else 120

            if wall_blocks >= 1 and enemy_blocks >= 1:

                score += my_blocks * 200

                if my_blocks >= 1 and len(open_cells) == 1:
                    score += 1000

                    exit_cell = open_cells[0]

                    if distance(pos, exit_cell) == 1:
                        score += 800

    # 中央をわずかに優先
    x, y = pos

    center_distance = (
        abs(x - (width - 1) / 2)
        + abs(y - (height - 1) / 2)
    )

    score -= center_distance * 0.5

    if attack_mode and my_exits >= 1:
        enemy_home = min(
            (
                d for p, d in enemy_dist.items()
                if wall_distance(p, width, height) >= inner
            ),
            default=None
        )

        if enemy_home is None:
            score += 500
        else:
            score += min(enemy_home, 8) * 60

    return score


def fallback_move(
    game_state, candidates, next_positions
):
    board = game_state["board"]
    me = game_state["you"]

    width = board["width"]
    height = board["height"]

    foods = {
        cell(p)
        for p in board.get("food", [])
    }

    blocked = {
        cell(p)
        for p in board.get("hazards", [])
    }

    danger = set()

    for s in board["snakes"]:
        if s["id"] == me["id"]:
            continue

        body, _ = snake_state(s)
        blocked.update(body)

        if len(body) >= len(me["body"]):
            danger.update(neighbors(body[0]))

    a = snake_state(me)
    scores = {}

    for ma in candidates:
        na = advance(a, ma, foods)

        pos = cell(next_positions[ma])

        occupied = blocked | set(na[0][1:])

        if (
            not inside(pos, width, height)
            or pos in occupied
        ):
            scores[ma] = -10000
            continue

        d = distance_map(
            pos, occupied, width, height
        )

        food_distance = min(
            (
                d[f] for f in foods
                if f in d
            ),
            default=None
        )

        score = len(d) * 1.5

        if pos in danger:
            score -= 3000

        if len(d) < len(na[0]):
            score -= 1500

        if food_distance is not None:
            score += 800 / (food_distance + 1)

        scores[ma] = score

    return {
        "move": max(scores, key=scores.get)
    }


def choose_move(
    game_state: typing.Dict
) -> typing.Dict:

    board = game_state["board"]
    me = game_state["you"]

    width = board["width"]
    height = board["height"]

    foods = frozenset(
        cell(p)
        for p in board.get("food", [])
    )

    enemies = [
        s for s in board["snakes"]
        if s["id"] != me["id"]
    ]

    safe_moves, next_positions = get_safe_moves(
        game_state
    )

    candidates = (
        list(safe_moves) or list(DIRECTIONS)
    )

    if len(enemies) != 1 or board.get("hazards"):
        return fallback_move(
            game_state,
            candidates,
            next_positions
        )

    a = snake_state(me)
    b = snake_state(enemies[0])

    key = game_state.get("game", {}).get("id")

    inner = min(
        3, (min(width, height) - 1) // 2
    )

    edge = wall_distance(
        a[0][0], width, height
    )

    returning = (
        RETURNING.get(key, False)
        if key is not None
        else False
    )

    # 中央に戻った場合は復帰モードを終了
    if edge >= inner or a[1] <= LOW_HEALTH:
        returning = False

    # 壁際で餌を食べた直後は復帰モード
    elif (
        edge <= 1
        and a[1] == 100
        and game_state.get("turn", 0) > 0
    ):
        returning = True

    if key is not None:
        RETURNING[key] = returning

    hungry = a[1] <= LOW_HEALTH


    my_exits = escape_count(
        a, b, foods, width, height
    )

    enemy_exits = escape_count(
        b, a, foods, width, height
    )

    finish_mode = (
        not hungry
        and my_exits >= 1
        and (
            enemy_exits <= 1
            or (
                wall_distance(b[0][0], width, height) <= 1
                and wall_distance(a[0][0], width, height)
                > wall_distance(b[0][0], width, height)
                and distance(a[0][0], b[0][0]) <= 3
            )
        )
    )

    if finish_mode:
        returning = False
    
    attack_mode = (
         finish_mode
        or (
            len(a[0]) >= TARGET_LENGTH
            and len(a[0]) >= len(b[0]) + LENGTH_MARGIN
            and not hungry
            and not returning
        )
    )

    # 3ターン先まで生存・勝利を優先して判定
    candidates = survival_filter(
        a, b, foods,
        width, height,
        candidates
    )

    if len(candidates) == 1:
        return {"move": candidates[0]}

    scores = {}

    for ma in candidates:
        values = []
        head_attack = False

        ate = next_cell(a[0][0], ma) in foods

        for mb in DIRECTIONS:
            result, na, nb, rest = simulate_duel(
                a, b, ma, mb,
                foods, width, height
            )

            if result == -1:
                score = -20000

            elif result == -2:
                score = -15000

            elif result == 1:
                score = 20000

                if na[0][0] == nb[0][0]:
                    head_attack = True

            else:
                score = position_score(
                    na,
                    nb,
                    rest,
                    width,
                    height,
                    attack_mode,
                    returning,
                    ate,
                    hungry
                )

            values.append(score)

        # 相手が最も不利な行動をした場合で評価
        score = min(values)

        # 安全な正面衝突を積極的に狙う
        if head_attack and score > -10000:
            score += 900

        scores[ma] = score

    return {
        "move": max(scores, key=scores.get)
    }


def info():
    return {
        "apiversion": "1",
        "author": "daichi",
        "color": "#FF0000",
        "head": "default",
        "tail": "default",
    }


def start(game_state):
    key = game_state.get("game", {}).get("id")

    if key is not None:
        RETURNING.pop(key, None)


def end(game_state):
    key = game_state.get("game", {}).get("id")

    if key is not None:
        RETURNING.pop(key, None)


def move(game_state):
    return choose_move(game_state)


if __name__ == "__main__":
    from server import run_server

    run_server({
        "info": info,
        "start": start,
        "move": move,
        "end": end,
    })