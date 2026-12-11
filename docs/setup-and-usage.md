# 開発中のSnake 対 リモートmain：セットアップと使い方

開発中の未コミットコードと、その時点のリモートmainを比較します。
標準100試合を実行して勝率を出し、負けたその試合を公式ビューアーで再生できます。
固定Botと学内対戦サーバー、GitHub Actionsは今回の対象ではありません。

## 1. 初回セットアップ

Windows / Python 3.13.2で確認しています。Python、Git、クローン済みリポジトリを用意してください。
以下はすべて `duel.py` と `requirements.txt` があるルートで実行します。

```powershell
python --version
git --version
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`python` が見つからず `py` が使える場合は、仮想環境の作成を `py -m venv .venv` にします。
Windowsでは同梱の `battlesnake.exe` を使用します。

以後は `.venv\Scripts\python.exe` を使えば、PowerShellの実行ポリシーを変更する必要はありません。
次のコマンドで仮想環境を有効化できる場合は、以後のコマンドを短い `python` で実行できます。

```powershell
.venv\Scripts\Activate.ps1
```

macOS/Linuxでは `python3 -m venv .venv`、`source .venv/bin/activate` で準備します。
対応OS/CPUの[公式CLI](https://github.com/BattlesnakeOfficial/rules/releases)を `battlesnake` としてルートに配置し、
`chmod +x battlesnake` を実行してください。PATH上、または `--cli PATH` のCLIも使用できます。
Windows以外の実機検証は未実施です。

## 2. 普段は1コマンド

```powershell
python duel.py
```

仮想環境を有効化していない場合はこちらです。

```powershell
.venv\Scripts\python.exe duel.py
```

自動で以下を行います。

1. `origin/main` をfetchし、コミットを固定する。
2. 現在の `duel/` を未コミットの編集・新規補助ファイルも含めて別フォルダに固定する。
3. 開発版とChampionのHTTPサーバーを自動起動し、100試合を直列実行する。
4. サーバーを終了し、CSV/JSONと全試合の盤面・HTTP記録を保存する。
5. ブラウザに試合一覧を開き、公式ビューアーで再生できるようにする。

手動の `git pull`、ブランチ切り替え、サーバー起動、Championのコピー操作は不要です。
取得したmainや開発コードの固定コピーは結果フォルダ内だけに置き、作業ファイルは上書きしません。
リモートmainは100試合の途中で更新されても、そのバッチには反映しません。
fetchに失敗したら対戦は開始しません。古いChampionへの自動フォールバックはありません。

対戦条件は11×11、1対1、standardルール、応答時間制限500msです。
標準の100は試行数であり、エラーの分を自動で補充する動作ではありません。

## 3. 試合を公式ビューアーで確認する

100試合終了後、ブラウザに保存試合の一覧を表示します。

1. 結果が「敗北」の試合を選ぶ。
2. 「公式で死亡直前を見る」を押す。
3. 公式画面のターン移動・再生・停止で、死亡場面を確認する。

「最初から再生」を押すと、同じ試合を最初から再生します。
公式画面の `development` が開発版、`opponent` が実行時のリモートmainです。
色は各Snakeの情報設定を使用します。

**再生は保存データの再送です。Snakeを再起動したり、同じSeedで再対戦したりしません。**
後から `duel/` やリモートmainが変わっても、保存した盤面をそのまま確認できます。
死亡したSnakeがCLIの盤面一覧から消えた後も、実際に受信した `/end` の体と体力を使って表示します。
元データにはエンジンの死因コードがないため、死因ラベルは `unknown` です。
推測した死因を断定せず、盤面・体力・選択した手で調べます。

確認中はターミナルを開いたままにしてください。終了時に **Ctrl+C** を押すと再生サーバーを停止します。
再生サーバーは127.0.0.1だけで待ち受けます。インターネットへ公開する操作は不要です。
公式サイトを使うためのネット接続は必要です。対戦データを公式サービスへ永続アップロードする機能ではありません。

## 4. 結果だけ保存し、後で再生する

```powershell
python duel.py --no-browser
```

100試合・集計・保存が終わるとコマンドが終了します。
表示された結果フォルダを指定して、後から公式ビューアー用の一覧を開けます。

```powershell
python replay.py results/20261211-110329-225613
```

特定の試合を直接開く場合はこちらです。

```powershell
python replay.py results/20261211-110329-225613/game-001
```

上記の日時フォルダ名は例です。自分の実行結果に置き換えてください。
単独試合を指定すると、公式画面でその試合の死亡直前を開きます。
`python replay.py 保存先 --no-browser` は再生サーバーを起動し、開くURLを表示するだけにできます。
GitやChampionへの再接続は行わないため、再生には結果フォルダがあれば十分です。
古いバージョンの出力には `official.json` がないため、この再生機能は今回以降の記録を対象にします。

## 5. 保存ファイルと統計

結果は新しい `results/日時/` に保存します。Gitには追加しません。

|場所|内容|
|---|---|
|`summary.json`|統計、実行条件、Championのコミット、両側のファイルハッシュ|
|`results.csv`|各試合のSeed、勝敗、終了ターン、エラー|
|`index.html`|従来のオフライン用リプレイ。ダブルクリックで確認可能|
|`champion-source/`|その実行のリモートmain全体|
|`development-source/duel/`|その実行の未コミット開発コードも含む固定コピー|
|`game-001/result.json`|個別結果|
|`game-001/cli.jsonl`|CLIが書き出した元の盤面と勝敗|
|`game-001/replay.json`|盤面と両側のHTTP記録|
|`game-001/official.json`|公式ビューアーの形式に変換した保存盤面|
|`game-001/development.jsonl`, `opponent.jsonl`|各ターンの受信状態、返した手、戦略関数の処理時間、例外|
|`game-001/cli.log`, `development.log`, `opponent.log`|エラー調査用ログ|

勝敗と勝率は開発側から見た値です。`loss` はChampionの勝利を意味します。
勝率の分母は正常終了した試合数です。100試行中、正常94・通信異常6なら、94試合での勝率とエラー6件を表示します。
正常試合が0なら勝率は `null` です。平均・中央値・最小・最大・標準偏差・分位点も保存します。
`development_decision_ms` は戦略関数の処理時間で、HTTP全体の応答時間ではありません。
詳細は[構成と統計の定義](local-duel.md)を参照してください。

## 6. 開発・比較

`duel/main.py` の `move(game_state)` と、同じ `duel/` 内の補助コードを編集します。
補助モジュールは `from .common import ...` のように相対importしてください。
新規ファイルもコミット前から比較に使用できます。

各バッチは開始時にソースを固定するため、実行途中で保存した変更は次回から反映されます。
ソースを編集した後の結果と、以前のバッチの結果を混同しないよう、`summary.json` のハッシュも確認してください。

```powershell
python duel.py --games 1
python duel.py --games 100 --output results/my-test --no-browser
python -m unittest discover -s tests -v
```

`--output` は存在しないフォルダを指定してください。既存結果への上書きは行いません。
Championを変更するにはチームの通常の手順でmainを更新します。次の実行時にそのmainを自動取得します。
旧 `opponents/champion/` と手動更新ツールは、この比較では使いません。

## 7. よくある問題

|症状|対処|
|---|---|
|Pythonが見つからない|`py --version` を確認し、使える場合は `py -m venv .venv`|
|Flask/Werkzeugがない|同じ仮想環境で `python -m pip install -r requirements.txt`|
|Git fetchが失敗する|GitHubへの接続、originのURL、認証を確認する。古い版では続行しない|
|mainに `duel/main.py` がない|チームのmainに共通のDuelエントリーを用意する|
|Championのimportが失敗する|`opponent.log` を確認する。スナップショットはmain時点のファイルのみを使用する|
|開発側で外部の自作モジュールが見つからない|開発側は `duel/` 一式を固定する。補助コードをその内部へ置く|
|ポート競合|自分で起動したサーバーを終了するか、`--port 8100 --opponent-port 8101` を指定|
|1試合が長い|`--game-timeout 300` などで試合全体の上限を変更。1手500msは変わらない|
|公式画面が読み込めない|ターミナルの再生サーバーが起動中か、公式サイトへ接続できるか確認。ブラウザがローカルネットワーク接続の許可を求めた場合は自分で確認する|
|再生データなし|実行エラーで完全な盤面や終了記録がない試合。ログを確認する|

実行中のCtrl+Cでは子プロセスを終了し、完了済み結果を保存します。
再生中のCtrl+Cは再生サーバーを停止するだけで、結果ファイルは残ります。
