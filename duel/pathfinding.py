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


def _in_bounds(x: int, y: int, width: int, height: int) -> bool:
    return 0 <= x < width and 0 <= y < height


def _shortest_path_length(
    start: typing.Tuple[int, int],
    goal: typing.Tuple[int, int],
    width: int,
    height: int,
    blocked: typing.Set[typing.Tuple[int, int]],
    allowed_first_moves: typing.Optional[typing.List[str]] = None,
) -> typing.Optional[int]:
    """start から goal までの最短歩数を返す（到達不可なら None）。"""
    if start == goal:
        return 0

    passable_blocked = set(blocked)
    passable_blocked.discard(goal)

    queue = deque([(start, 0, None)])
    visited = {start}

    while queue:
        (cx, cy), dist, first_move = queue.popleft()
        if (cx, cy) == goal:
            return dist

        for move, (dx, dy) in _DIRECTIONS.items():
            if first_move is None and allowed_first_moves is not None:
                if move not in allowed_first_moves:
                    continue

            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if _in_bounds(nx, ny, width, height) and nxt not in passable_blocked and nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, dist + 1, first_move or move))

    return None


def _enemy_cells_within_turns(
    start: typing.Tuple[int, int],
    max_turns: int,
    width: int,
    height: int,
    blocked: typing.Set[typing.Tuple[int, int]],
) -> typing.Set[typing.Tuple[int, int]]:
    """
    相手の頭から max_turns 以内で到達可能なマス集合を返す。
    max_turns=2 かつ開けた場所では 頭(0) + 周囲4(1) + 2手先8 = 最大13マスになる。
    """
    reachable = set()
    if not _in_bounds(start[0], start[1], width, height):
        return reachable

    queue = deque([(start, 0)])
    visited = {start}

    while queue:
        (cx, cy), turns = queue.popleft()
        reachable.add((cx, cy))
        if turns >= max_turns:
            continue

        for dx, dy in _DIRECTIONS.values():
            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if _in_bounds(nx, ny, width, height) and nxt not in blocked and nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, turns + 1))

    return reachable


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
    blocked = set(body[:-1])
    danger_cells = set()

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
                if _in_bounds(nx, ny, width, height):
                    blocked.add((nx, ny))
                    danger_cells.add((nx, ny))

    if avoid_food:
        blocked.update(food)

    blocked -= (targets - danger_cells)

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
            if _in_bounds(target[0], target[1], width, height) and target not in blocked and target not in visited:
                visited.add(target)
                queue.append((target, first_move or move))

    return None


def _reachable_space_enemy_aware(
    game_state: typing.Dict,
    start_cell: typing.Tuple[int, int],
) -> int:
    """
    相手の長さに応じて空間把握の障害物を切り替える：
    - 相手が自分と同じか長い (o_length >= my_length): 2ターン到達可能マス（最大13マス圏内）を障害物に含める
    - 自分が相手より長い (my_length > o_length): 相手の周囲4マスだけを障害物に含める
    """
    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    snake = game_state["you"]
    body = [point(part) for part in snake["body"]]
    my_length = snake.get("length", len(body))

    blocked = set(body[:-1])
    blocked.discard(start_cell)

    for other in board.get("snakes", []):
        if other.get("id") == snake.get("id"):
            continue
        o_body = [point(p) for p in other.get("body", [])]
        if not o_body:
            continue
        o_length = other.get("length", len(o_body))
        o_head = o_body[0]

        for p in o_body[:-1]:
            if p != start_cell:
                blocked.add(p)

        if o_length >= my_length:
            enemy_move_blocked = set(body[:-1]) | set(o_body[:-1])
            two_turn_cells = _enemy_cells_within_turns(
                o_head,
                max_turns=2,
                width=width,
                height=height,
                blocked=enemy_move_blocked,
            )
            for cell in two_turn_cells:
                if cell != start_cell:
                    blocked.add(cell)
        else:
            for dx, dy in _DIRECTIONS.values():
                nx, ny = o_head[0] + dx, o_head[1] + dy
                nxt = (nx, ny)
                if _in_bounds(nx, ny, width, height) and nxt != start_cell:
                    blocked.add(nxt)

    if not _in_bounds(start_cell[0], start_cell[1], width, height) or start_cell in blocked:
        return 0

    visited = {start_cell}
    queue = deque([start_cell])

    while queue:
        cx, cy = queue.popleft()
        for dx, dy in _DIRECTIONS.values():
            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if _in_bounds(nx, ny, width, height) and nxt not in blocked and nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)

    return len(visited)


