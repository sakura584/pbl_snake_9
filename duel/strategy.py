from collections import deque
import copy
import typing

from .utils import (
    DIRECTIONS,
    get_enemy,
    get_enemy_body_cells,
    get_enemy_head_danger_cells,
    in_bounds,
    point,
)

LOOKAHEAD_TURNS = 2
LOW_HEALTH_THRESHOLD = 30
HIGH_FOOD_TURNS = 75        # 0〜74ターン: 大
MID_HIGH_FOOD_TURNS = 125   # 75〜124ターン: 中と大の中
MID_FOOD_TURNS = 150        # 125〜149ターン: 中
LOW_FOOD_TURNS = 200        # 150〜199ターン: 小
GROWTH_FOOD_LENGTH = 15     # 体長15以下: 相手より長くてもリンゴ優先
FOOD_RUSH_RATIO = 1.2
ATTACK_MARGIN_EARLY = 3     # 150ターン未満: 相手より3以上長いとき攻撃
ATTACK_MARGIN_LATE = 2      # 150ターン以降: 相手より2以上長いとき攻撃

# 優先度: 自滅しない > 外周に行かない（原則候補から除外）
BORDER_PENALTY_HARD = -5000.0
BORDER_PENALTY_LOW_HP_RESCUE = -1500.0
INNER_BORDER_PENALTY = -40.0


def predict_body_positions(
    body: typing.List[typing.Dict],
    steps: int,
) -> typing.List[typing.Tuple[int, int]]:
    """Predict body coordinates after `steps` turns assuming no food is eaten."""
    coords = [point(part) for part in body]
    if steps <= 0 or not coords:
        return coords
    if steps >= len(coords):
        return []
    return coords[:-steps]


def get_safe_moves_for_state(
    game_state: typing.Dict,
) -> typing.Tuple[typing.List[str], typing.Dict[str, typing.Dict]]:
    """Return moves that do not immediately collide with walls, own body, tail, or enemy body."""
    is_move_safe = {"up": True, "down": True, "left": True, "right": True}

    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    snake = game_state["you"]
    body = snake["body"]
    my_head = body[0]
    my_neck = body[1] if len(body) > 1 else body[0]
    tail = body[-1]

    food_cells = {point(food) for food in board.get("food", [])}
    occupied_body = {point(part) for part in body[:-1]}
    enemy_body = get_enemy_body_cells(game_state)

    next_positions = {
        move: {"x": my_head["x"] + dx, "y": my_head["y"] + dy}
        for move, (dx, dy) in DIRECTIONS.items()
    }

    for move, pos in next_positions.items():
        cell = (pos["x"], pos["y"])
        outside_board = not in_bounds(pos["x"], pos["y"], width, height)
        tail_will_not_move = cell == point(tail) and cell in food_cells

        if (
            outside_board
            or cell in occupied_body
            or tail_will_not_move
            or cell in enemy_body
        ):
            is_move_safe[move] = False

    if len(body) > 1:
        if my_neck["x"] < my_head["x"]:
            is_move_safe["left"] = False
        elif my_neck["x"] > my_head["x"]:
            is_move_safe["right"] = False
        elif my_neck["y"] < my_head["y"]:
            is_move_safe["down"] = False
        elif my_neck["y"] > my_head["y"]:
            is_move_safe["up"] = False

    safe_moves = [move for move, safe in is_move_safe.items() if safe]
    return safe_moves, next_positions


def get_safe_moves(
    game_state: typing.Dict,
) -> typing.Tuple[typing.List[str], typing.Dict[str, typing.Dict]]:
    return get_safe_moves_for_state(game_state)


def _is_border(cell: typing.Tuple[int, int], width: int, height: int) -> bool:
    """Return True if cell is on the outermost ring of the board."""
    x, y = cell
    return x == 0 or x == width - 1 or y == 0 or y == height - 1


def _border_cells(width: int, height: int) -> typing.Set[typing.Tuple[int, int]]:
    """Return all cells on the outermost ring of the board."""
    cells: typing.Set[typing.Tuple[int, int]] = set()
    for x in range(width):
        cells.add((x, 0))
        cells.add((x, height - 1))
    for y in range(height):
        cells.add((0, y))
        cells.add((width - 1, y))
    return cells


def _is_inner_border(cell: typing.Tuple[int, int], width: int, height: int) -> bool:
    """Return True if cell is one step inside the outermost ring."""
    x, y = cell
    if _is_border(cell, width, height):
        return False
    return x in (1, width - 2) or y in (1, height - 2)


