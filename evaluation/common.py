"""Write case-level evidence and summaries locally."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def write_report(name, rows, summary=None):
    output = ROOT / "results"
    output.mkdir(exist_ok=True)
    with (output / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report = {"cases": rows, "summary": summary}
    (output / f"{name}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(summary or {"rows": len(rows)}))
