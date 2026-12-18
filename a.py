import math
import re
import subprocess
import sys
import time


# -------------------------------------------------------------
# 設定
# -------------------------------------------------------------
SNAKE_SCRIPT = "main.py"  # 測定したいPythonファイル名
PORT = 8000  # サーバーのポート番号
RUN_COUNT = 100  # 実行回数
BOARD_W = 6
BOARD_H = 6
MIN_FOOD = 3
FOOD_SPAWN_CHANCE = 0
# -------------------------------------------------------------




def run_benchmark():
    # 1. ヘビサーバーをバックグラウンドで起動
    print(f"[{SNAKE_SCRIPT}] サーバーを port {PORT} で起動中...")
    server_process = subprocess.Popen(
        [sys.executable, "-m", "solo.main"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


    # サーバー立ち上がり待ち
    time.sleep(1.5)


    turns_list = []
    print(f"CLI対戦を {RUN_COUNT} 回実行して統計を測定します...\n")


    cli_cmd = [
        ".\\battlesnake",
        "play",
        "--url",
        f"http://localhost:{PORT}",
        "-W",
        str(BOARD_W),
        "-H",
        str(BOARD_H),
        "--foodSpawnChance",
        str(FOOD_SPAWN_CHANCE),
        "--minimumFood",
        str(MIN_FOOD),
    ]


    try:
        for i in range(1, RUN_COUNT + 1):
            # CLI対戦を実行
            result = subprocess.run(cli_cmd, capture_output=True, text=True)


            output = result.stdout + "\n" + result.stderr


            # 対戦ログから「Turn XXX」または「completed after XXX turns」等のターン数を抽出
            match = re.search(
                r"(?:completed after|Game completed after|Turn)\s*(\d+)",
                output,
                re.IGNORECASE,
            )
            if not match:
                # ログに含まれる最大数字（ターン数）を検索
                turns = re.findall(r"turn\s*[:=]?\s*(\d+)", output, re.IGNORECASE)
                if turns:
                    last_turn = max(int(t) for t in turns)
                else:
                    last_turn = None
            else:
                last_turn = int(match.group(1))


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

