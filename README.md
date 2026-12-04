# Battlesnake Python Starter Project

## Duel Snake（Daichi版）

チームのDuel用Snakeは `duel/main.py` です。
[PR #6](https://github.com/sakura584/pbl_snake_9/pull/6) のDaichi版を `battle/daichi.py` から移植しました。
戦略の判断ロジックは変更せず、補助コードも `duel/common.py` に独立して配置しています。
元コミットと接続のための変更は [`duel/source.json`](duel/source.json) に記録しています。
既存のライセンス通知は `duel/LICENSE` に保持しています。

リポジトリのルートで実行します。

```powershell
python -m pip install -r requirements.txt
python -m duel.main
```

`http://localhost:8000` でHTTPサーバーが起動します。
`GET /`、`POST /start`、`POST /move`、`POST /end` に対応しています。
ポートを変える場合は、PowerShellで `$env:PORT = "8100"` を設定してから起動してください。

Soloは従来どおり `python -m solo.main` で起動できます。
SoloとDuelを同時に起動するときは、別々のターミナルで異なるポートを指定します。
このブランチは戦略の移植用で、別ブランチにある `duel.py` の自動対戦ツールは含んでいません。
自動対戦ツール側からは、同じ `duel.main.move(game_state)` インターフェースで利用できます。

### 起動・対戦の検証

```powershell
python -m unittest discover -s tests -v
```

単体テストに加え、同梱CLIがある場合はDaichi版と既存Solo版を
11×11・standard・500msで3試合対戦させます。
テスト用サーバーは自動起動・終了するため、手動起動は不要です。
macOS/Linuxでは対応するCLIを `battlesnake` という名前でルートかPATH上に配置してください。

---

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
