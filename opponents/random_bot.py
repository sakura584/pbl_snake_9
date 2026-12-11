"""Random among conservatively safe moves; reproducible per seed and turn."""
import os
import random

from .common import safe_moves


def move(game_state: dict) -> dict:
    moves = list(safe_moves(game_state))
    # Exclude UUIDs: the CLI generates fresh IDs even with a fixed board seed.
    seed = f"{os.environ.get('MATCH_SEED', '0')}:{game_state['turn']}"
    return {"move": random.Random(seed).choice(moves) if moves else "up"}
