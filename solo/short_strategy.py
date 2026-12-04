import random
import typing

from .common import get_safe_moves
from .pathfinding import find_path_move, point


# soloモードで体長が12未満のヘビに使う移動戦略。
#
# 1. 壁・自分の体など、即死する方向を除外する。
# 2. 体力が11未満なら、最も近いりんごへの経路を優先する。
# 3. 体力が11以上なら、りんごを避けながらしっぽへの経路を探す。
# 4. 経路が見つからない場合は、りんごを避けた候補からランダムに選ぶ。
def move_short(game_state: typing.Dict) -> typing.Dict:
    # 安全な移動先を取得
    safe_moves, next_positions = get_safe_moves(game_state)

    if not safe_moves:
        return {"move": "down"}

    snake = game_state["you"]
    food = {
        point(cell)
        for cell in game_state["board"].get("food", [])
    }

    # 餌があれば、体力に関係なく餌を探す
    if food:
        food_move = find_path_move(
            game_state,
            safe_moves,
            food,
        )

        if food_move is not None:
            return {"move": food_move}

    # 餌への経路がなければ、しっぽを目指す
    tail = point(snake["body"][-1])

    tail_move = find_path_move(
        game_state,
        safe_moves,
        {tail},
        avoid_food=True,
    )

    if tail_move is not None:
        return {"move": tail_move}

    # どちらも見つからなければランダムに移動
    return {"move": random.choice(safe_moves)}