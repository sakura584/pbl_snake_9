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

## 開発中のSnakeとリモートmainを100試合比較する

```powershell
python duel.py
python duel.py --games 1
python duel.py --no-browser
python duel.py --list
python duel.py --help
```

開発側は **未コミットの編集を含む現在の `duel/`**、Championは **実行開始時に取得するリモート `origin/main`** です。
両方を別フォルダに固定し、11×11・1対1・standardルール・500msで標準100試合を実行します。
ブランチ切り替え、作業ファイルの上書き、手動のChampion更新は不要です。
取得失敗時は中止し、古いmainへ自動的に切り替えません。毎回の取得にはネットワーク接続とGitが必要です。

対戦後はブラウザに試合一覧を開きます。敗戦の「公式で死亡直前を見る」を押すと、
**その試合の保存盤面**を [公式ビューアー](https://board.battlesnake.com/) で再生します。
戦略を再実行するものではありません。確認後にターミナルでCtrl+Cを押すと再生サーバーを終了します。
`--no-browser` は集計と保存後に終了し、後から以下で再生できます。

```powershell
python replay.py results/日時
python replay.py results/日時/game-001
```

結果は毎回新しい `results/日時/` に保存されます。

- `index.html`：試合を選択し、終了盤面・死亡直前・前後のターンを確認。矢印キー、スライダー、再生にも対応。
- `results.csv`：各試合のSeed、勝敗、終了ターン、エラー。
- `summary.json`：勝率、引き分け率、平均・中央値・最小・最大・標準偏差・分位点と実行条件。
- `game-001/` など：CLIの元データ、HTTP記録、各サーバーのログ、個別結果。
- `game-001/official.json`：公式ビューアーへの再送用データ。実際の死亡位置も含む。
- `champion-source/`：実行時のmain全体。`summary.json` にコミットを記録。
- `development-source/`：未コミットのファイルも含む開発側の固定コピー。

`index.html` は後からダブルクリックで開けます。共有する場合は日時フォルダ全体を渡してください。
ローカルHTMLはオフラインで確認可能です。公式ビューアーを使う間はネット接続とローカル再生サーバーの起動が必要です。
公式画面を再読み込みしても、再生サーバーの起動中は同じ記録を再送できます。結果はGitの追跡対象外です。
死因コードは元のAPI記録に含まれないため、公式画面では `unknown` と表示し、盤面・体力・手の記録で確認します。
エンジン判定の死因を今後保存するための [CLI保存処理の拡張・実装手順書](docs/cli-death-export-implementation.md) を用意しています（拡張は未実装）。

旧 `opponents/champion/` の固定コピーは今回のChampionには使用しません。
統計の定義、エラー対処、ソースの分離方法は
[ローカルDuelの詳細](docs/local-duel.md)と[対戦相手の出典・管理](opponents/README.md)を参照してください。

## GitHub ActionsでPR同士を総当たり対戦

授業で評価したい候補は、main宛てのPRを作成して `duel-candidate` ラベルを付けます。
初回のみ、リポジトリの Issues → Labels でこのラベルを作成してください。
ラベル付きのopen・非Draft PRで、同じリポジトリのブランチにあり、`duel/` 以下のPythonコードが変更されているものが対象です。テストやREADMEだけの変更は除外されます。

1. GitHubの Actions → **Duel PR Tournament** → **Run workflow** を開く（mainへのworkflow取り込み後に利用可能）。
2. 実行ブランチをmainにする。`pr_numbers` は空欄なら全対象、`10,12,15` のように入力するとそのPRに限定。指定PRが参加条件を満たさなければエラーになる。
3. `games_per_pair` は通常100、初回の動作確認は3。`include_champion` を有効にするとmainも参加する。
4. 実行後、Summaryで対象PR・除外理由・勝率表・順位・応答時間を確認する。
5. Artifactsの `tournament-results` をダウンロードして同名のフォルダに展開する（保持期間30日）。

例としてPR #10とPR #12の対戦を再生するには、リポジトリのルートで以下を実行します。

```powershell
python replay.py "tournament-results/matches/pr-10-vs-pr-12"
```

対戦ごとに水色とオレンジを割り当て、ビューアーにPR番号を表示します。各組み合わせの `index.html` も利用できます。
両者のソースとコミットは実行開始時に固定します。補助コードは `duel/` 内に置いてください。エラーを含む結果は暫定順位として表示し、Artifactにログと正常終了試合のリプレイを保存します。
授業後は、次回の対戦対象から外したいPRのラベルを外してください。

初回の実行設定と設計は [PR総当たり戦の計画書](docs/pr-tournament-plan.md) を参照してください。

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
