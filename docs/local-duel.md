# ローカルDuelの構成と運用

利用手順は[セットアップ・使い方ガイド](setup-and-usage.md)を参照してください。
この文書では実装の構成、統計の定義、プロセス管理、検証結果を説明します。

## 調査と採用した構成

着手時点では `solo/` と共通 `server.py`、Flask 2.3.2、Windows用CLIがあり、Duel用実装はありませんでした。
`solo/main.py` と未追跡の `solo/cmd.py` にあった利用者の変更はそのまま維持しています。
`solo.cmd` は6×6のSoloを100試合実行して集計する処理ですが、Duelには混在させていません。

|場所|責務|
|---|---|
|`duel.py`|引数、試合の繰り返し、進捗、終了コード、ブラウザ表示|
|`duel/main.py`|開発対象のDuel戦略。`move(state) -> {"move": direction}`|
|`opponents/random_bot.py`, `common.py`|固定の評価用Random Botと衝突判定|
|`opponents/champion/`|開発対象を参照しない、独立した比較対象のスナップショット|
|`server.py`|共通HTTPルート。追加した `create_app()` を既存 `run_server()` も利用|
|`tools/snake_server.py`|戦略の読み込み、HTTP記録、Duel用のローカルHTTP/1.1アダプター|
|`tools/snake_runner.py`|ポート確認、現在のPythonによる起動、HTTP readiness、停止と回収|
|`tools/match_runner.py`|CLI解決、11×11/standard/500msの1試合、結果判定と元データ保存|
|`tools/report.py`, `replay.html`|統計、CSV/JSON、オフラインで開けるリプレイ|
|`tools/update_champion.py`|ラベル付きのChampion更新|
|`tests/test_local_duel.py`|統計、戦略の基本条件、Solo互換性、実対戦、異常系と後始末|

新しい依存関係、Docker、Gitのブランチ切り替え、CIの設定変更はありません。
既存Soloの `run_server()` は従来のFlask開発サーバーのままです。
Duelでは同じFlaskルートを標準ライブラリのHTTPサーバーへ接続します。
Flaskの既存依存であるWerkzeugのWSGIアダプターを利用するため、新規インストールは不要です。
HTTP/1.1で接続を再利用し、100試合などでWindowsの一時TCPポートを使い切る問題を避けます。
このアダプターは127.0.0.1だけで待ち受けるローカル検証用です。

## 対戦条件とCLI

- 幅11、高さ11、`standard`、2つの `--name` と `--url`、`--timeout 500`。
- 餌：CLI標準相当の `--foodSpawnChance 15 --minimumFood 1`。
- 初期Seedは20261114。2試合目以降は1ずつ増加。
- 通常ポートは8000と8001。`--port 8100 --opponent-port 8101` で変更可能。
- 1試合全体が120秒を超えたら実行エラー。`--game-timeout 300` などで変更可能。
- `--output results/my-run` で新規保存先を指定可能。既存フォルダには上書きしない。

