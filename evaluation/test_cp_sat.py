from importlib.util import find_spec
from unittest import TestCase, skipUnless

from evaluate_scheduler import PACKING_CASE, evaluate


@skipUnless(find_spec("ortools"), "Install evaluation/requirements-cp-sat.txt")
class ConstraintSchedulingTests(TestCase):
    def test_cp_sat_can_pack_more_deadlines_under_the_same_rules(self):
        greedy, optimized = evaluate(PACKING_CASE, compare_cp_sat=True)
        self.assertEqual(greedy["on_time"], 1)
        self.assertEqual(optimized["on_time"], 2)
        self.assertEqual(optimized["solver_status"], "OPTIMAL")
        self.assertIsNone(optimized["fallback"])
        self.assertFalse(optimized["validator_failed"])

    def test_zero_solve_budget_reports_greedy_fallback(self):
        greedy, optimized = evaluate(PACKING_CASE, compare_cp_sat=True, time_limit=0)
        self.assertEqual(optimized["solver_status"], "UNKNOWN")
        self.assertEqual(optimized["fallback"], "no_solver_solution")
        self.assertEqual(optimized["on_time"], greedy["on_time"])
        self.assertFalse(optimized["validator_failed"])
