"""Standard-library statistics and an offline, persistent browser replay."""
from collections import Counter
import csv
import json
import math
from pathlib import Path
import statistics


def describe(values):
    if not values:
        return None
    ordered = sorted(values)

    def percentile(p):
        position = (len(ordered) - 1) * p
        low = math.floor(position)
        high = math.ceil(position)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return dict(n=len(values), mean=statistics.mean(values), median=statistics.median(values),
                min=min(values), max=max(values), std_population=statistics.pstdev(values),
                std_sample=statistics.stdev(values) if len(values) > 1 else None,
                p25=percentile(.25), p75=percentile(.75), p95=percentile(.95), p99=percentile(.99))


def summarize(results, requested):
    valid = [r for r in results if r["status"] == "completed"]
    outcomes = Counter(r["outcome"] for r in valid)
    return dict(requested=requested, attempted=len(results), completed=len(valid),
                errors=len(results) - len(valid), outcomes=dict(outcomes),
                win_rate=outcomes["win"] / len(valid) if valid else None,
                draw_rate=outcomes["draw"] / len(valid) if valid else None,
                turns=describe([r["turns"] for r in valid]),
                development_decision_ms=describe([ms for r in results for ms in r.get("development_decision_ms", [])]))


def write_script(path, assignment, data):
    # Safe as a script and usable directly under file:// (no fetch/CORS/server).
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    path.write_text(f"{assignment}({payload});\n", encoding="utf-8")


def write_report(directory, results, summary, metadata):
    (directory / "summary.json").write_text(json.dumps(dict(summary=summary, metadata=metadata), ensure_ascii=False, indent=2), encoding="utf-8")
    columns = ["directory", "seed", "opponent", "status", "outcome", "turns", "elapsed_seconds", "error"]
    with (directory / "results.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)
    write_script(directory / "summary.js", "loadSummary", dict(results=results, summary=summary, metadata=metadata))
    (directory / "index.html").write_text(Path(__file__).with_name("replay.html").read_text(encoding="utf-8"), encoding="utf-8")
