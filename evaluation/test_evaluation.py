import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.ai.base import AIProviderTimeout
from app.schemas import AIProviderOutput
from common import ROOT
from evaluate_ai import evaluate, score
from evaluate_scheduler import evaluate as evaluate_scheduler


class EvaluationTests(unittest.IsolatedAsyncioTestCase):
    def test_datasets_and_scheduler(self):
        notes = json.loads((ROOT / "ai_notes.json").read_text(encoding="utf-8"))
        self.assertEqual(len({note["id"] for note in notes}), 28)
        self.assertEqual({note["category"] for note in notes}, {"single", "multi", "ambiguous"})
        cases = json.loads((ROOT / "scheduler_scenarios.json").read_text(encoding="utf-8"))
        rows = [row for case in cases for row in evaluate_scheduler(case)]
        self.assertEqual(len(rows), 30)
        self.assertTrue(all(not row["validator_failed"] and row["repeatable"] for row in rows))
        self.assertTrue(all(row["expected_reasons"] == row["correct_reasons"] for row in rows))
        overload = {row["method"]: row["on_time"] for row in rows if row["scenario"] == "overload"}
        self.assertGreater(overload["edf"], overload["fifo"])

    async def test_ai_success_and_timeout_are_counted(self):
        prediction = AIProviderOutput.model_validate({"suggestions": [{
            "title": "Read database chapter", "estimated_minutes": 45, "priority": "HIGH",
            "priority_explanation": "Explicit priority",
        }]})
        with patch("evaluate_ai.OllamaProvider") as provider, patch("evaluate_ai.write_report") as report:
            provider.return_value.extract_tasks = AsyncMock(side_effect=[prediction, AIProviderTimeout()])
            self.assertTrue(await evaluate(SimpleNamespace(model="mock", timeout=1, limit=2)))
        _, rows, summary = report.call_args.args
        self.assertEqual(rows[1]["status"], "AIProviderTimeout")
        self.assertEqual(summary["validity_rate"], 0.5)
        self.assertEqual(summary["task_recall"], 0.5)
        self.assertEqual(summary["duration_mae_minutes"], 5)
        label = dict(action="read database chapter", due_at=None, priority=None, estimated_minutes=None)
        self.assertEqual(score([label], prediction.suggestions * 2)["matched"], 1)
