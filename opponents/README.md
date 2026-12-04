# 評価Bot・Championの管理と出典

## 実装済み

|名前|実装・戦略|出典とライセンス|変更・採否|
|---|---|---|---|
|random|`random_bot.py`。壁と全Snakeの現在の体を避け、同等以上の相手の次の頭位置も可能な範囲で避けてランダム選択。候補なしならup|今回の独自実装。ルートのAGPL-3.0に従う。一般的な安全手選択と公式APIインターフェースを使用|外部Botのコードコピーなし。しっぽは保守的に占有扱い。Seedとturnを使い、UUIDには依存しない乱択|
|champion|`champion/main.py`。Flood Fill領域評価と危険な頭部衝突の回避、同点なら餌の近さを評価|今回の `duel/main.py` 初期実装の独立コピー。ルートのAGPL-3.0に従う|暫定baseline-v1。最良の選定を代行するものではない。開発ファイルをimportしない|

開発Snakeと評価Botはコードを共有しません。固定Botを変更する場合は評価基準の変更として扱ってください。
Championはチームの決定で更新します。

## Championの更新

チームで採用した実装を `duel/main.py` に置き、リポジトリのルートで実行します。

```powershell
python -m tools.update_champion --label week-02
python duel.py --opponent champion
```

この操作は `opponents/champion/main.py` と `version.json` を更新し、`duel/main.py` は変更しません。
`version.json` にラベル、元のGit HEAD、実際のファイルのSHA-256を記録します。
作業ツリーに未コミットの変更があれば、それも含めた内容をコピーするため、正確な比較にはSHA-256を使用します。
チームの通常のレビュー手順で `opponents/champion/` をGitへ登録・共有してください。
このツールはコミット・Push・ブランチ切り替えを行いません。

初期の更新ツールは自己完結した `main.py` 用です。
戦略を複数ファイルに分割した場合は、補助モジュールもChampion側へ独立コピーし、相対importを修正し、
バージョン情報を更新してください。可変の `duel/` や `solo/` へのimportは比較対象の固定を壊すため、更新ツールで拒否します。
実行時にも `main.py` と記録したハッシュの一致を確認します。

## 既存Botの調査（2026-12-04）

[snake-zoo](https://github.com/BattlesnakeOfficial/snake-zoo)の登録manifestを取得し、元リポジトリを確認しました。
snake-zoo本体やDockerは導入していません。登録全20Botは次の9リポジトリに対応していました。

|元リポジトリ|登録Bot・言語|ライセンス確認と採否|
|---|---|---|
|[coreyja/battlesnake-rs](https://github.com/coreyja/battlesnake-rs)|Arthur / Bob / Carter / Devin / Eric / Frank / George / Hobbs / Irene / Jump Flooding（Rust）|本文未確認、コピーなし。Rustの探索・実行基盤の移植を今回は行わない|
|[altersaddle/untimely-neglected-wearable](https://github.com/altersaddle/untimely-neglected-wearable)|Untimely Neglected Wearable（Python）|[MIT本文](https://github.com/altersaddle/untimely-neglected-wearable/blob/master/LICENSE)を取得・確認。著作権表記は2018 Battlesnake Inc.。候補として保留、コピーなし|
|[Nettogrof/nessegrev-java-dev](https://github.com/Nettogrof/nessegrev-java-dev)|Expert / Flood / Right（Java）|本文未確認、コピーなし。Java依存と移植を今回は避ける|
|[wrenger/snork](https://github.com/wrenger/snork)|Snork（Rust）|本文未確認、コピーなし。Minimax等の移植コストが高い|
|[TheApX/battlesnake-hungry](https://github.com/TheApX/battlesnake-hungry)|The Very Hungry Caterpillar（C++）|本文未確認、コピーなし。餌探索の考え方の候補|
|[calvinl4/battlesnake-winter-2022](https://github.com/calvinl4/battlesnake-winter-2022)|battlesnake-minimax（JavaScript）|本文未確認、コピーなし。Python以外の実行環境は追加しない|
|[smallsco/robosnake](https://github.com/smallsco/robosnake)|Robosnake（Lua）|本文未確認、コピーなし。探索実装の移植は保留|
|[jhawthorn/snek](https://github.com/jhawthorn/snek)|Snek（Ruby）|本文未確認、コピーなし。Python以外の実行環境は追加しない|
|[byte-the-bot/snakebot](https://github.com/byte-the-bot/snakebot)|graeme-hill-snakebot（C++系候補）|元URLのみ確認、ライセンス・実装本文未精査。コピーなし|

公式READMEの一覧より取得したmanifestを優先して記録しています。

snake-zoo以外では[公式Python Starter](https://github.com/BattlesnakeOfficial/starter-snake-python)を確認しました。
[MIT](https://github.com/BattlesnakeOfficial/starter-snake-python/blob/main/LICENSE)、Copyright (c) 2022 Battlesnake Inc.です。
公式 `move(state) -> dict` とHTTPルートは既存プロジェクトが採用済みのため再利用しました。
今回追加したRandomは、公式Starterの未完成の壁・体回避TODOをコピーせず、共通安全手判定を独自に実装しています。
既存のMIT通知は `solo/LICENSE` に維持しています。

Python製Untimely Neglected WearableはFlood Fill・餌探索等の候補ですが、多機能なBot全体を取り込むと、
単純な戦略の違いを比較する評価相手から離れます。今回はRandomとChampionのMVPを優先しました。
残り4種を追加する際は、各戦略を明確にする短い独自実装も選択肢とします。

|未実装Bot|追加方針|
|---|---|
|survival|安全手ごとのFlood Fill領域が広い方向を優先|
|food_hunter|BFSで餌までの経路を求め、到達可能な近い餌を優先|
|territory|自分と相手の到達距離を比較するVoronoi領域評価|
|aggressive|自分が長い場合の頭部衝突候補や相手の退路制限を評価|

今後外部コードを取り込む場合は、採用するコミットのライセンス本文を確認し、著作権・許諾文を同梱し、
コピーしたファイルと変更点をこの文書に追記してください。
