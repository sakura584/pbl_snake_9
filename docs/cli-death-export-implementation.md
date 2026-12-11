# 公式CLIの保存処理を拡張し、エンジン判定の死因を記録する実装手順書

## 0. この文書の位置づけ

この文書は**今後実装するための手順書**です。`--events-output` は提案する新オプションであり、現在同梱している `battlesnake.exe` にはありません。
ここに載せたGoコードは変更方針を示す抜粋で、完成したパッチではありません。CLIの改修・Goビルド・改修版での100試合検証は、この文書の作成時点では未実施です。

目的は、公式ルール実装が判定した死因を保存し、勝率集計・試合一覧・公式ビューアーで使用することです。
Python側で衝突や体力から死因を推測する処理は追加しません。

### 達成する動作

1. 開発者が、公式CLIの保存機能だけを拡張した実行ファイルをビルドする。
2. ローカル対戦ツールが、100試合をブラウザなしで実行する。
3. 各試合に、従来の `cli.jsonl` と死因付きの `engine-events.jsonl` を保存する。
4. 保存した公式イベントをそのまま使って、後から公式ビューアーへ再送する。
5. 試合一覧とCSVに、死因・死亡ターン・衝突相手を表示する。

開発側は未コミットの `duel/`、Championは開始時に固定したリモートmainという現在の仕様を維持します。

## 1. 根拠と改修元のバージョンを固定する

確認した公式ソースの基準コミット：

```text
87e094e2e1c224e9dea67743fd3c2249137c4057
```