def _is_corner(cell: typing.Tuple[int, int], width: int, height: int) -> bool:
    x, y = cell
    return x in (0, width - 1) and y in (0, height - 1)


def _bfs_distance_map(
    width: int,
    height: int,
    start: typing.Tuple[int, int],
    blocked: typing.Set[typing.Tuple[int, int]],
) -> typing.Dict[typing.Tuple[int, int], int]:
    """Compute shortest BFS distance from `start` to all reachable cells."""
    if not in_bounds(start[0], start[1], width, height) or start in blocked:
        return {}

    dist: typing.Dict[typing.Tuple[int, int], int] = {start: 0}
    queue = deque([start])

    while queue:
        cx, cy = queue.popleft()
        d = dist[(cx, cy)]
        for dx, dy in DIRECTIONS.values():
            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if in_bounds(nx, ny, width, height) and nxt not in blocked and nxt not in dist:
                dist[nxt] = d + 1
                queue.append(nxt)

    return dist


def _bfs_distance_map_avoid_border(
    width: int,
    height: int,
    start: typing.Tuple[int, int],
    blocked: typing.Set[typing.Tuple[int, int]],
) -> typing.Dict[typing.Tuple[int, int], int]:
    """Prefer BFS paths that stay off the outermost ring, falling back if needed."""
    borders = _border_cells(width, height)
    dist_map = _bfs_distance_map(width, height, start, blocked | borders)
    if dist_map:
        return dist_map
    return _bfs_distance_map(width, height, start, blocked)


def _reachable_space_count(
    game_state: typing.Dict,
    start_cell: typing.Tuple[int, int],
    extra_blocked: typing.Set[typing.Tuple[int, int]] = set(),
) -> int:
    """Count reachable open cells from start_cell using BFS (flood fill)."""
    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    body = [point(part) for part in game_state["you"]["body"]]

    blocked = set(body[:-1])
    blocked.update(get_enemy_body_cells(game_state))
    blocked.update(extra_blocked)

    dist_map = _bfs_distance_map(width, height, start_cell, blocked)
    return len(dist_map)


def _enemy_next_cells(game_state: typing.Dict) -> typing.Set[typing.Tuple[int, int]]:
    """Return cells the opponent head can step into on the next turn."""
    enemy = get_enemy(game_state)
    if enemy is None or not enemy.get("body"):
        return set()

    board = game_state["board"]
    width, height = board["width"], board["height"]
    e_head = enemy["body"][0]
    e_neck = enemy["body"][1] if len(enemy["body"]) > 1 else e_head
    enemy_blocked = {point(part) for part in enemy["body"][:-1]}
    my_blocked = {point(part) for part in game_state["you"]["body"][:-1]}

    cells: typing.Set[typing.Tuple[int, int]] = set()
    for dx, dy in DIRECTIONS.values():
        nx, ny = e_head["x"] + dx, e_head["y"] + dy
        if (nx, ny) == (e_neck["x"], e_neck["y"]):
            continue
        if in_bounds(nx, ny, width, height) and (nx, ny) not in enemy_blocked and (nx, ny) not in my_blocked:
            cells.add((nx, ny))
    return cells


def _food_tier(turn: int) -> str:
    """Return food priority tier by turn: high (0-74), mid_high (75-124), mid (125-149), low (150-199), normal (200+)."""
    if turn < HIGH_FOOD_TURNS:
        return "high"
    if turn < MID_HIGH_FOOD_TURNS:
        return "mid_high"
    if turn < MID_FOOD_TURNS:
        return "mid"
    if turn < LOW_FOOD_TURNS:
        return "low"
    return "normal"


def _can_attack(turn: int, my_len: int, enemy: typing.Optional[typing.Dict]) -> bool:
    """Return True if length advantage meets the turn-based attack threshold."""
    if enemy is None:
        return False
    enemy_len = enemy.get("length", 0)
    required_margin = ATTACK_MARGIN_EARLY if turn < MID_FOOD_TURNS else ATTACK_MARGIN_LATE
    return (my_len - enemy_len) >= required_margin


