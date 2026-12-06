"""Evaluate the production Ollama adapter on synthetic notes without the API or DB."""
import argparse
import asyncio
import json
import re
from datetime import datetime
from statistics import mean
from time import perf_counter

from app.ai.base import AIProviderError, AIProviderInvalidResponse
from app.ai.ollama import OllamaProvider
from common import ROOT, write_report


def tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def score(expected, suggestions):
    # Pair each task at most once using title overlap. Save every pair for review.
    candidates = []
    for i, label in enumerate(expected):
        left = tokens(label["action"])
        for j, suggestion in enumerate(suggestions):
            right = tokens(suggestion.title)
            similarity = len(left & right) / len(left | right)
            if similarity >= 0.5:
                candidates.append((-similarity, i, j))
    pairs, used_expected, used_predicted = [], set(), set()
    for _, i, j in sorted(candidates):
        if i not in used_expected and j not in used_predicted:
            pairs.append((i, j))
            used_expected.add(i)
            used_predicted.add(j)
    duration_errors = []
    deadline_correct = priority_correct = priority_labels = 0
    for i, j in pairs:
        label, prediction = expected[i], suggestions[j]
        due = datetime.fromisoformat(label["due_at"]) if label["due_at"] else None
        deadline_correct += prediction.due_at == due
        if label["priority"] is not None:
            priority_labels += 1
            priority_correct += prediction.priority == label["priority"]
        if label["estimated_minutes"] is not None:
            duration_errors.append(abs(prediction.estimated_minutes - label["estimated_minutes"]))
    return dict(matches=pairs, matched=len(pairs), deadline_correct=deadline_correct,
                priority_correct=priority_correct, matched_priority_labels=priority_labels,
                duration_errors=duration_errors)


def summarize(rows):
    valid = [row for row in rows if row["status"] == "valid"]
    errors = [error for row in valid for error in row["duration_errors"]]
    matched = sum(row["matched"] for row in valid)
    predicted = sum(row["predicted_count"] for row in valid)
    labeled = sum(row["expected_count"] for row in rows)
    priorities = sum(row["matched_priority_labels"] for row in valid)
    return dict(attempts=len(rows), valid=len(valid), validity_rate=len(valid) / len(rows),
                provider_failure_rate=sum(r["status"] not in {"valid", "invalid_output"} for r in rows) / len(rows),
                task_count_accuracy=sum(r["count_correct"] for r in rows) / len(rows),
                task_precision=matched / predicted if predicted else None, task_recall=matched / labeled,
                matched_tasks=matched, labeled_tasks=labeled,
                matched_deadline_accuracy=sum(r["deadline_correct"] for r in valid) / matched if matched else None,
                matched_priority_accuracy=sum(r["priority_correct"] for r in valid) / priorities if priorities else None,
                matched_priority_labels=priorities, matched_duration_labels=len(errors),
                duration_mae_minutes=mean(errors) if errors else None,
                mean_latency_ms=mean(row["latency_ms"] for row in rows))


async def evaluate(args):
    dataset = json.loads((ROOT / "ai_notes.json").read_text(encoding="utf-8"))
    provider = OllamaProvider("http://127.0.0.1:11434", args.model, args.timeout)
    rows = []
    for case in dataset[:args.limit]:
        tick = perf_counter()
        suggestions = []
        status = "valid"
        try:
            suggestions = (await provider.extract_tasks(case["note"])).suggestions
        except AIProviderInvalidResponse:
            status = "invalid_output"
        except AIProviderError as exc:
            status = type(exc).__name__
        latency = (perf_counter() - tick) * 1000
        rows.append(dict(id=case["id"], category=case["category"], model=args.model, status=status,
                         latency_ms=latency, expected_count=len(case["expected"]),
                         predicted_count=len(suggestions),
                         count_correct=status == "valid" and len(suggestions) == len(case["expected"]),
                         **score(case["expected"], suggestions),
                         predictions=[item.model_dump(mode="json") for item in suggestions]))
        print(case["id"], status, flush=True)
    write_report("ai", rows, summarize(rows))
    return any(row["status"] == "valid" for row in rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if not asyncio.run(evaluate(args)):
        raise SystemExit("No valid Ollama responses. See the output for failure details.")