def get_strategy_moves(
    game_state: typing.Dict,
) -> typing.Tuple[typing.List[str], typing.Dict[str, typing.Dict], typing.List[str]]:
    """
    1. 自分と相手のリンゴ距離を比較して条件に合うリンゴを選び、その中で最短を狙う
       - 自分 > 相手: my_dist <= enemy_dist
       - 自分 <= 相手: my_dist < enemy_dist
    2. 相手の長さに応じた空間把握で到達可能マスを計算し、自分の長さ未満なら袋小路として強く減点
    3. 端の軽い減点、狙うリンゴがないときの中央寄せ、自分が長いときの敵への接近を反映
    """
    safe_moves, next_positions, priority_moves = get_safe_moves(game_state)
    if not safe_moves:
        return [], next_positions, []

    board = game_state["board"]
    width = board["width"]
    height = board["height"]
    snake = game_state["you"]
    my_head = point(snake["body"][0])
    my_length = snake.get("length", len(snake["body"]))
    food_cells = {point(food) for food in board.get("food", [])}

    enemies = []
    base_blocked = {point(p) for p in snake["body"][:-1]}
    for other in board.get("snakes", []):
        if other.get("id") == snake.get("id"):
            continue
        o_body = [point(p) for p in other.get("body", [])]
        if o_body:
            o_length = other.get("length", len(o_body))
            enemies.append((o_body[0], o_length))
            base_blocked.update(o_body[:-1])

    NEAR_ENEMY_DIST = 5  # 「相手の近く」とみなす歩数の目安

    near_winning_foods: typing.List[typing.Tuple[int, typing.Tuple[int, int]]] = []
    all_winning_foods: typing.List[typing.Tuple[int, typing.Tuple[int, int]]] = []

    for f_cell in food_cells:
        my_dist = _shortest_path_length(my_head, f_cell, width, height, base_blocked)
        if my_dist is None:
            continue

        can_target = True
        min_e_dist: typing.Optional[int] = None

        for e_head, e_length in enemies:
            e_dist = _shortest_path_length(e_head, f_cell, width, height, base_blocked)
            if e_dist is not None:
                if min_e_dist is None or e_dist < min_e_dist:
                    min_e_dist = e_dist

                if my_length > e_length:
                    if my_dist > e_dist:
                        can_target = False
                        break
                else:
                    if my_dist >= e_dist:
                        can_target = False
                        break

        if can_target:
            all_winning_foods.append((my_dist, f_cell))
            if min_e_dist is not None and min_e_dist <= NEAR_ENEMY_DIST:
                near_winning_foods.append((my_dist, f_cell))

    chosen_pool = near_winning_foods if near_winning_foods else all_winning_foods

    if chosen_pool:
        best_food_dist = min(d for d, _ in chosen_pool)
        target_foods = {cell for d, cell in chosen_pool if d == best_food_dist}
    else:
        target_foods = set()

    food_move = (
        find_path_move(game_state, safe_moves, target_foods, avoid_food=False)
        if target_foods
        else None
    )

    center_x, center_y = width // 2, height // 2
    shorter_enemy_heads = [eh for eh, e_len in enemies if my_length > e_len]

    def dist_to_best_food(pos: typing.Dict[str, int]) -> int:
        if not target_foods:
            return 9999
        return min(
            abs(pos["x"] - fx) + abs(pos["y"] - fy)
            for fx, fy in target_foods
        )

    threatening_enemy_heads = [eh for eh, e_len in enemies if e_len >= my_length]
    shorter_enemy_heads = [eh for eh, e_len in enemies if my_length > e_len]

    def move_priority(move: str) -> int:
        pos = next_positions[move]
        px, py = pos["x"], pos["y"]
        cell = (px, py)
        space = _reachable_space_enemy_aware(game_state, cell)

        score = 0
        # 袋小路（到達可能マスが自分の長さ未満）は強く減点
        if space < my_length:
            score -= 3000 + (my_length - space) * 150
        elif space < my_length + 3:
            # ギリギリ足りる程度の細長いスペースも少し減点して封鎖リスクを下げる
            margin = (my_length + 3) - space  # 1〜3
            score -= margin * 180
        else:
            score += min(space, 50) * 15

        # 端の軽い減点（四隅はさらに少し減点）
        on_x_edge = px == 0 or px == width - 1
        on_y_edge = py == 0 or py == height - 1
        if on_x_edge or on_y_edge:
            score -= 120
        if on_x_edge and on_y_edge:
            score -= 80

        if move in priority_moves:
            score += 800

        if target_foods:
            if move == food_move:
                score += 400
            score -= dist_to_best_food(pos) * 10
        elif threatening_enemy_heads:
            # 相手から離れつつも、端（壁際）へ逃げ込まないようにする
            nearest_threat_dist = min(
                abs(px - eh[0]) + abs(py - eh[1])
                for eh in threatening_enemy_heads
            )
            edge_dist = min(px, width - 1 - px, py, height - 1 - py)
            score += min(nearest_threat_dist, 10) * 15
            score += min(edge_dist, 4) * 35
        else:
            # 脅威となる相手がいないときは中央付近へポジション取り
            dist_to_center = abs(px - center_x) + abs(py - center_y)
            score -= dist_to_center * 15

        # 自分の方が長いときは相手（の頭）へ近づいて追い込む
        if shorter_enemy_heads:
            nearest_enemy_dist = min(
                abs(px - eh[0]) + abs(py - eh[1])
                for eh in shorter_enemy_heads
            )
            score += max(0, 12 - nearest_enemy_dist) * 25

        return score

    ordered_moves = sorted(safe_moves, key=move_priority, reverse=True)
    return ordered_moves, next_positions, priority_moves