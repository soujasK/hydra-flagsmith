"""Coverage accounting checks independent of SDK evaluation semantics."""
from contextlib import redirect_stdout
import io
import itertools
import json
from pathlib import Path
import tempfile
import sys
import unittest
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen
from unittest.mock import patch

from hydra import CampaignCoverage, generate, main, run_campaign
import workbench


class CampaignAccounting(unittest.TestCase):
    def test_frozen_batch_with_missing_worker_reports_zero_coverage(self):
        scenario = next(generate(7, 1))
        snapshot = workbench.digest(scenario["document"])
        frozen = {"scenario": scenario, "snapshot": snapshot}
        with ThreadingHTTPServer(("127.0.0.1", 0), workbench.Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(workbench, "SANDBOX_SNAPSHOT", frozen), patch(
                    "hydra.subprocess.run", side_effect=FileNotFoundError("node")
                ):
                    url = f"http://127.0.0.1:{server.server_port}/api/sandbox/variants/{snapshot}/replay"
                    with urlopen(Request(url, data=b"{}"), timeout=10) as response:
                        result = json.load(response)
                self.assertEqual((result["complete"], result["evaluated"], result["requested"]), (False, 0, 4))
                self.assertTrue(all(row["report"]["verdict"] == "INFRA_ERROR" for row in result["evaluations"]))
            finally:
                server.shutdown()
                thread.join()

    def test_unsupported_sandbox_capture_cannot_enter_portable_history(self):
        scenario = next(generate(7, 1))
        with patch.object(workbench, "db") as database, self.assertRaises(ValueError):
            workbench.record_sandbox_campaign({"scenario": scenario, "snapshot": workbench.digest(scenario["document"])})
        database.assert_not_called()

    def run_coverage(self, count, family="segment-precedence", stop=lambda: None, verdict="PASS"):
        coverage = CampaignCoverage(count)
        samples = []
        with patch("hydra.evaluate", return_value={"verdict": verdict}):
            result = run_campaign(7, count, False, (family,), coverage,
                                  lambda scenario, report: samples.append(scenario) if scenario else None,
                                  stop)
        self.assertEqual(result["generated"], result["distinct_valid"] + result["duplicates"] + result["rejected"])
        self.assertEqual(result["attempted"], result["evaluated"] + result["evaluation_errors"])
        return result, samples

    def test_requested_count_fulfilled(self):
        result, samples = self.run_coverage(4)
        self.assertEqual((result["state"], result["evaluated"], len(samples)), ("completed", 4, 4))
        self.assertEqual(result["reason"], "requested_count_met")

    def test_finite_generator_and_deterministic_accounting(self):
        first, inputs = self.run_coverage(30)
        self.assertEqual((first, inputs), self.run_coverage(30))
        self.assertEqual(first["state"], "generator_exhausted")
        self.assertEqual(first["reason"], "finite_scenario_space_exhausted")
        self.assertEqual((first["requested"], first["evaluated"]), (30, 12))
        self.assertGreater(first["duplicates"], 0)

    def test_duplicate_heavy_and_invalid_candidates_reach_attempt_limit(self):
        sample = next(generate(7, 1))
        invalid = {**sample, "schema": 999}
        stream = [invalid] + list(itertools.repeat(sample, 23))
        with patch("hydra.candidates", return_value=iter(stream)):
            outcome, _ = self.run_coverage(2, "trait-boundary")
        self.assertEqual(outcome["state"], "partially_completed")
        self.assertEqual(outcome["reason"], "candidate_attempt_limit_reached")
        self.assertEqual((outcome["duplicates"], outcome["rejected"], outcome["evaluated"]), (22, 1, 1))

    def test_cancel_does_not_start_another_evaluation(self):
        coverage = CampaignCoverage(4)
        with patch("hydra.evaluate", return_value={"verdict": "PASS"}) as evaluate:
            outcome = run_campaign(7, 4, False, ("segment-precedence",), coverage,
                                   lambda *_: None,
                                   lambda: "cancel_requested" if coverage.counts["evaluated"] else None)
        self.assertEqual(outcome["state"], "cancelled")
        self.assertEqual(outcome["reason"], "cancel_requested")
        self.assertEqual(outcome["evaluated"], 1)
        self.assertEqual(evaluate.call_count, 1)

    def test_cancel_after_generation_counts_skipped_case(self):
        coverage = CampaignCoverage(4)
        with patch("hydra.evaluate") as evaluate:
            outcome = run_campaign(7, 4, False, ("segment-precedence",), coverage,
                                   lambda *_: None,
                                   lambda: "cancel_requested" if coverage.counts["distinct_valid"] else None)
        self.assertEqual((outcome["state"], outcome["attempted"], outcome["skipped"]), ("cancelled", 0, 1))
        evaluate.assert_not_called()

    def test_infrastructure_failure_is_not_an_evaluation(self):
        result, _ = self.run_coverage(4, verdict="INFRA_ERROR")
        self.assertEqual((result["state"], result["reason"]), ("failed", "evaluation_infra_error"))
        self.assertEqual((result["distinct_valid"], result["attempted"], result["evaluated"]), (1, 1, 0))

    def test_cli_coverage_gate_fails_and_explicit_lower_floor_passes(self):
        for minimum, expected in ((30, 1), (12, 0)):
            out = io.StringIO()
            argv = ["hydra", "fuzz", "--seed", "7", "--cases", "30",
                    "--family", "segment-precedence", "--min-evaluated", str(minimum)]
            with patch.object(sys, "argv", argv), patch("hydra.evaluate", return_value={"verdict": "PASS"}), redirect_stdout(out):
                self.assertEqual(main(), expected)
            summary = json.loads(out.getvalue().splitlines()[-1])
            self.assertEqual(summary["coverage_gate_passed"], expected == 0)

    def test_legacy_and_restarted_records_keep_known_counts(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(workbench, "DB", Path(directory) / "case.sqlite"):
            with workbench.db() as db:
                db.execute("CREATE TABLE runs(id TEXT PRIMARY KEY, state TEXT, settings TEXT)")
                for key, state in (("old", "completed"), ("new", "running")):
                    db.execute("INSERT INTO runs(id,state,settings) VALUES(?,?,?)",
                               (key, state, json.dumps({"count": 30})))
            workbench.initialize()
            with workbench.db() as db:
                old, new = [workbench.run_record(db, row) for row in db.execute("SELECT * FROM runs ORDER BY rowid")]
            self.assertEqual(old["coverage"]["state"], "partially_completed")
            self.assertIsNone(old["coverage"]["generated"])
            self.assertEqual(new["coverage"]["reason"], "workbench_restarted")