|確認箇所|現状と利用する内容|
|---|---|
|[cli/commands/play.go](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/cli/commands/play.go)|`buildFrameEvent()` が、判定済みの `EliminatedCause / EliminatedOnTurn / EliminatedBy` を公式盤面形式へ変換する|
|[board/api.go](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/board/api.go)|`board.GameEvent`、`board.GameFrame`、`board.Snake`、`board.Death` の形式|
|[cli/commands/output.go](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/cli/commands/output.go)|既存 `--output` はAPIリクエスト形式と勝敗を保存し、死因を保存しない|
|[constants.go](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/constants.go)|死因コードの定義|
|[standard.go](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/standard.go)|公式ルールの死亡判定。今回変更しない|
|[go.mod](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/go.mod)|Go 1.21指定。CLIもルートのGoモジュールに含まれる|
|[cli/battlesnake/main.go](https://github.com/BattlesnakeOfficial/rules/blob/87e094e2e1c224e9dea67743fd3c2249137c4057/cli/battlesnake/main.go)|ビルド対象のエントリーポイント|

**基準コミットと現在同梱しているexeが、同じソース版であることは未確認です。**
授業でCLIの版が指定されている場合は、その版を改修元にすることを優先してください。
上記コミットは構造を確認した実装基準であり、無条件に既存exeと同じルール版だと扱ってはいけません。

最初に既存バイナリの情報を記録します。

```powershell
Get-FileHash .\battlesnake.exe -Algorithm SHA256
go version -m .\battlesnake.exe
```

`go version -m` にVCS情報がなければ、リリース情報等との照合が必要です。版を特定できない場合は、その未確認事項を記録し、改修版での結果を過去の集計と混ぜないでください。

## 2. 保存形式を決める

### 推奨：従来の出力を維持し、公式イベントを別ファイルへ保存する

```text
--output cli.jsonl
--events-output engine-events.jsonl    ← 新しく実装するオプション
```

既存 `cli.jsonl` の構造・勝敗判定は変えません。
新しいファイルは、最初にメタデータ、その後に公式の `frame`、最後に公式の `game_end` を1行1JSONで保存します。

```text
1行目      Type=metadata、SchemaVersion=1、Format、Extension、Game
2行目以降  Type=frame、Data=board.GameFrame（0ターンから順番に）
最終行     Type=game_end、Data=board.Game
```

メタデータの設計例：

```go
type EventsMetadata struct {
    Type          string     `json:"Type"`
    SchemaVersion int        `json:"SchemaVersion"`
    Format        string     `json:"Format"`
    Extension     string     `json:"Extension"`
    Game          board.Game `json:"Game"`
}
```

値は `Type="metadata"`、`SchemaVersion=1`、`Format="battlesnake-board-events"`、`Extension="death-events-v1"` とします。
`metadata` はこの拡張独自のヘッダーで、公式ビューアーにはWebSocketイベントとして転送しません。

盤面と死亡情報は、`buildFrameEvent()` の戻り値を加工せず `json.Encoder.Encode()` で保存します。
死亡情報の抜粋例：

```json
"Death": {
  "Cause": "wall-collision",
  "Turn": 42,
  "EliminatedBy": ""
}
```

生存中のSnakeは公式形式どおり `Death: null` です。
死亡したSnakeも、体・体力・ID・表示設定と一緒に保存します。生存しているSnakeだけに絞らないでください。
座標の `X/Y`、フィールドの `Type/Data` など、大文字小文字も公式形式を維持します。

### 完了・失敗の扱い

- 書き込み中は `engine-events.jsonl.partial` を使用する。
- メタデータ、0ターン、全盤面、`game_end` が保存され、Closeも成功したときだけ最終ファイル名へrenameする。
- エラーや強制終了ではpartialを残す。完成したリプレイとして扱わない。
- 既存の最終ファイルやpartialは上書きしない。対戦ツール側も毎回新規ディレクトリを作る。
- `--output` と新出力先・partialのパスが重なる指定を、ファイルを開く前に拒否する。Windowsの大文字小文字も考慮する。

## 3. 開発用の公式ソースを取得する

この作業はCLIを改修・ビルドする開発者だけが行います。利用メンバー全員にGoの導入を要求する必要はありません。
Python、Gitに加え、改修元 `go.mod` を満たすGoを用意し、使用した正確なGoバージョンを記録してください。
公式CLI READMEにある古いGo要件より、固定した `go.mod` の指定を優先します。

PowerShellで、PBLリポジトリのルートから実行する例です。

```powershell
$projectRoot = (Get-Location).Path
New-Item -ItemType Directory -Force .tools | Out-Null
git clone https://github.com/BattlesnakeOfficial/rules.git .tools/battlesnake-rules
$rulesRoot = Join-Path $projectRoot '.tools/battlesnake-rules'
Set-Location $rulesRoot
git checkout --detach 87e094e2e1c224e9dea67743fd3c2249137c4057
git switch -c feature/death-events-v1
go version
go mod download
go test ./...
New-Item -ItemType Directory -Force ../bin | Out-Null
go build -trimpath -o ../bin/battlesnake-upstream.exe ./cli/battlesnake
Set-Location $projectRoot
```

この段階で、同じソース・同じGoによる**未改修の比較用バイナリ**を確保します。
すでに作業フォルダがある場合は、cloneやブランチ作成を繰り返さず、作業状況を確認してください。
取得したソースと開発用バイナリを誤ってPBLリポジトリへ追加しないよう、実装時に `/.tools/` を `.gitignore` に追加します。
元ソース側の修正は、チーム管理のforkまたは保存したパッチで共有します。

## 4. Go側の改修

### 4.1 `play.go` にオプションを追加する

`GameState` のOptionsへ次を追加します。

```go
EventsOutputPath string
```

`NewPlayCommand()` で次を登録します。

```go
playCmd.Flags().StringVar(
    &gameState.EventsOutputPath,
    "events-output",
    "",
    "File path for official board events including engine elimination causes",
)
```

省略時は従来どおり動作させます。新オプションから `ViewInBrowser` を有効化してはいけません。
`--events-output` 単独でも記録でき、`--output` とも併用できるようにします。

### 4.2 書き込み処理を分離する

新規 `cli/commands/events_output.go` に、次の責務を持つ小さなwriterを追加します。

- 最終パスとpartialパスの検証、partialを新規作成。
- `json.Encoder` によるメタデータと公式イベントの逐次保存。
- 成功時のClose・rename、失敗時のCloseとpartial保持。
- Encode、Close、renameの失敗を呼び出し側へ返す。

全イベントをメモリへ蓄積して最後に変換する方法は避けます。
Bodyなどのスライスが後続処理で変わっても記録に影響しないよう、**そのターンでシリアライズ**してください。
ゲーム処理が途中でエラー終了してもファイルを閉じるよう、Run開始時にwriterを作り、直後に後始末を登録します。
正常確定処理でCloseした後にdeferが二重Closeしないよう、writer内で完了状態を管理してください。
Close失敗を非ゼロ終了へ伝える必要があるため、例えば `Run() (runErr error)` としてdeferからエラーを反映する方式を使えます。
ログへ警告を出すだけで正常終了にしてはいけません。

### 4.3 `Run()` の3か所へ記録を接続する

|場所|処理|
|---|---|
|初期盤面生成後|`boardGame` のメタデータを保存し、0ターンのframeを1回保存|
|各ターン更新後|既存の `if gameOver { break }` を通過した盤面について、frameを1回保存|
|正常終了時|従来 `--output` の保存も成功した後、`game_end` を保存してファイルを確定|

初期フレームと各ターンのフレームは、既存のブラウザ送信位置を基準にします。
判定例：

```go
// 方針を示す抜粋。eventsの型・生成・エラー処理は4.2で実装する。
emitFrame := func(state *rules.BoardState) error {
    if events == nil && !gameState.ViewInBrowser {
        return nil
    }
    event := gameState.buildFrameEvent(state)
    if events != nil {
        if err := events.Write(event); err != nil {
            return err
        }
    }
    if gameState.ViewInBrowser {
        boardServer.SendEvent(event)
    }
    return nil
}
```

これを初期盤面と既存のターン送信位置から呼び、元の `SendEvent(buildFrameEvent(...))` と二重に送信・保存しないよう置き換えます。
ブラウザを使わない実行では、WebSocketクライアントを待ったりブラウザを起動したりしないことを確認します。

### 4.4 触らない箇所

- `standard.go`、`board.go`、`ruleset.go`、mapsなどのルール・盤面更新処理。
- `EliminatedCause / EliminatedOnTurn / EliminatedBy` を決める処理。
- `buildFrameEvent()` による公式形式への変換。
- Seed、食べ物、タイムアウト、勝敗の判定ロジック。
- 既存 `--output` のJSONL構造。

死亡ターンに独自の `+1/-1` 補正を加えないでください。
基準コミットでは標準ルールが `b.Turn+1` を死亡ターンに渡し、CLIも更新後に盤面のTurnを進めています。
それでも保存時は公式値をそのまま保持し、テストで関係を確認します。
ゲームオーバー判定だけが走った追加のループを、新たな移動フレームとして保存してはいけません。

## 5. Go側をテストし、改修版をビルドする

### 自動テスト

`events_output_test.go` を追加し、必要に応じて `play_test.go` に記録位置の検証を追加します。
ネットワーク・ブラウザに依存しない、固定盤面と固定入力のテストを基本にします。

|対象|確認内容|
|---|---|
|0ターンと正常終了|metadata→frame 0→各frame→game_endの順序。重複なし|
|壁・自分・相手の体|公式ルールで発生させた死因、死亡ターン、相手IDがそのまま出力される|
|頭同士の衝突|短い側の死亡、同じ長さで両方死亡するケース|
|体力切れ|`out-of-health` と空の相手ID|
|生存側|`Death` がnull。死亡扱いしない|
|不変性|保存後に元の盤面を変更しても、すでに保存したBodyが変わらない|
|ブラウザなし|`--events-output` だけで起動・終了できる。ブラウザ接続待ちなし|
|書き込み失敗|Encode・Close・renameの失敗が非ゼロ終了になり、完成ファイルを残さない|
|中断・欠損|partialのみ、またはgame_end欠落を正常リプレイとして扱わない|
|互換性|オプション省略時の既存出力と従来テストを維持|

```powershell
Set-Location $rulesRoot
gofmt -w cli/commands/play.go cli/commands/events_output.go cli/commands/events_output_test.go
go test ./cli/commands
go test ./...
go build -trimpath -o ../bin/battlesnake-deaths.exe ./cli/battlesnake
Set-Location $projectRoot
.\.tools\bin\battlesnake-deaths.exe play --help
go version -m .\.tools\bin\battlesnake-deaths.exe
Get-FileHash .\.tools\bin\battlesnake-deaths.exe -Algorithm SHA256
```

`play_test.go` を変更した場合は、それもgofmtの対象に追加します。
Goの版やOS・CPUも含め、未改修版と改修版を同じ条件でビルドします。
元の `battlesnake.exe` は上書きせず、別名で検証してください。
同じSeedでもUUIDや初期配置の割り当て等が異なる場合があるため、2回の実対戦が全フレーム一致することだけを互換性の根拠にしません。
ルール実装の差分がないこと、固定盤面テスト、双方のビルド情報を合わせて確認します。

## 6. Python側へ接続する

ここから先も実装作業です。現行ツールはまだ `--events-output` を指定していません。

### 6.1 `tools/match_runner.py`

CLIコマンドの生成時に次を追加します。

```python
"--events-output", str(directory / "engine-events.jsonl")
```

実行前に `play --help` で新オプションに対応するCLIか確認し、非対応なら対応版の指定方法を案内して中止します。
初回の1試合が始まってから100回連続でunknown flagを出す構成にはしません。

実行後は以下を検証します。

1. CLIが正常終了した。
2. 完成ファイルがあり、partialではない。
3. ヘッダーのFormat・SchemaVersion・Gameが期待どおり。
4. 0ターンがあり、ターンが順序どおりで重複しない。
5. 最後にgame_endがあり、途中のJSON欠損がない。
6. 従来JSONLとゲームID・盤面サイズ・最終盤面ターン・生存Snake IDが整合する。

これらが不正な新形式ログを、API記録からの推定で埋めて正常扱いしないでください。
通信警告・戦略例外のある試合を勝率から除外する既存方針は維持し、エンジンの死因と通信エラーは別々に保持します。

### 6.2 `tools/official_board.py`

新形式がある試合は、メタデータのGameと保存されたframe/game_endを使って `official.json` を作ります。
`Death.Cause / Turn / EliminatedBy` と死亡した体をそのまま保持し、現在の `unknown` への置き換えや `/end` からの復元を通しません。
再生時にエンジンや戦略を再実行する必要はありません。

旧形式の結果は互換読み込みとして残し、従来どおりunknownと明示します。
新しい対戦でイベントファイルが欠けた場合と、過去の旧形式を読む場合は区別してください。

### 6.3 集計と試合一覧

Snake IDで開発側とChampionを対応づけ、各SnakeでDeathが初めて現れたフレームを抽出します。
同じDeathが後続フレームに残っていても、死亡件数を重複加算しません。

保存項目の例：

```json
{
  "development_death": {
    "cause": "head-collision",
    "turn": 42,
    "frame_turn": 42,
    "eliminated_by": "opponent-snake-id",
    "source": "engine"
  }
}
```

上記のturnとframe_turnが常に同じだと仮定せず、それぞれ元の値を保持します。
「死亡直前を見る」の開始位置は、実際にDeathが初めて出現した保存フレームの1つ前を選びます。
生存側の `development_death` はnullです。通信失敗で分からない場合も、公式の死亡判定があったことにしません。

日本語表示は次を基本にし、元コードも保存します。

|公式コード|表示例|
|---|---|
|`wall-collision`|壁への衝突|
|`snake-self-collision`|自分の体への衝突|
|`snake-collision`|相手の体への衝突|
|`head-collision`|頭同士の衝突|
|`out-of-health`|体力切れ|
|`hazard`|ハザードによる死亡|

未知のコードは削除・別コードへ変換せず、コードを表示して保持します。
タイムアウトはこの表に死因として追加せず、通信エラーの項目へ記録します。

`tools/report.py` のCSV・集計と、`tools/official_board.py` の一覧へ死因・死亡ターン・衝突相手を追加します。
`EliminatedBy` が空なら「なし」、自分のIDなら「自分」、未知のIDなら元IDを残します。

## 7. 対戦ツールで検証する

Python側の実装後、PBLリポジトリのルートで実行します。

```powershell
python -m unittest discover -s tests -v
python duel.py --games 1 --cli .tools/bin/battlesnake-deaths.exe --no-browser
```

保存先を確認し、後からその1試合を開きます。以下の日時は自分の実行結果へ置き換えます。

```powershell
python replay.py results/日時/game-001
```

確認内容：

- `cli.jsonl` と `engine-events.jsonl` の両方がある。
- 従来どおり、リモートmainを1回だけ取得し、コミットと未コミット開発コードを固定している。
- 公式画面の死因と保存イベントのCauseが一致する。
- 保存イベントと再生の体・体力・死亡ターン・相手IDが一致する。
- 再生時はGitへのアクセスもSnakeの起動もない。
- 古い結果もunknown表示で再生できる。

その後、100試行を実行します。

```powershell
python duel.py --games 100 --cli .tools/bin/battlesnake-deaths.exe --no-browser
```

各正常試合に完全なイベントがあり、死因集計・勝敗・引き分け・通信異常件数の整合が取れることを確認します。
テスト用の壁突進Snakeなどは自動テスト内の一時的な入力として使い、本番の `duel/` やChampionは上書きしません。

## 8. ビルド情報と配布

改修元と改修版を識別できるよう、少なくとも次をバイナリに添えるマニフェストと各バッチの `summary.json` に記録します。

- upstreamリポジトリURLと基準コミット。
- 改修ソースのリポジトリ・コミット、未コミット変更の有無。
- 拡張名 `death-events-v1` とイベント形式のSchemaVersion。
- Goバージョン、OS・CPU、実行ファイルのSHA-256。

`duel.py` はすでにCLIのSHA-256を記録しています。新たに必要な項目は、実行ファイルに添えたビルド情報と照合して追加します。
ラベルだけで対応版と判断せず、実際の機能確認とハッシュ照合を行います。

利用メンバーは検証済みのバイナリを受け取り、`--cli` で指定すれば使える形にします。
Windows以外には対応OS・CPU向けのビルドが必要です。最初はWindows向けを完成させ、その後に対応OSを増やします。
ダウンロードしたCLIソースや開発用ビルド一式を、そのままPBLのmainへ大量に追加しないでください。
改修ソース・パッチ・ビルド手順と、ビルド済み成果物の配布先を追跡できるようにします。
公式リポジトリのAGPL-3.0のLICENSEと既存通知を保持し、改修したソースの入手先も配布物に案内します。

## 9. 完了チェックリスト

- [ ] 改修元をコミットで固定し、既存exeとの版の関係を記録した。
- [ ] ルール・死亡判定・乱数・勝敗処理を変更していない。
- [ ] `--events-output` だけでブラウザなしの記録・正常終了ができる。
- [ ] 0ターン、死亡フレーム、game_endが欠けず、重複もない。
- [ ] 生存者・両者死亡・各種死因を固定盤面テストで確認した。
- [ ] Encode・Close・rename失敗、欠損、新旧CLIの不一致を検出する。
- [ ] 死因と衝突相手を、推定せずエンジン値で保存・表示する。
- [ ] 勝敗と通信異常を分離したまま100試行を集計できる。
- [ ] 保存した敗戦を公式ビューアーで再生し、Deathと盤面が一致する。
- [ ] 旧結果のunknown表示と従来のJSONL形式を維持した。
- [ ] バイナリ・ソース・Goの版・ハッシュ・ライセンスを記録して配布できる。

## 10. 今回の作業で行ったこと・行っていないこと

この手順書の作成では、公式ソースの固定コミット、Goモジュール構成、ビルド対象、死因コード、既存Python側の接続先を確認しました。
CLIのコード変更、ソースのclone、Goのインストール・ビルド、改修版CLIでの実行、既存exeの差し替え、コミット・Pushは行っていません。
現在の対戦ツールの動作は、この文書の追加によって変わりません。
