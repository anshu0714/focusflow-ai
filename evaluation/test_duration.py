from datetime import UTC, datetime, timedelta
import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from uuid import uuid4

from duration_snapshot import Observation, Snapshot, capture
from evaluate_duration import evaluate


ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)


def row(day, participant="p01", actual=900):
    start = ORIGIN + timedelta(days=day)
    return Observation(participant=participant, task=uuid4(), started_at=start,
                       completed_at=start + timedelta(seconds=actual), estimate_seconds=600,
                       actual_seconds=actual)


def snapshot(day, rows):
    return Snapshot(captured_at=ORIGIN + timedelta(days=day), rows=rows)


class DurationEvaluationTests(TestCase):
    def test_frozen_holdout_and_paired_buffers(self):
        history = snapshot(20, [row(i, actual=900 if i < 5 else 1200) for i in range(15)])
        holdout = snapshot(40, [row(19), row(21, actual=1200)])
        result = evaluate(history, holdout)
        self.assertEqual(result["test_count"], 1)
        self.assertEqual(result["original_estimate"]["mae_minutes"], 10)
        self.assertEqual(result["learned_with_cold_start"]["mae_minutes"], 5)
        self.assertEqual(result["fixed_20_percent"]["coverage"], 0)
        self.assertEqual(result["historical_upper_residual"], {"coverage": 1, "mean_buffer_minutes": 5})

    def test_grouping_excludes_test_participant_and_cold_start(self):
        history = snapshot(20, [row(i) for i in range(5)])
        holdout = snapshot(40, [row(21)])
        self.assertEqual(evaluate(history, holdout)["adjusted_count"], 1)
        grouped = evaluate(history, holdout, grouped=True)
        self.assertEqual(grouped["adjusted_count"], 0)
        self.assertEqual(grouped["original_estimate"], grouped["learned_with_cold_start"])
        self.assertIsNone(grouped["fixed_20_percent"])

    def test_rejects_impossible_snapshot_timeline(self):
        with self.assertRaises(ValueError):
            snapshot(1, [row(2)])

    def test_capture_keeps_only_owned_clean_timer_tasks(self):
        account, other = uuid4(), uuid4()
        clean, corrected, manual, foreign = [uuid4() for _ in range(4)]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "pilot.sqlite"
            with sqlite3.connect(path) as conn:
                conn.executescript("""
                    CREATE TABLE users (id TEXT);
                    CREATE TABLE tasks (id TEXT, user_id TEXT, status TEXT, completed_at TEXT);
                    CREATE TABLE task_time_entries (
                        id TEXT, task_id TEXT, user_id TEXT, source TEXT, started_at TEXT,
                        stopped_at TEXT, estimate_minutes INTEGER, duration_seconds INTEGER,
                        corrected_seconds INTEGER
                    );
                """)
                conn.execute("INSERT INTO users VALUES (?)", (str(account),))
                for task, owner, source, correction in [
                    (clean, account, "TIMED", None), (corrected, account, "TIMED", 20),
                    (manual, account, "MANUAL", None), (foreign, other, "TIMED", None),
                ]:
                    conn.execute("INSERT INTO tasks VALUES (?, ?, 'COMPLETED', '2026-01-01 10:00:00')", (str(task), str(owner)))
                    conn.execute("INSERT INTO task_time_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                 (str(uuid4()), str(task), str(owner), source, "2026-01-01 09:00:00",
                                  "2026-01-01 09:15:00", 10, 900, correction))
            conn.close()
            result = capture(path, account, "p01")
            self.assertEqual([(item.task, item.estimate_seconds, item.actual_seconds) for item in result.rows],
                             [(clean, 600, 900)])
