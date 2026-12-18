"""Aggregate fixed PR matchups, including partial or failed tournaments."""
import csv
from html import escape
from itertools import combinations
import json
from pathlib import Path

from .report import describe, summarize, write_report


def matchups(participants):
    for first, second in combinations(participants, 2):
        yield f"{first['id']}-vs-{second['id']}", first, second


def read_results(directory):
    return [json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(directory.glob("game-*/result.json"))]


def collect(output, manifest):
    """Build the standings from saved results, also after interruption."""
    output = Path(output)
    participants = manifest["participants"]
    games = manifest["games_per_pair"]
    totals = {p["id"]: dict(id=p["id"], name=p["name"], requested=0,
                           attempted=0, completed=0, wins=0, losses=0, draws=0,
                           errors=0, turns=[], decision_ms=[]) for p in participants}
    pairs = []
    for key, first, second in matchups(participants):
        directory = output / "matches" / key
        results = read_results(directory)
        summary = summarize(results, games)
        counts = summary["outcomes"]
        pair = dict(directory=f"matches/{key}", a=first["id"], b=second["id"],
                    requested=games, attempted=summary["attempted"], completed=summary["completed"],
                    wins_a=counts.get("win", 0), wins_b=counts.get("loss", 0),
                    draws=counts.get("draw", 0), errors=summary["errors"],
                    win_rate_a=summary["win_rate"],
                    win_rate_b=counts.get("loss", 0) / summary["completed"] if summary["completed"] else None,
                    turns=summary["turns"],
                    decision_ms_a=summary["development_decision_ms"],
                    decision_ms_b=describe([ms for r in results for ms in r.get("opponent_decision_ms", [])]))
        pairs.append(pair)
        for candidate, role, wins, losses in (
            (first, "development", pair["wins_a"], pair["wins_b"]),
            (second, "opponent", pair["wins_b"], pair["wins_a"]),
        ):
            row = totals[candidate["id"]]
            row["requested"] += games
            for field in ("attempted", "completed", "draws", "errors"):
                row[field] += pair[field]
            row["wins"] += wins
            row["losses"] += losses
            row["turns"].extend(r["turns"] for r in results if r["status"] == "completed")
            row["decision_ms"].extend(ms for r in results for ms in r.get(f"{role}_decision_ms", []))
        if directory.is_dir():
            metadata = dict(participants=[first, second], development_name=first["name"],
                            opponent_name=second["name"], board=[11, 11],
                            timeout_ms=500, first_seed=manifest["seed"],
                            cli_sha256=manifest.get("cli_sha256"))
            write_report(directory, results, summary, metadata)

    standings = list(totals.values())
    for row in standings:
        row["win_rate"] = row["wins"] / row["completed"] if row["completed"] else None
        row["turns"] = describe(row["turns"])
        row["decision_ms"] = describe(row["decision_ms"])
    standings.sort(key=lambda row: -row["win_rate"] if row["win_rate"] is not None else 1)
    rank = None
    previous = None
    for index, row in enumerate(standings, 1):
        if row["win_rate"] is None:
            row["rank"] = None
            continue
        if row["win_rate"] != previous:
            rank = index
        row["rank"] = rank
        previous = row["win_rate"]
    completed = sum(pair["completed"] for pair in pairs)
    requested = sum(pair["requested"] for pair in pairs)
    return dict(standings=standings, matchups=pairs, requested=requested, completed=completed,
                attempted=sum(pair["attempted"] for pair in pairs),
                errors=sum(pair["errors"] for pair in pairs),
                final=bool(manifest.get("prepared") and pairs and completed == requested
                           and not manifest["errors"]))


def percent(value):
    return "—" if value is None else f"{value:.1%}"


def number(value):
    return "—" if value is None else f"{value:.2f}"


def stat(row, group, key):
    return (row[group] or {}).get(key)


def markdown_text(value):
    return escape(str(value)).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")


