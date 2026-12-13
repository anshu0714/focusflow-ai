from importlib.util import find_spec
from unittest import TestCase, skipUnless

from replay_demo import demo_inputs
from replay_scheduler import compare, summarize


@skipUnless(find_spec("ortools"), "Install evaluation/requirements-cp-sat.txt")
class ReplayTests(TestCase):
    def test_replay_counts_unscheduled_and_deferred_as_deadline_misses(self):
        rows = compare(*demo_inputs())
        self.assertEqual(len(rows), 16)
        packing = next(row for row in rows if row["workload"] == "packing"
                       and row["method"] == "cp_sat" and row["duration_mode"] == "original")
        self.assertEqual((packing["eligible_deadlines"], packing["replayed_on_time"], packing["unscheduled"]), (3, 2, 1))
        overrun = next(row for row in rows if row["workload"] == "overrun"
                       and row["method"] == "greedy" and row["duration_mode"] == "original")
        self.assertEqual(overrun["deferred"], 1)
        self.assertEqual(overrun["capacity_overrun_seconds"], 600)
        self.assertEqual(overrun["replayed_on_time"], 0)
        self.assertEqual(summarize(rows)["original"]["greedy"]["eligible_deadlines"], 5)

    def test_rejects_a_missing_measured_outcome(self):
        training, testing, workloads = demo_inputs()
        testing.rows.pop()
        with self.assertRaisesRegex(ValueError, "measured holdout outcome"):
            compare(training, testing, workloads)

    def test_adaptive_is_omitted_during_cold_start(self):
        training, testing, workloads = demo_inputs()
        training.rows.clear()
        self.assertEqual({row["duration_mode"] for row in compare(training, testing, workloads)},
                         {"original", "predicted", "fixed"})
