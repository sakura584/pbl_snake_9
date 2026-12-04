# Battlesnake ローカルDuelテスト

**初めて使う方は [セットアップ・使い方ガイド](docs/setup-and-usage.md) を参照してください。**
Windowsでの初回準備、普段の対戦、100試合の集計、死亡直前の確認、エラー対処を順番に説明しています。

Soloのコードは `solo/`、Duelで開発するコードは `duel/main.py` です。
Dockerや追加ターミナルは不要です。Python 3.10〜3.13を使用してください
（動作確認：Windows / Python 3.13.2 / Flask 2.3.2）。

## 最初のセットアップ

リポジトリのルートで実行します。Windowsでは同梱の `battlesnake.exe` を使用します。

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

PowerShellで仮想環境の有効化が制限される場合、設定変更は不要です。
以後の `python` を `.venv\Scripts\python.exe` に読み替えて実行できます。
`python` が見つからず `py` が使用できる環境では、最初のコマンドを `py -m venv .venv` にします。

macOS / Linuxでは `source .venv/bin/activate` で有効化してください。
対応OS・CPUの[公式CLI](https://github.com/BattlesnakeOfficial/rules/releases)を
`battlesnake` という名前でルートに配置し、`chmod +x battlesnake` を実行します。
PATH上のCLI、または `--cli PATH` でも指定できます。Windows用exeは他OSでは使用しません。

## 対戦と100試合テスト

```powershell
python duel.py --opponent random
python duel.py --opponent champion
python duel.py --opponent random --games 100
python duel.py --opponent random --games 100 --no-browser
python duel.py --list
python duel.py --help
```

11×11・1対1・standardルール・応答制限500msで、2体のサーバーを自動起動します。
対戦後はサーバーを停止し、集計と保存済みリプレイをブラウザに表示します。
ライブ配信ではなく、終了後に確認するリプレイです。`--no-browser` は自動表示だけを省略します。

結果は毎回新しい `results/日時/` に保存されます。

- `index.html`：試合を選択し、終了盤面・死亡直前・前後のターンを確認。矢印キー、スライダー、再生にも対応。
- `results.csv`：各試合のSeed、勝敗、終了ターン、エラー。
- `summary.json`：勝率、引き分け率、平均・中央値・最小・最大・標準偏差・分位点と実行条件。
- `game-001/` など：CLIの元データ、HTTP記録、各サーバーのログ、個別結果。

`index.html` は後からダブルクリックで開けます。共有する場合は日時フォルダ全体を渡してください。
ブラウザ確認にインターネットや継続稼働するサーバーは不要です。結果はGitの追跡対象外です。

Championは現在、初期Duel実装をコピーした**チーム未選定の暫定版**です。
更新方法、統計の定義、エラー対処、Botの追加方法は
[ローカルDuelの詳細](docs/local-duel.md)と[対戦相手の出典・管理](opponents/README.md)を参照してください。

## 開発対象とテスト

`duel/main.py` の `move(game_state)` を編集します。`solo/` や `opponents/` の変更は不要です。

```powershell
python -m unittest discover -s tests -v
```

Soloの従来の起動方法も継続して使えます。

```powershell
python -m solo.main
python -m solo.cmd
```

`solo.cmd` は従来のSolo用100試合スクリプトです。Duelの100試合は `duel.py --games 100` を使用します。

---

# Original Python Starter documentation

An official Battlesnake template written in Python. Get started at [play.battlesnake.com](https://play.battlesnake.com).

![Battlesnake Logo](https://media.battlesnake.com/social/StarterSnakeGitHubRepos_Python.png)

This project is a great starting point for anyone wanting to program their first Battlesnake in Python. It can be run locally or easily deployed to a cloud provider of your choosing. See the [Battlesnake API Docs](https://docs.battlesnake.com/api) for more detail. 

[![Run on Replit](https://repl.it/badge/github/BattlesnakeOfficial/starter-snake-python)](https://replit.com/@Battlesnake/starter-snake-python)

## Technologies Used

This project uses [Python 3](https://www.python.org/) and [Flask](https://flask.palletsprojects.com/). It also comes with an optional [Dockerfile](https://docs.docker.com/engine/reference/builder/) to help with deployment.

## Run Your Battlesnake

Install dependencies using pip

```sh
pip install -r requirements.txt
```

Start your Battlesnake

```sh
python -m solo.main
```

You should see the following output once it is running

```sh
Running your Battlesnake at http://0.0.0.0:8000
 * Serving Flask app 'My Battlesnake'
 * Debug mode: off
```

Open [localhost:8000](http://localhost:8000) in your browser and you should see

```json
{"apiversion":"1","author":"","color":"#888888","head":"default","tail":"default"}
```

## Play a Game Locally

Install the [Battlesnake CLI](https://github.com/BattlesnakeOfficial/rules/tree/main/cli)
* You can [download compiled binaries here](https://github.com/BattlesnakeOfficial/rules/releases)
* or [install as a go package](https://github.com/BattlesnakeOfficial/rules/tree/main/cli#installation) (requires Go 1.18 or higher)

Command to run a local game

```sh
battlesnake play -W 11 -H 11 --name 'Python Starter Project' --url http://localhost:8000 -g solo --browser
```

## Next Steps

Continue with the [Battlesnake Quickstart Guide](https://docs.battlesnake.com/quickstart) to customize and improve your Battlesnake's behavior.

**Note:** To play games on [play.battlesnake.com](https://play.battlesnake.com) you'll need to deploy your Battlesnake to a live web server OR use a port forwarding tool like [ngrok](https://ngrok.com/) to access your server locally.