def markdown(manifest, summary):
    state = "確定結果" if summary["final"] else "暫定結果（未完了またはエラーあり）"
    lines = ["# Duel PR Tournament", "", state, "",
             f"正常終了 {summary['completed']}/{summary['requested']} 試合、"
             f"実行エラー {summary['errors']} 件、未実行 {summary['requested'] - summary['attempted']} 件。",
             "", "11×11 / Standard Duel / 500ms / "
             f"{manifest['games_per_pair']} 試行/組 / 開始Seed {manifest['seed']}", "",
             "## 参加候補", ""]
    for participant in manifest["participants"]:
        lines.append(f"- {participant['name']} {markdown_text(participant.get('title', ''))} "
                     f"@ `{participant.get('commit') or '未取得'}`")
    lines.extend(["", "## 除外されたPR", ""])
    for participant in manifest["excluded"]:
        lines.append(f"- {participant['name']} {markdown_text(participant['title'])} — "
                     f"{markdown_text(participant['reason'])}")
    for error in manifest["errors"]:
        lines.append(f"- 実行準備・処理エラー {markdown_text(error)}")
    if not manifest["participants"]:
        lines.extend(["", "参加条件を満たす候補がありません。"])
        return "\n".join(lines) + "\n"
    lines.extend(["", "## 総合順位", "",
                  "| 順位 | 候補 | 勝 | 敗 | 分 | 勝率 | 正常/予定 | エラー | 平均ターン | 平均ms | 最大ms | p95 ms | p99 ms |",
                  "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for row in summary["standings"]:
        latency = [number(stat(row, "decision_ms", key)) for key in ("mean", "max", "p95", "p99")]
        lines.append("| " + " | ".join(map(str, [row["rank"] or "—", row["name"], row["wins"],
                     row["losses"], row["draws"], percent(row["win_rate"]),
                     f"{row['completed']}/{row['requested']}", row["errors"],
                     number(stat(row, "turns", "mean")), *latency])) + " |")
    ids = [p["id"] for p in manifest["participants"]]
    names = {p["id"]: p["name"] for p in manifest["participants"]}
    rates = {}
    for pair in summary["matchups"]:
        rates[pair["a"], pair["b"]] = pair["win_rate_a"]
        rates[pair["b"], pair["a"]] = pair["win_rate_b"]
    lines.extend(["", "## 対戦表（行の候補から見た勝率）", "",
                  "| 候補 | " + " | ".join(names[i] for i in ids) + " |",
                  "|---|" + "---:|" * len(ids)])
    for first in ids:
        lines.append("| " + names[first] + " | " +
                     " | ".join(percent(rates.get((first, second))) for second in ids) + " |")
    lines.extend(["", "## 組み合わせ別の結果", "",
                  "| A（水色） | B（オレンジ） | A勝 | B勝 | 分 | 正常/予定 | エラー |",
                  "|---|---|---:|---:|---:|---:|---:|"])
    for pair in summary["matchups"]:
        lines.append(f"| {names[pair['a']]} | {names[pair['b']]} | {pair['wins_a']} | "
                     f"{pair['wins_b']} | {pair['draws']} | {pair['completed']}/{pair['requested']} | {pair['errors']} |")
    lines.extend(["", "勝率の分母は正常終了試合数です。応答時間は各戦略のmove関数の処理時間です。",
                  "", "## リプレイ", "",
                  "Artifactsから結果をダウンロードして展開し、リポジトリのルートで実行します。"])
    if summary["matchups"]:
        lines.extend(["", "```powershell",
                      f"python replay.py \"tournament-results/{summary['matchups'][0]['directory']}\"", "```"])
    return "\n".join(lines) + "\n"


def write_csv(path, rows, columns):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_tournament_report(output, manifest):
    output = Path(output)
    summary = collect(output, manifest)
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = [dict(row, mean_turns=stat(row, "turns", "mean"),
                 **{f"decision_ms_{key}": stat(row, "decision_ms", key)
                    for key in ("mean", "max", "p95", "p99")}) for row in summary["standings"]]
    write_csv(output / "standings.csv", rows, ["rank", "id", "name", "requested", "attempted", "completed",
              "wins", "losses", "draws", "errors", "win_rate", "mean_turns",
              "decision_ms_mean", "decision_ms_max", "decision_ms_p95", "decision_ms_p99"])
    write_csv(output / "matchups.csv", summary["matchups"], ["a", "b", "requested", "attempted",
              "completed", "wins_a", "wins_b", "draws", "errors", "win_rate_a", "win_rate_b", "directory"])
    (output / "summary.md").write_text(markdown(manifest, summary), encoding="utf-8")
    return summary