def _best_food_distance_and_bonus(
    game_state: typing.Dict,
    next_head: typing.Tuple[int, int],
    my_dist_map: typing.Dict[typing.Tuple[int, int], int],
    tier: str,
    is_growth_food: bool = False,
) -> typing.Tuple[typing.Optional[int], float]:
    """
    Return (nearest_food_dist, food_bonus) prioritizing:
      0: my_dist < enemy_dist (strictly closer than opponent)
      1: my_dist == enemy_dist and my_len >= enemy_len
      2: otherwise (slower, or tied with shorter length)
    """
    board = game_state["board"]
    width, height = board["width"], board["height"]
    foods = [point(f) for f in board.get("food", [])]
    if not foods:
        return None, 0.0

    you = game_state["you"]
    my_len = you["length"]
    enemy = get_enemy(game_state)
    enemy_len = enemy.get("length", 0) if enemy else 0

    enemy_dist_map: typing.Dict[typing.Tuple[int, int], int] = {}
    if enemy and enemy.get("body"):
        e_head = point(enemy["body"][0])
        e_blocked = (
            {point(part) for part in enemy["body"][:-1]}
            | {point(part) for part in you["body"][:-1]}
        )
        enemy_dist_map = _bfs_distance_map(width, height, e_head, e_blocked)

    corner_penalty_map = {"high": 5, "mid_high": 6, "mid": 7, "low": 8, "normal": 10}
    corner_eat_penalty_map = {"high": 60.0, "mid_high": 70.0, "mid": 80.0, "low": 90.0, "normal": 100.0}
    rank_bonus_map = {0: 60.0, 1: 20.0, 2: -40.0}

    corner_penalty = max(5, corner_penalty_map[tier] if not is_growth_food else 5)
    corner_eat_penalty = corner_eat_penalty_map[tier]

    best_key: typing.Optional[typing.Tuple[int, int]] = None
    best_effective_dist: typing.Optional[int] = None
    best_rank = 2
    extra_bonus = 0.0

    for f in foods:
        my_d = my_dist_map.get(f)
        if my_d is None:
            continue

        enemy_d = enemy_dist_map.get(f)
        if enemy_d is None or my_d < enemy_d:
            rank = 0
        elif my_d == enemy_d and my_len >= enemy_len:
            rank = 1
        else:
            rank = 2

        is_corner_food = _is_corner(f, width, height)
        is_border_food = _is_border(f, width, height)
        effective_d = my_d + (corner_penalty if is_corner_food else 0) + (4 if is_border_food else 0)
        key = (rank, effective_d)

        if best_key is None or key < best_key:
            best_key = key
            best_effective_dist = effective_d
            best_rank = rank

        if f == next_head:
            if is_corner_food:
                extra_bonus -= corner_eat_penalty
            elif is_border_food:
                extra_bonus -= 120.0
            if rank == 2 and enemy_d is not None and my_d == enemy_d:
                extra_bonus -= 50.0

    if best_effective_dist is None:
        return None, 0.0

    extra_bonus += rank_bonus_map[best_rank]
    return best_effective_dist, extra_bonus


