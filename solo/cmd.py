import math
from pathlib import Path
import re
import subprocess
import sys
import time


# -------------------------------------------------------------
# 設定
# -------------------------------------------------------------
# このファイルはsoloフォルダ内にあるため、プロジェクトのルートは2階層上。
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SERVER_MODULE = "solo.main"
BATTLESNAKE_CLI = PROJECT_ROOT / "battlesnake.exe"
PORT = 8000  # サーバーのポート番号
RUN_COUNT = 100  # 実行回数
SEED_BASE = 20261113  # 比較時に両方式で共有する乱数シードの開始値
BOARD_W = 6
BOARD_H = 6
MIN_FOOD = 3
FOOD_SPAWN_CHANCE = 0
# -------------------------------------------------------------




def extract_turn_count(output):
    """対戦ログから、試合終了時または最後に表示されたターン数を取り出す。"""
    # 完了メッセージがある場合は、そこに書かれた最終ターンを使う。
    completed = re.search(
        r"completed\s+after\s+(\d+)",
        output,
        re.IGNORECASE,
    )
    if completed:
        return int(completed.group(1))

    # タイムアウトなどで完了メッセージがない場合は、
    # ログに出た最後のTurn番号を使う。
    turns = re.findall(
        r"\bturn\s*[:=]?\s*(\d+)\b",
        output,
        re.IGNORECASE,
    )
    return int(turns[-1]) if turns else None


def run_benchmark():
    # 1. 現在のsolo.mainをバックグラウンドで起動する。
    # -mで起動することで、main.py内の相対インポートも正しく動かす。
    print(f"[{SERVER_MODULE}] サーバーを port {PORT} で起動中...")
    server_process = subprocess.Popen(
        [sys.executable, "-m", SERVER_MODULE],
        cwd=PROJECT_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # サーバーが立ち上がるまで少し待つ。
    time.sleep(1.5)

    # ポート使用中などでサーバーがすぐ終了していないか確認する。
    if server_process.poll() is not None:
        raise RuntimeError(
            "サーバーを起動できませんでした。"
            "ポート8000が使用中でないか確認してください。"
        )


    turns_list = []
    print(f"CLI対戦を {RUN_COUNT} 回実行して統計を測定します...\n")


    # WindowsのローカルCLIで、現在のmainを100回対戦させる。
    # --minimumFood 3と--foodSpawnChance 0により、りんごを3個に固定する。
    cli_cmd = [
        str(BATTLESNAKE_CLI),
        "play",
        "--name",
        "pbl_snake_9",
        "--url",
        f"http://localhost:{PORT}",
        "-W",
        str(BOARD_W),
        "-H",
        str(BOARD_H),
        "-g",
        "solo",
        "--foodSpawnChance",
        str(FOOD_SPAWN_CHANCE),
        "--minimumFood",
        str(MIN_FOOD),
        # CLI側のターン待ち時間をなくし、統計取得を高速化する。
        "--delay",
        "0",
        "--duration",
        "0",
    ]


    try:
        for i in range(1, RUN_COUNT + 1):
            # CLI対戦を実行する。
            # 各試合の盤面条件を再現できるよう、試合ごとにシードを固定する。
            game_cmd = [
                *cli_cmd,
                "--seed",
                str(SEED_BASE + i),
            ]

            result = subprocess.run(
                game_cmd,
                capture_output=True,
                text=True,
            )
            output = result.stdout + "\n" + result.stderr

            last_turn = extract_turn_count(output)


            if last_turn is not None:
                turns_list.append(last_turn)
            else:
                print(f"Game {i:3d}: ターン数が取得できませんでした")


            # 進捗表示 (10回ごと)
            if i % 10 == 0 or i == RUN_COUNT:
                latest = turns_list[-1] if turns_list else "N/A"
                print(f"進捗: {i:3d}/{RUN_COUNT} 完了 (直近の記録: {latest} ターン)")


    finally:
        # 2. 測定終了後にバックグラウンドサーバーを安全に終了
        print("\nサーバーを停止中...")
        server_process.terminate()
        try:
            server_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_process.kill()
            server_process.wait()


    if not turns_list:
        print(
            "エラー: ターン数が取得できませんでした。./battlesnake コマンドの出力形式をご確認ください。"
        )
        return


    # 統計計算
    n = len(turns_list)
    mean_val = sum(turns_list) / n
    max_val = max(turns_list)
    min_val = min(turns_list)
    variance = sum((x - mean_val) ** 2 for x in turns_list) / n
    std_dev = math.sqrt(variance)


    # 結果表示
    print("\n" + "=" * 45)
    print(f" 【測定結果】 (サンプル数: {n}/{RUN_COUNT})")
    print("=" * 45)
    print(f" 平均 (Mean):      {mean_val:.2f} ターン")
    print(f" 最大 (Max):       {max_val} ターン")
    print(f" 最小 (Min):       {min_val} ターン")
    print(f" 標準偏差 (Std):   {std_dev:.2f}")
    print("=" * 45)




if __name__ == "__main__":
    run_benchmark()