同梱CLIの `play --help` と[公式実装](https://github.com/BattlesnakeOfficial/rules/blob/main/cli/commands/play.go)を確認しました。
`--version` はこのバイナリでは未対応です。代わりに実行ごとにCLIのパス・SHA-256を記録します。
調査時の同梱exe SHA-256：
`d11ba1bc56865f128c7be200d49836bf33756b15eea9854656b6bfd9cc9bd7b6`。
保存形式は[公式exporter](https://github.com/BattlesnakeOfficial/rules/blob/main/cli/commands/output.go)と実ファイルを確認しました。
最初にゲーム設定、続いて盤面、最後に `winnerId / winnerName / isDraw` を含むJSONLです。
勝敗はログ文面の推測ではなく、この最終結果で判定します。

Seedを同じにするとCLIの乱数系列を指定できますが、CLI内部のUUID・map順序等により、
同じSeedだけで対戦相手ごとの配置や試合全体の完全一致を保証するものではありません。
正確な事後検証には保存した盤面とHTTP記録を使ってください。
厳密な配置固定・左右を入れ替えた対比較は、今後の評価基盤で扱う項目です。

## 統計の定義

- 勝率と引き分け率の分母は、エラーを除く正常終了試合数。0試合なら `null`。
- `turns` はCLIが保存した**最後の盤面のturn番号**。Duelでは原則、最初の死亡で終了するため、開発Snakeの生存ターンに相当する終了時点。
- CLIの完了ログや `/end` のturnはゲームオーバー判定用の追加処理により、最終盤面より1大きい場合がある。集計には混在させない。
- 平均・中央値・最小・最大、母標準偏差（分母n）、標本標準偏差（分母n−1、n=1ならnull）。
- p25/p75/p95/p99は、昇順の `(n−1) × p` の位置を線形補間。
- `development_decision_ms` は戦略関数の実行時間。全記録試合のmove呼び出しを対象とし、ネットワーク・JSON変換・ログ書き込み時間を含めない。
- HTTPの計測値はCLI保存盤面の `latency` にも残るが、その平均・タイムアウト率等の本格的な評価は未実装。
- 実行エラーは勝敗から除外し、件数とログを保存。統計だけを見て全試合成功と判断しない。

リプレイの最後には `/end` の `you` から死亡したSnakeの体を重ねて表示します。
死亡直前ボタンは最終盤面の1つ前に移動します。API記録、選択方向、体力、体長も確認できます。
死因の自動分類は行いません。盤面と選択方向から検証してください。

## 異常時と後始末

CLI未配置、ポート使用中、importエラー、HTTP起動確認失敗は原因とログの場所を表示します。
使用中の別プロセスを停止したり、そのサーバーで代用したりしません。
起動時の固有トークンをHTTPで確認するので、別のSnakeへの誤接続も避けます。

終了・例外・Ctrl+Cでは、起動したCLIとサーバーをterminateし、5秒で終了しない場合はkill後にwaitします。
Windowsでは子を独立したプロセスグループに置き、親が後始末します。
戦略から別プロセスを起動する構成は想定していません。
Ctrl+C時も完了済み試合のレポートは保存し、途中試合のログは残します。
終了コードは正常0、実行エラー1、Ctrl+C中断130です。
OSからの強制終了・電源断ではPythonの後始末は保証できません。

## 今後の追加

CIや別のベンチマークから `tools.match_runner.run_match()` を呼び出せます。
CLIパーサーやブラウザ起動は1試合の処理に含めていません。
新Botは `move(state)` を実装するモジュールを作り、`OPPONENTS` 辞書に追加してください。
`info/start/end` は省略可能です。

今回の対象外：残り4種の固定Bot（survival / food_hunter / territory / aggressive）、
GitHub Actions、複数Bot総当たり、HTTP応答時間・タイムアウト率・死因の自動分析、厳密な配置固定。
ブラウザの自動目視確認は、WindowsのURL確認制限により実行できていません。
macOS/LinuxのCLI解決処理は実装済みですが、実機確認はWindowsのみです。

## 実装時の検証結果

Windows / Python 3.13.2 / Flask 2.3.2、同梱CLIで検証しました。

- `python -m unittest discover -s tests -v`：17件成功。
- Random対戦100試合：100件正常終了、89勝11敗、実行エラー0件。
- 終了ターン：平均113、中央値104.5、最小25、最大267、母標準偏差55.276。
- Champion対戦：正常終了。比較対象のハッシュ一致も確認。
- HTTPでの同一TCP接続の再利用、11×11・2体・500msの実際の受信状態をテストで確認。
- ポート競合、import失敗、試合全体のタイムアウト、KeyboardInterrupt相当でCLIと2体のサーバーが終了し、ポートを再利用できることを確認。
- Soloのinfo/start/move/endが共通ルートで動作することを確認。Soloの既存ファイルには変更を加えていない。
- リプレイ用HTMLのJavaScriptと、100試合分の生成スクリプトの構文検証に成功。
- `--list`、`--help`、`--no-browser` を確認。ブラウザ自動起動・画面操作の目視確認は未完了。

100試合の出力は実装環境の `results/20261204-144507-966408/` に保存しています。
これは初期baselineとRandomの動作確認結果であり、今後の戦略の強さを保証するものではありません。
最初の100試合ではFlask開発サーバーの接続切断により5件の接続エラーを検出しました。
その失敗ログも保持し、HTTP/1.1アダプターへの修正後に上記100件を再検証しています。