def _score_state_after_move(
    prev_state: typing.Dict,
    next_state: typing.Dict,
    move: str,
    next_head: typing.Tuple[int, int],
    eaten_food: bool,
) -> float:
    """Compute point-based evaluation score for a single move."""
    board = next_state["board"]
    width, height = board["width"], board["height"]
    you = next_state["you"]
    my_len = you["length"]
    turn = prev_state.get("turn", 0)
    tier = _food_tier(turn)
    force_food_by_turn = tier in ("high", "mid_high", "mid")
    force_food_by_length = my_len <= GROWTH_FOOD_LENGTH

    my_blocked = {point(part) for part in you["body"][:-1]}
    enemy = get_enemy(next_state)
    enemy_len = enemy.get("length", 0) if enemy else 0
    enemy_body = {point(part) for part in enemy["body"][:-1]} if enemy and enemy.get("body") else set()
    blocked_all = my_blocked | enemy_body

    my_dist_map = _bfs_distance_map_avoid_border(width, height, next_head, blocked_all)
    my_space = len(my_dist_map)

    is_attack = (not force_food_by_length) and _can_attack(turn, my_len, enemy)
    is_food_rush = (not is_attack) and (
        force_food_by_turn
        or force_food_by_length
        or (enemy is not None and my_len < enemy_len * FOOD_RUSH_RATIO)
    )

    score = 0.0

    # --- 全戦略に共通 ---
    score += my_space * 1.5
    if my_space < my_len:
        score -= 1000.0
    elif my_space < my_len * 2:
        score -= 100.0

    center_x, center_y = width / 2.0, height / 2.0
    center_dist = abs(next_head[0] - center_x) + abs(next_head[1] - center_y)
    center_weight_map = {
        "high": 0.05,
        "mid_high": 0.125,
        "mid": 0.2,
        "low": 0.35,
        "normal": 0.5,
    }
    if is_attack:
        center_weight = 0.5
    elif force_food_by_length and tier == "normal":
        center_weight = 0.1
    else:
        center_weight = center_weight_map[tier]
    score -= center_dist * center_weight

    # 2. 外周回避（自滅回避の次点）：原則として外周に行かない
    is_low_health = you["health"] <= LOW_HEALTH_THRESHOLD
    if _is_border(next_head, width, height):
        score += BORDER_PENALTY_LOW_HP_RESCUE if (is_low_health and eaten_food) else BORDER_PENALTY_HARD
    elif _is_inner_border(next_head, width, height):
        score += INNER_BORDER_PENALTY

    # 相手が自分以上の長さのときの頭周辺リスク（自滅回避のため即死除外はしないがソフト減点）
    head_danger = get_enemy_head_danger_cells(prev_state)
    if enemy is not None and enemy_len >= my_len and next_head in head_danger:
        score -= 60.0

    # --- フェーズ判定 ---
    enemy_space = 0
    enemy_dist_map: typing.Dict[typing.Tuple[int, int], int] = {}
    if enemy is not None and enemy.get("body"):
        e_head = point(enemy["body"][0])
        enemy_dist_map = _bfs_distance_map(width, height, e_head, blocked_all)
        enemy_space = len(enemy_dist_map)

    if enemy is not None and enemy_space < enemy_len:
        score += 75.0

    if is_low_health:
        best_d, food_bonus = _best_food_distance_and_bonus(
            next_state, next_head, my_dist_map, tier="high", is_growth_food=True
        )
        if best_d is not None:
            score += 360.0 / (best_d + 1.0)
        score += food_bonus
        if eaten_food:
            score += 340.0
    elif is_attack:
        my_faster = 0
        enemy_faster = 0
        for cell, md in my_dist_map.items():
            ed = enemy_dist_map.get(cell)
            if ed is not None:
                if md < ed:
                    my_faster += 1
                elif ed < md:
                    enemy_faster += 1

        score += my_faster * 2.0
        score -= enemy_faster * 3.0
        score -= enemy_space * 1.5

        if enemy is not None and enemy_space < enemy_len:
            score += 300.0

        if enemy is not None and enemy.get("body"):
            e_head = point(enemy["body"][0])
            man_dist = abs(next_head[0] - e_head[0]) + abs(next_head[1] - e_head[1])
            score += 40.0 / (man_dist + 1.0)

        enemy_next = _enemy_next_cells(prev_state)
        if next_head in enemy_next:
            score += 80.0

        if eaten_food:
            score += 40.0
    else:
        best_d, food_bonus = _best_food_distance_and_bonus(
            next_state, next_head, my_dist_map, tier=tier, is_growth_food=force_food_by_length
        )
        if best_d is not None:
            dist_reward_map = {
                "high": 420.0,
                "mid_high": 330.0,
                "mid": 240.0,
                "low": 160.0,
                "normal": 320.0 if (force_food_by_length or is_food_rush) else 100.0,
            }
            score += dist_reward_map[tier] / (best_d + 1.0)

        score += food_bonus

        if eaten_food:
            eat_bonus_map = {
                "high": 360.0,
                "mid_high": 290.0,
                "mid": 220.0,
                "low": 180.0,
                "normal": 280.0 if (force_food_by_length or is_food_rush) else 150.0,
            }
            score += eat_bonus_map[tier]

    return score


def _simulate_move(
    game_state: typing.Dict,
    move: str,
) -> typing.Optional[typing.Tuple[typing.Dict, typing.Tuple[int, int], bool]]:
    """Simulate one move for 'you' and return (next_state, next_head, eaten_food) or None."""
    safe_moves, next_positions = get_safe_moves_for_state(game_state)
    if move not in safe_moves:
        return None

    next_state = copy.deepcopy(game_state)
    snake = next_state["you"]
    body = snake["body"]
    pos = next_positions[move]
    next_head_dict = {"x": pos["x"], "y": pos["y"]}
    next_head = (pos["x"], pos["y"])

    next_health = snake["health"] - 1
    food = next_state["board"].get("food", [])
    eaten_food = any(
        cell["x"] == next_head[0] and cell["y"] == next_head[1]
        for cell in food
    )

    if eaten_food:
        next_health = 100
        next_state["board"]["food"] = [
            cell
            for cell in food
            if not (cell["x"] == next_head[0] and cell["y"] == next_head[1])
        ]
        next_body = [next_head_dict] + body
    else:
        next_body = [next_head_dict] + body[:-1]

    if next_health <= 0:
        return None

    snake["body"] = next_body
    snake["head"] = next_head_dict
    snake["length"] = len(next_body)
    snake["health"] = next_health
    next_state["turn"] = next_state.get("turn", 0) + 1
    return next_state, next_head, eaten_food


