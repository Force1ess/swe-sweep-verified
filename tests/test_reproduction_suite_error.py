"""Whole-suite errors are not successful partial evaluation reports."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

# Keep interpreter caches out of the vendored-source synchronization check.
sys.dont_write_bytecode = True

SHARED = Path(__file__).resolve().parents[1] / "tasks/swe-sweep__gson/tests/shared"
sys.path.insert(0, str(SHARED))
from swesweep_eval.eval.suites.concrete.reproduction_evaluation import ReproductionEvaluationSuite  # noqa: E402
from swesweep_eval.eval.suites.utils.evaluation import OutputCapture, passed_set  # noqa: E402

spec = importlib.util.spec_from_file_location("grader_suite_error_test", SHARED / "swesweep_grade.py")
grader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grader)


class ReproductionErrorTest(unittest.TestCase):
    def adapter(self, outcomes, error, timed_out=False):
        suite = SimpleNamespace(
            no_targets="fixture", run_tests=lambda *args: (outcomes, len(outcomes), error, timed_out)
        )
        return ReproductionEvaluationSuite(suite)

    def test_empty_or_all_error_report_fails_closed(self):
        for bad_outcomes in ({}, {"synthetic::first": "error"}):
            suite = self.adapter(bad_outcomes, True)
            post, timed_out, captured = suite.run_all(None, "/synthetic", 1, OutputCapture(1000, 10000), "1")
            self.assertIsNone(post)
            self.assertFalse(timed_out)
            self.assertIn("suite reported an error", captured["text"])
            result = {"detail": {}}
            error = grader._compare_visible(post, timed_out, frozenset({"synthetic::first"}), True, result, passed_set)
            self.assertIn("pristine visible suite", error)

    def test_targeted_run_with_empty_or_all_error_report_cannot_resolve(self):
        for bad_outcomes in ({}, {"synthetic::first": "error"}):
            suite = self.adapter(bad_outcomes, True)
            result = grader._new_subtask_result()
            grader._run_targets(
                None,
                suite,
                SimpleNamespace(test_timeout=1, repo="/synthetic"),
                [],
                [],
                OutputCapture(1000, 10000),
                "1",
                result,
            )
            self.assertFalse(result["resolved"])
            self.assertIn("produced no report", result["detail"]["error"])

    def test_populated_report_with_unrelated_error_entries_is_preserved(self):
        # Suites such as Jest/JUnit/Agda/Clippy/DMD set error=True whenever any single spec
        # file or testcase has outcome 'error' (e.g., isomorphic-git's 8 pre-existing ignored
        # broken spec files alongside 329 passing tests). Preserving non-empty reports lets
        # base_tests regression checking and declared F2P matching evaluate real outcomes.
        outcomes = {"synthetic::first": "passed", "broken.spec.js": "error"}
        suite = self.adapter(outcomes, True)
        post, timed_out, _captured = suite.run_all(None, "/synthetic", 1, OutputCapture(1000, 10000), "1")
        self.assertEqual(post, outcomes)
        self.assertFalse(timed_out)
        result = {"detail": {}}
        error = grader._compare_visible(post, timed_out, frozenset({"synthetic::first"}), True, result, passed_set)
        self.assertEqual(error, "")
        self.assertTrue(result["visible_ok"])

    def test_empty_base_pass_ignores_whole_suite_no_report_but_still_fails_timeout(self):
        # Tasks without a must-pass list (datafusion, dmd, jest, oxc, phpspreadsheet, sunpy)
        # already produced no whole-suite report on pristine baseline; PR #30 must not zero them.
        for oracle in (False, True):
            result = {"detail": {}}
            error = grader._compare_visible(None, False, frozenset(), oracle, result, passed_set)
            self.assertEqual(error, "")
            self.assertTrue(result["visible_ok"])
            self.assertEqual(result["regressions"], [])
        # Timeout still fails closed even when base_pass is empty.
        result = {"detail": {}}
        error = grader._compare_visible(None, True, frozenset(), False, result, passed_set)
        self.assertEqual(error, "")
        self.assertFalse(result["visible_ok"])

    def test_normal_outcomes_and_timeout_contract_are_preserved(self):
        for outcomes in ({"synthetic::first": "passed"}, {"synthetic::first": "failed"}):
            suite = self.adapter(outcomes, False)
            actual, timed_out, _captured = suite.run_selected(
                None, "/synthetic", [], [], 1, OutputCapture(1000, 10000), "1"
            )
            self.assertEqual(actual, outcomes)
            self.assertFalse(timed_out)
        suite = self.adapter({"synthetic::first": "passed"}, False, True)
        actual, timed_out, _captured = suite.run_selected(
            None, "/synthetic", [], [], 1, OutputCapture(1000, 10000), "1"
        )
        self.assertIsNone(actual)
        self.assertTrue(timed_out)


if __name__ == "__main__":
    unittest.main()
