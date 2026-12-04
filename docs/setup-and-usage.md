# ローカルDuel：セットアップと使い方

各メンバーのPCで、開発中のSnakeを評価用Botと対戦させるためのガイドです。
初回だけPythonの環境を準備すれば、以後は1コマンドで対戦や100試合テストを実行できます。
Docker、複数のターミナル、対戦サイトへの登録は不要です。

## 目次

1. [準備するもの](#1-準備するもの)
2. [初回セットアップ：Windows](#2-初回セットアップwindows)
3. [普段の使い方](#3-普段の使い方)
4. [100試合のテストと統計](#4-100試合のテストと統計)
5. [死亡時の状況をブラウザで確認する](#5-死亡時の状況をブラウザで確認する)
6. [アルゴリズムを変更して比較する](#6-アルゴリズムを変更して比較する)
7. [Championを更新する：チームで採用したときだけ](#7-championを更新するチームで採用したときだけ)
8. [よくある問題](#8-よくある問題)
9. [macOS・Linuxでのセットアップ](#9-macoslinuxでのセットアップ)
10. [コマンド一覧](#10-コマンド一覧)

## 1. 準備するもの

- クローン済みのこのリポジトリ。
- Python。動作確認済みのバージョンは **3.13.2** です。
- ブラウザ。保存したリプレイを見るために使います。

Windowsではリポジトリ内の `battlesnake.exe` を使用します。
初回のPythonパッケージのインストールにはインターネット接続が必要です。
セットアップ後の対戦とリプレイ確認はローカルで実行できます。

このガイドのコマンドは、**リポジトリのルート**で実行してください。
`README.md`、`duel.py`、`requirements.txt`、`solo/` があるフォルダです。
VS Codeでは、このフォルダを開いて「ターミナル」→「新しいターミナル」を選ぶと進めやすくなります。

## 2. 初回セットアップ：Windows

PowerShellを使用します。

### 2.1 Pythonと作業フォルダを確認する

```powershell
python --version
Get-Location
Get-Item duel.py, requirements.txt, battlesnake.exe
```

Pythonのバージョンと3つのファイルが表示されれば次へ進めます。
ファイルが見つからない場合は、リポジトリのルートへ移動してください。
`python` が見つからず `py --version` が動く場合は、次の仮想環境の作成に `py` を使えます。

### 2.2 仮想環境を作り、依存パッケージを入れる

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`py` を使う場合、最初の行だけ `py -m venv .venv` に置き換えます。
`.venv` は、このプロジェクト専用のPython環境を保存するフォルダです。
作成済みなら、毎回作り直す必要はありません。

### 2.3 動作確認として1試合実行する

```powershell
.venv\Scripts\python.exe duel.py --opponent random
```

次の処理が自動で行われます。

1. 開発中SnakeとRandom BotのHTTPサーバーを起動する。
2. 起動確認後、Battlesnake CLIで対戦する。
3. 勝敗・統計・盤面の記録を保存する。
4. 起動したプロセスを終了し、ブラウザでレポートを開く。

対戦条件は **11×11・1対1・standardルール・応答制限500ms** です。
ブラウザには対戦終了後のリプレイが表示されます。ライブ表示ではありません。

## 3. 普段の使い方

新しいターミナルを開いたら、リポジトリのルートで仮想環境を有効化します。

```powershell
.venv\Scripts\Activate.ps1
```

有効化後は、短い `python` コマンドで操作できます。

```powershell
# Random Botと1試合
python duel.py --opponent random

# Championと1試合
python duel.py --opponent champion

# 利用可能な対戦相手
python duel.py --list
```

現在使える対戦相手は `random` と `champion` です。
Championは初期Duel実装の独立コピーで、チームが最良と選定したSnakeではない暫定版です。
`survival`、`food_hunter`、`territory`、`aggressive` は未実装です。

仮想環境の有効化が制限される場合は、以後の `python` を
`.venv\Scripts\python.exe` に置き換えてください。PowerShellの設定変更は不要です。

対戦のために `python -m solo.main` などのサーバーを手動で起動する必要はありません。
途中で止める場合は、実行中のターミナルで **Ctrl+C** を押します。
起動したプロセスを終了し、完了済み試合の結果を保存します。

## 4. 100試合のテストと統計

```powershell
python duel.py --opponent random --games 100
```

Championとの比較も同じ形式です。

```powershell
python duel.py --opponent champion --games 100
```

ブラウザを自動で開きたくない場合は、`--no-browser` を付けます。
リプレイやCSV・JSONの保存は通常どおり行われます。

```powershell
python duel.py --opponent random --games 100 --no-browser
```

実行中は、試合番号、Seed、勝敗、終了ターンが表示されます。
実行後は統計が表示され、`Results:` に表示されたフォルダに結果が保存されます。
通常の保存先は `results/日時/` です。

|ファイル・フォルダ|用途|
|---|---|
|`index.html`|試合一覧、統計、盤面のリプレイ|
|`results.csv`|試合ごとの勝敗、Seed、終了ターン、実行エラー。Excelなどで開ける|
|`summary.json`|統計と実行条件、CLI・戦略のハッシュなどの情報|
|`game-001/` など|試合ごとの元データとログ|

主な統計の読み方は次のとおりです。

|項目|意味|
|---|---|
|`requested` / `attempted` / `completed`|指定した試合数／記録済みの試行数／正常終了数|
|`errors`|実行エラーの試合数。勝敗の集計から除外される|
|`win_rate` / `draw_rate`|正常終了試合に対する勝率／引き分け率。例：0.89は89%|
|`turns.mean` / `median`|終了ターンの平均／中央値|
|`turns.min` / `max`|終了ターンの最小／最大|
|`std_population` / `std_sample`|母標準偏差／標本標準偏差。記録のばらつきの指標|
|`p25` / `p75` / `p95` / `p99`|昇順に並べた記録の各分位点|
|`development_decision_ms`|開発Snakeの戦略関数の実行時間。HTTP全体の応答時間ではない|

Duelの終了ターンは、原則としてどちらかが死亡して試合が終わった時点です。
勝ったSnakeが、その後何ターン生きられたかを計測するものではありません。
まず `completed` と `errors` を確認してから、勝率や平均を比較してください。
統計の厳密な定義は[構成・運用の詳細](local-duel.md#統計の定義)を参照してください。

## 5. 死亡時の状況をブラウザで確認する

1. 保存先の `index.html` をダブルクリックして開く。自動表示された場合はその画面を使う。
2. 「試合一覧」で確認する試合を選ぶ。
3. 「最後」で終了盤面、「死亡直前」でその1つ前の盤面を表示する。
4. 「前」「次」、左右の矢印キー、スライダーで前後の手を確認する。
5. 「再生」で動きを連続して確認する。

開発Snakeは青、対戦相手はオレンジです。
最終盤面には死亡したSnakeの体も薄く重ね、頭を赤く表示します。盤外に出た位置も表示対象です。
各ターンの体力、体長、記録がある場合は選んだ方向と戦略関数の実行時間を確認できます。
「このターンのAPI状態」を開くと、元の盤面データを読めます。

実行エラーの試合は画面に理由を表示します。
盤面が記録される前に失敗した場合は、リプレイがありません。次のログを確認してください。

|ファイル|確認する内容|
|---|---|
|`game-001/cli.log`|CLIのエラー、HTTPリクエストの失敗|
|`game-001/development.log`|開発Snakeの起動・例外・標準出力|
|`game-001/opponent.log`|対戦相手の起動・例外・標準出力|
|`game-001/result.json`|その試合の結果とエラー概要|

レポートを他のメンバーに渡すときは、**日時フォルダ全体**をZIPなどで共有してください。
`index.html` だけを渡すと、試合データを読み込めません。
`results/` はGitの追跡対象外です。

## 6. アルゴリズムを変更して比較する

開発するファイルは `duel/main.py` です。基本インターフェースを維持して編集します。

```python
def move(game_state: dict) -> dict:
    # game_stateを使って方向を決める
    return {"move": "up"}
```

戻り値の方向は `up`、`down`、`left`、`right` のいずれかです。
`solo/` はSolo開発用、`opponents/` は比較対象用なので、通常のDuel開発では変更しません。

比較するときは、変更前後の結果を別の保存先に残します。
各保存先は、まだ存在しないフォルダ名にしてください。

```powershell
# 変更前
python duel.py --opponent random --games 100 --seed 20261114 --output results/before --no-browser

# duel/main.pyを編集してから、変更後を測定
python duel.py --opponent random --games 100 --seed 20261114 --output results/after --no-browser
```

同じ対戦相手、試合数、開始Seedを使うと比較条件をそろえやすくなります。
ただし、現在のCLIでは同じSeedだけでSnakeの配置や試合全体の完全一致を保証できません。
1試合の勝敗だけで判断せず、複数試合の統計と死亡場面を併せて確認してください。

授業で共有する際は、変更した戦略、対戦相手、試合数、勝率、終了ターンの統計、
実行エラー数、気になった試合のSeedと盤面をまとめると振り返りやすくなります。
測定中は戦略ファイルを編集せず、同じコードで全試合を実行してください。

環境や対戦処理の自動テストは、次のコマンドで実行できます。
このテストはアルゴリズムの強さを評価するものではありません。

```powershell
python -m unittest discover -s tests -v
```

## 7. Championを更新する：チームで採用したときだけ

通常の対戦ではChampionを更新する必要はありません。
チームで新しい戦略を採用したときに、その実装を `duel/main.py` に置いて実行します。

```powershell
python -m tools.update_champion --label week-02
```

`week-02` はチームで識別しやすいバージョン名に置き換えます。
このコマンドは `opponents/champion/main.py` と `version.json` を更新します。
開発中の `duel/main.py` は変更しません。
ラベル、元のGit HEAD、コピーしたファイルのSHA-256が記録されます。

更新後の `opponents/champion/` をチームのGitの手順で共有すると、各メンバーが同じ比較対象を使えます。
更新コマンド自体はコミット・Pushを行いません。
現在の更新ツールは、単独で動く `duel/main.py` を対象としています。
補助モジュールに分割した実装の固定方法は[対戦相手の管理](../opponents/README.md#championの更新)を参照してください。

## 8. よくある問題

|症状|対処|
|---|---|
|`python` が見つからない|`py --version` を確認する。使える場合は `py -m venv .venv` で仮想環境を作る|
|`Activate.ps1` を実行できない|有効化せず `.venv\Scripts\python.exe duel.py ...` を使う|
|`No module named flask`|`.venv\Scripts\python.exe -m pip install -r requirements.txt` を実行し、同じPythonで対戦する|
|`duel.py` や `requirements.txt` が見つからない|リポジトリのルートで実行しているか確認する|
|`Battlesnake CLI not found`|Windowsではルートの `battlesnake.exe` を確認する。別の場所なら `--cli` で指定する|
|`Port 8000 is unavailable` など|自分で起動したSoloサーバー等を終了するか、下記のように別ポートを指定する|
|`Server ... exited` / `did not become ready`|表示されたログを確認する。戦略の構文エラーやimportエラーも記録される|
|`Champion code and version.json differ`|共有されたChampion一式の整合性を確認する。チームで採用・更新する場合だけ更新コマンドを使う|
|保存先が既に存在する|別の `--output` を指定するか、省略して日時フォルダに保存する|
|ブラウザが自動で開かない|`Replay:` に表示された `index.html` を自分で開く|
|ブラウザに試合が表示されない|`summary.js` と `game-xxx/` を含む日時フォルダ全体があるか確認する|

ポートを変更する例です。2体には異なるポートを指定します。

```powershell
python duel.py --opponent random --port 8100 --opponent-port 8101
```

1試合が長く、全体の実行制限に達する場合は、試合単位の上限を変更できます。
次の例でも、1ターンの応答制限500msは変わりません。

```powershell
python duel.py --opponent random --game-timeout 300
```

## 9. macOS・Linuxでのセットアップ

Windowsでの動作を検証済みです。macOS・Linux用の実行ファイル解決にも対応していますが、実機では未確認です。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

[公式CLIのリリース](https://github.com/BattlesnakeOfficial/rules/releases)からOS・CPUに対応した実行ファイルを入手し、
`battlesnake` という名前でリポジトリのルートに配置します。
圧縮ファイルを入手した場合は、展開した実行ファイルを使用してください。

```bash
chmod +x battlesnake
python duel.py --opponent random
```

PATH上の `battlesnake` も利用できます。別の場所にある場合は `--cli /path/to/battlesnake` を指定します。
同梱のWindows用 `battlesnake.exe` は使用しません。

## 10. コマンド一覧

仮想環境を有効化した状態で使うコマンドです。

|目的|コマンド|
|---|---|
|Randomと1試合|`python duel.py --opponent random`|
|Championと1試合|`python duel.py --opponent champion`|
|Randomと100試合|`python duel.py --opponent random --games 100`|
|Championと100試合|`python duel.py --opponent champion --games 100`|
|自動ブラウザ表示を省略|`python duel.py --opponent random --games 100 --no-browser`|
|保存先を指定|`python duel.py --opponent random --output results/my-run`|
|開始Seedを指定|`python duel.py --opponent random --seed 42`|
|別のCLIを使用|`python duel.py --opponent random --cli "C:\tools\battlesnake.exe"`|
|対戦相手の一覧|`python duel.py --list`|
|ヘルプ|`python duel.py --help`|
|自動テスト|`python -m unittest discover -s tests -v`|
|Championを更新|`python -m tools.update_champion --label week-02`|

Soloの既存コマンドは `python -m solo.main`（サーバー起動）、`python -m solo.cmd`（Solo用100試合）です。
Duelとは別の実行方法です。`solo.cmd` は自分でサーバーを起動するため、両方を同時に実行する必要はありません。

構成・統計の定義・検証記録は[ローカルDuelの構成と運用](local-duel.md)、
Botの出典とライセンスは[対戦相手の管理](../opponents/README.md)にまとめています。
