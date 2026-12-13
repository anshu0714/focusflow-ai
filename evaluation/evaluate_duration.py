"""Evaluate duration forecasts on two explicitly frozen pilot snapshots."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean, median

from duration_snapshot import Snapshot


def point_estimate(estimate: int, ratios: list[float]) -> int:
    return max(1, ceil(estimate * median(ratios))) if len(ratios) >= 5 else estimate


def held_out_rows(training: Snapshot, testing: Snapshot):
    if training.captured_at >= testing.captured_at:
        raise ValueError("The training snapshot must precede the test snapshot.")
    targets = [row for row in testing.rows if row.started_at > training.captured_at]
    training_keys = {row.task for row in training.rows}
    if any(row.task in training_keys for row in targets):
        raise ValueError("A test task also appears in the training snapshot.")
    return targets


def forecast(estimate: int, history: list) -> tuple[int, int | None, bool]:
    history = sorted(history, key=lambda old: (old.started_at, old.participant, old.task))
    calibration_size = max(10, len(history) // 3)
    calibration = history[-calibration_size:]
    fit = [old for old in history[:-calibration_size] if old.completed_at < calibration[0].started_at]
    buffered = len(fit) >= 5 and len(calibration) >= 10
    ratios = [old.actual_seconds / old.estimate_seconds for old in (fit if buffered else history)]
    prediction = point_estimate(estimate, ratios)
    if not buffered:
        return prediction, None, len(ratios) >= 5
    residuals = sorted(old.actual_seconds - point_estimate(old.estimate_seconds, ratios) for old in calibration)
    return prediction, max(0, residuals[ceil(0.8 * len(residuals)) - 1]), True


def evaluate(training: Snapshot, testing: Snapshot, grouped: bool = False) -> dict:
    targets = held_out_rows(training, testing)
    if not targets:
        return {"test_count": 0, "status": "no_tasks_started_after_training_snapshot"}

    baseline_errors, learned_errors = [], []
    fixed, adaptive = [], []
    adjusted = 0
    for row in targets:
        history = [old for old in training.rows
                   if (old.participant != row.participant if grouped else old.participant == row.participant)]
        prediction, buffer, is_adjusted = forecast(row.estimate_seconds, history)
        adjusted += is_adjusted
        baseline_errors.append(row.estimate_seconds - row.actual_seconds)
        learned_errors.append(prediction - row.actual_seconds)
        if buffer is not None:
            fixed.append((ceil(prediction / 5), prediction, row.actual_seconds))
            adaptive.append((buffer, prediction, row.actual_seconds))

    def error_summary(errors):
        return {"mae_minutes": mean(map(abs, errors)) / 60, "bias_minutes": mean(errors) / 60}

    def buffer_summary(records):
        return {
            "coverage": mean(actual <= prediction + buffer for buffer, prediction, actual in records),
            "mean_buffer_minutes": mean(buffer for buffer, _, _ in records) / 60,
        } if records else None

    return {
        "test_count": len(targets),
        "adjusted_count": adjusted,
        "buffer_comparison_count": len(fixed),
        "original_estimate": error_summary(baseline_errors),
        "learned_with_cold_start": error_summary(learned_errors),
        "fixed_20_percent": buffer_summary(fixed),
        "historical_upper_residual": buffer_summary(adaptive),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("training", type=Path)
    parser.add_argument("testing", type=Path)
    parser.add_argument("--grouped", action="store_true", help="Exclude the entire test participant from training.")
    args = parser.parse_args()
    try:
        training, testing = (Snapshot.model_validate_json(path.read_bytes()) for path in (args.training, args.testing))
        report = evaluate(training, testing, args.grouped)
    except (OSError, ValueError):
        parser.exit(2, "Invalid or incompatible pilot snapshots. See evaluation/README.md.\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
