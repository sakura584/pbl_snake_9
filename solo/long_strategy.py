import random
import typing

# n >= 12のときの壁ふさぎ回避アルゴリズム
from .common import get_safe_moves
from .pathfinding import find_path_move, point


# 現在位置からりんごまでの距離を計算する。
# Battlesnakeは上下左右にしか移動できないため、
# 縦方向と横方向の移動回数を足したマンハッタン距離を返す。
def food_distance(position: typing.Dict, food: typing.Dict) -> float:
    """Return the Manhattan distance to a food cell."""
    dx = abs(position["x"] - food["x"])
    dy = abs(position["y"] - food["y"])
    return dx + dy


# ヘビの体が、盤面の端から端まで連続しているかを調べる。
# 横一列または縦一列がすべて自分の体で埋まっている場合はTrueを返す。
# 次の移動後の体を渡して、移動によって行・列をふさぐかを判定する。
def blocks_wall_to_wall(
    board_width: int,
    board_height: int,
    body: typing.List[typing.Dict],
) -> bool:
    """Return whether the body completely fills a row or a column."""
    occupied = {(part["x"], part["y"]) for part in body}

    for y in range(board_height):
        if all((x, y) in occupied for x in range(board_width)):
            return True

    for x in range(board_width):
        if all((x, y) in occupied for y in range(board_height)):
            return True

    return False


# 各候補方向へ1マス進んだ後の体を作り、
# 壁から壁までふさがない方向だけを返す。
# すべての候補が壁をふさぐ場合は、候補を空にせず元の候補を返す。
def _get_non_blocking_moves(
    game_state: typing.Dict,
    safe_moves: typing.List[str],
    next_positions: typing.Dict[str, typing.Dict],
    foods: typing.List[typing.Dict],
    board_width: int,
    board_height: int,
) -> typing.List[str]:
    """Return safe moves that do not create a full row or column."""
    non_blocking_moves = []

    for move in safe_moves:
        next_head = next_positions[move]

        # 移動先がりんごの場合は尻尾が残り、体長が1伸びる。
        eats_food = any(
            next_head["x"] == food["x"]
            and next_head["y"] == food["y"]
            for food in foods
        )

        simulated_body = [next_head] + game_state["you"]["body"]
        if not eats_food:
            # りんごを食べない場合は、最後の尻尾が1マス分消える。
            simulated_body = simulated_body[:-1]

        if not blocks_wall_to_wall(
            board_width,
            board_height,
            simulated_body,
        ):
            non_blocking_moves.append(move)

    # すべての候補が壁をふさぐ場合は、
    # 即死する方向ではない候補を残して生存を優先する。
    return non_blocking_moves or safe_moves


# 体長が12以上のときに使う移動戦略。
#
# 1. 壁・自分の体・逆走など、即死する方向を除外する。
# 2. 体力が11未満でりんごがある場合は、最も近いりんごへ近づく方向を優先する。
# 3. 体力が11以上なら、りんごを取らない方向を優先する。
# 4. しっぽへの経路がなければ、壁から壁までふさぐ方向を避ける。
# 5. 最後に、残った候補からランダムに選ぶ。


def move_long(game_state: typing.Dict) -> typing.Dict:
    """Strategy for long snakes."""

    safe_moves, next_positions = get_safe_moves(game_state)

    if not safe_moves:
        return {"move": "down"}

    snake = game_state["you"]
    health = snake["health"]
    foods = game_state["board"].get("food", [])

    # 敵の情報を取得
    enemy = next(
        s for s in game_state["board"]["snakes"]
        if s["id"] != snake["id"]
    )

    # 自分が相手より短い場合、または体力が少ない場合はリンゴを狙う
    if (snake["length"] <= enemy["length"] or health <= 7) and foods:
        food_distances = {
            move: min(
                food_distance(next_positions[move], food)
                for food in foods
            )
            for move in safe_moves
        }

        nearest_food_distance = min(food_distances.values())

        food_moves = [
            move
            for move in safe_moves
            if food_distances[move] == nearest_food_distance
        ]

        return {"move": random.choice(food_moves)}

    # 攻撃モード：体長7以上かつ敵より長い場合
    if snake["length"] >= 7 and (snake["length"] - 2) > enemy["length"]:
        enemy_head = enemy["body"][0]

        best_move = min(
            safe_moves,
            key=lambda move: (
                abs(next_positions[move]["x"] - enemy_head["x"])
                + abs(next_positions[move]["y"] - enemy_head["y"])
            )
        )

        return {"move": best_move}

    # それ以外はしっぽを追う
    # 攻撃条件を満たさない場合も、リンゴを探す
    if foods:
        food_distances = {
            move: min(
                food_distance(next_positions[move], food)
                for food in foods
        )
        for move in safe_moves
        }

        nearest_food_distance = min(food_distances.values())

        food_moves = [
            move
            for move in safe_moves
            if food_distances[move] == nearest_food_distance
        ]

        return {"move": random.choice(food_moves)}

    return {"move": random.choice(safe_moves)}