def choose_move(game_state: typing.Dict) -> typing.Dict:
    """Choose a move with survival-first 2-step lookahead and strict border avoidance."""
    safe_moves, next_positions = get_safe_moves_for_state(game_state)
    if not safe_moves:
        print(f"MOVE {game_state.get('turn', 0)}: No safe moves detected! Moving down")
        return {"move": "down"}

    board = game_state["board"]
    width, height = board["width"], board["height"]
    you = game_state["you"]
    enemy = get_enemy(game_state)
    turn = game_state.get("turn", 0)
    my_len = you["length"]
    enemy_len = enemy.get("length", 0) if enemy else 0
    tier = _food_tier(turn)
    force_food_by_turn = tier in ("high", "mid_high", "mid")
    force_food_by_length = my_len <= GROWTH_FOOD_LENGTH
    is_attack = (not force_food_by_length) and _can_attack(turn, my_len, enemy)
    is_food_rush = (not is_attack) and (
        force_food_by_turn
        or force_food_by_length
        or (enemy is not None and my_len < enemy_len * FOOD_RUSH_RATIO)
    )

    mode_map = {
        "high": "FOOD_HIGH",
        "mid_high": "FOOD_MID_HIGH",
        "mid": "FOOD_MID",
        "low": "FOOD_LOW",
    }
    if you["health"] <= LOW_HEALTH_THRESHOLD:
        mode = "LOW_HP"
    elif is_attack:
        mode = "ATTACK"
    elif tier in mode_map:
        mode = mode_map[tier]
    elif force_food_by_length:
        mode = "GROW_FOOD"
    elif is_food_rush:
        mode = "RUSH_FOOD"
    else:
        mode = "FOOD"

    def evaluate_move1(move1: str) -> typing.Tuple[int, int, int, int, float]:
        sim1 = _simulate_move(game_state, move1)
        if sim1 is None:
            return (0, 0, 0, 0, -1e9)

        state1, head1, eaten1 = sim1
        score1 = _score_state_after_move(game_state, state1, move1, head1, eaten1)
        not_border_1 = 0 if _is_border(head1, width, height) else 1

        second_safe, _ = get_safe_moves_for_state(state1)
        if not second_safe:
            return (1, 0, 0, not_border_1, score1 - 500.0)

        best_score2 = -1e9
        has_third_escape = 0
        non_trapped_second = 0

        for move2 in second_safe:
            sim2 = _simulate_move(state1, move2)
            if sim2 is None:
                continue
            state2, head2, eaten2 = sim2
            score2 = _score_state_after_move(state1, state2, move2, head2, eaten2)
            if _is_border(head2, width, height):
                score2 -= 2000.0
            if score2 > best_score2:
                best_score2 = score2

            space2 = _reachable_space_count(state2, head2)
            if space2 >= state2["you"]["length"]:
                non_trapped_second = 1

            third_safe, _ = get_safe_moves_for_state(state2)
            if third_safe:
                has_third_escape = 1

        total_points = score1 + (best_score2 * 0.5 if best_score2 > -1e8 else -500.0)
        return (2, non_trapped_second, has_third_escape, not_border_1, total_points)

    # 原則として外周以外の安全な手だけで選ぶ（生存不能なときだけ外周を解禁）
    non_border_moves = [
        m for m in safe_moves
        if not _is_border((next_positions[m]["x"], next_positions[m]["y"]), width, height)
    ]
    candidate_moves = non_border_moves if non_border_moves else safe_moves

    best_move = max(candidate_moves, key=evaluate_move1)
    best_eval = evaluate_move1(best_move)

    # もし非外周候補がすべて2手生存できない（rank 0/1）のに外周候補に2手生存できる手があるなら、自滅回避を優先
    if non_border_moves and best_eval[0] < 2:
        rescue_moves = [m for m in safe_moves if evaluate_move1(m)[0] == 2]
        if rescue_moves:
            best_move = max(rescue_moves, key=evaluate_move1)
            best_eval = evaluate_move1(best_move)

    print(
        f"MOVE {turn} [{mode}]: {best_move} "
        f"(len={my_len}, hp={you['health']}, surv={best_eval[0]}/2, score={best_eval[4]:.1f})"
    )
    return {"move": best_move}