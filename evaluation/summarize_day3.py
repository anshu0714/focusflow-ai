"""Build Day 3 report tables and standalone SVG figures from completed runs."""
import json
from statistics import median
from xml.sax.saxutils import escape

from common import ROOT

OUT = ROOT / "results"


def chart(filename, heading, bars, maximum):
    height = 65 + len(bars) * 42
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="680" height="{height}" role="img">',
        f"<title>{escape(heading)}</title>",
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="16" y="27" font-family="sans-serif" font-size="18">{escape(heading)}</text>',
    ]
    for index, (label, value, caption) in enumerate(bars):
        y = 48 + 42 * index
        width = 320 * value / maximum
        lines.extend([
            f'<text x="16" y="{y + 15}" font-family="sans-serif" font-size="14">{escape(label)}</text>',
            f'<rect x="190" y="{y}" width="{width:.2f}" height="21" fill="#176c86"/>',
            f'<text x="{198 + width:.2f}" y="{y + 15}" font-family="sans-serif" font-size="14">{escape(caption)}</text>',
        ])
    (OUT / filename).write_text("\n".join(lines + ["</svg>"]), encoding="utf-8")


def main():
    ai = json.loads((OUT / "ai.json").read_text(encoding="utf-8"))
    scheduler = json.loads((OUT / "scheduler.json").read_text(encoding="utf-8"))["cases"]
    summary = ai["summary"]
    if summary["attempts"] != 28 or len(scheduler) != 30:
        raise SystemExit("Run both full evaluations before generating report tables.")
    table = [
        "# Day 3 results",
        "",
        "## Scheduling",
        "",
        "| Method | On-time / eligible | Scheduled / requested min | Validator failures | Repeatable | Median of case runtimes |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    scheduler_bars = []
    for method in ("focusflow", "fifo", "edf"):
        rows = [row for row in scheduler if row["method"] == method]
        on_time = sum(row["on_time"] for row in rows)
        eligible = sum(row["eligible_deadlines"] for row in rows)
        scheduled = sum(row["minutes_scheduled"] for row in rows)
        requested = sum(row["workload_minutes"] for row in rows)
        failures = sum(row["validator_failed"] for row in rows)
        repeatable = sum(row["repeatable"] for row in rows)
        runtime = median(row["median_runtime_ms"] for row in rows)
        table.append(f"| {method} | {on_time}/{eligible} | {scheduled:.0f}/{requested} | "
                     f"{failures} | {repeatable}/{len(rows)} | {runtime:.3f} ms |")
        scheduler_bars.append((method, on_time, f"{on_time}/{eligible}"))
    chart("scheduler-deadlines.svg", "On-time placements among eligible dated tasks",
          scheduler_bars, max(eligible, 1))

    table.extend(["", "## AI extraction", "", "| Metric | Value |", "|---|---:|"])
    for key, value in summary.items():
        display = f"{value:.3f}" if isinstance(value, float) else "N/A" if value is None else value
        table.append(f"| {key.replace('_', ' ')} | {display} |")
    table.extend(["", "## Cases for review", "",
                  "Title matches are automatic. Inspect the paired labels and predictions before reporting field metrics.",
                  "", "| Note | Outcome | Gold tasks | Predicted tasks | Matched tasks |", "|---|---|---:|---:|---:|"])
    for row in ai["cases"]:
        if row["status"] != "valid" or row["matched"] != row["expected_count"] or not row["count_correct"]:
            table.append(f"| {row['id']} | {row['status']} | {row['expected_count']} | "
                         f"{row['predicted_count']} | {row['matched']} |")
    bars = []
    for category in ("single", "multi", "ambiguous"):
        rows = [row for row in ai["cases"] if row["category"] == category]
        correct = sum(row["count_correct"] for row in rows)
        bars.append((category, correct / len(rows), f"{correct}/{len(rows)}"))
    chart("ai-task-count.svg", "Notes with the correct number of extracted tasks", bars, 1)
    (OUT / "day3-tables.md").write_text("\n".join(table) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
