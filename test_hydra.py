import copy
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from hydra import ROOT, bundle, classify, evaluate, generate, minimize, replay, spec_proposal, contract_candidate


class Reliability(unittest.TestCase):
    def scenario(self, injected=False):
        case = next(generate(2718, 1, injected))
        case["traits"]["foo"] = "bar"
        case["document"]["project"]["segments"][0]["rules"][0]["rules"][0]["conditions"][0]["value"] = "bar"
        return case

    def test_seed_and_isolation(self):
        self.assertEqual(list(generate(173, 12)), list(generate(173, 12)))
        self.assertNotEqual(list(generate(173, 2)), list(generate(174, 2)))
        with ThreadPoolExecutor(2) as pool:
            second = self.scenario()
            second["traits"]["foo"] = "miss"
            second["identity"] = "different-campaign"
            reports = list(pool.map(evaluate, [self.scenario(), second]))
        self.assertEqual([r["verdict"] for r in reports], ["PASS", "PASS"])
        self.assertEqual([r["observation"]["python"]["value"] for r in reports],
                         ["segment-value", "some-value"])

    def test_comparability_controls(self):
        result = evaluate(self.scenario())
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual({k: v["verdict"] for k, v in result["relations"].items()},
                         {"irrelevant-trait": "PASS", "unrelated-flag": "PASS"})
        obs = result["observation"]
        self.assertEqual(classify({**obs, "node_snapshot": "different"}), "INCOMPARABLE")
        self.assertEqual(classify({**obs, "mode": "online-unverified"}), "INCOMPARABLE")
        self.assertEqual(classify({**obs, "node": {**obs["node"], "enabled": "true"}}), "DIFFERENT")
        self.assertEqual(classify({**obs, "node": {"found": False}}), "INCOMPARABLE")
        null = {**obs["python"], "value": None}
        absent = {k: v for k, v in null.items() if k != "value"}
        absent["valuePresent"] = False
        self.assertEqual(classify({**obs, "python": null, "node": absent}), "DIFFERENT")

    def test_invalid_and_incomplete(self):
        invalid = self.scenario()
        invalid["feature"] = "absent"
        self.assertEqual(evaluate(invalid)["verdict"], "INVALID_SCENARIO")
        invalid["feature"] = "checkout"
        invalid["document"]["next"] = "page-two"
        self.assertEqual(evaluate(invalid)["verdict"], "INVALID_SCENARIO")

    def test_unstable_repeats_are_inconclusive(self):
        def observed(signature):
            return {"verdict": "DIFFERENT", "signature": signature}
        with patch("hydra.observe", side_effect=[observed("A"), observed("B"), observed("A")]):
            verdict = evaluate(self.scenario())["verdict"]
        self.assertEqual(verdict, "UNSTABLE")

    def test_process_failure_and_timeout(self):
        with patch("hydra.subprocess.run", side_effect=subprocess.CalledProcessError(1, ["node"])):
            self.assertEqual(evaluate(self.scenario())["verdict"], "INFRA_ERROR")
        with patch("hydra.subprocess.run", side_effect=subprocess.TimeoutExpired(["node"], 8)):
            self.assertEqual(evaluate(self.scenario())["verdict"], "TIMEOUT")

    def test_real_pipeline_and_ci_codes(self):
        scenario = self.scenario(True)
        observed = evaluate(scenario)
        self.assertEqual(observed["verdict"], "INJECTED_FAULT")
        self.assertEqual(observed["underlying"], "PASS")
        self.assertEqual(len(set(observed["repeats"])), 1)
        reduced = minimize(scenario, observed)
        self.assertEqual(reduced["status"], "VERIFIED")
        self.assertTrue(any(step["accepted"] for step in reduced["history"]))
        self.assertTrue(any(not step["accepted"] for step in reduced["history"]))
        self.assertEqual(reduced["result"]["signature"], observed["signature"])
        self.assertEqual(minimize(scenario, observed, lambda: True)["status"], "CANCELLED")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "regression.json"
            path.write_text(json.dumps(bundle(reduced["scenario"], reduced["result"])))
            self.assertEqual(self.replay(path).returncode, 0)
            self.assertEqual(self.replay(path, "--ci").returncode, 2)
            fixture = json.loads((ROOT / "fixtures" / "segment-match.json").read_text())
            path.write_text(json.dumps(fixture))
            self.assertEqual(self.replay(path, "--ci").returncode, 0)
            wrong = copy.deepcopy(fixture)
            wrong["expected_result"]["enabled"] = False
            path.write_text(json.dumps(wrong))
            self.assertEqual(self.replay(path, "--ci").returncode, 1)
            path.write_text("{}")
            self.assertEqual(self.replay(path, "--ci").returncode, 2)

    def test_failed_report_cannot_pass_unasserted_ci_replay(self):
        from hydra import replay
        fixture = json.loads((ROOT / "fixtures/segment-match.json").read_text())
        fixture.pop("expected_result")
        fixture["report"]["verdict"] = "CONFIRMED_MISMATCH"
        report, code = replay(fixture, ci=True)
        self.assertEqual(code, 2)
        self.assertEqual(report["replay"], "FIXTURE_INTEGRITY_FAILURE")

    def test_modified_recorded_outputs_cannot_reproduce(self):
        from hydra import replay
        for name in ("segment-match.json", "controls/reduced-segment.json"):
            fixture = json.loads((ROOT / "fixtures" / name).read_bytes())
            fixture["report"]["observation"]["node"]["value"] = "incorrect recorded value"
            report, code = replay(fixture)
            self.assertEqual((report["replay"], code), ("FIXTURE_INTEGRITY_FAILURE", 2))

    def test_real_different_snapshots_withhold_attribution(self):
        first = self.scenario()
        second = copy.deepcopy(first)
        second["document"]["project"]["segments"] = []
        left = evaluate(first, metamorphic=False)["observation"]
        right = evaluate(second, metamorphic=False)["observation"]
        self.assertNotEqual(left["python"]["value"], right["node"]["value"])
        mixed = {**left, "node": right["node"], "node_snapshot": right["node_snapshot"]}
        self.assertEqual(classify(mixed), "INCOMPARABLE")

    def test_node_sdk_failure_differs_from_worker_crash(self):
        case = self.scenario()
        failure = subprocess.CompletedProcess(["node"], 2, b'{"error":"TypeError"}', b"")
        with patch("hydra.subprocess.run", return_value=failure):
            self.assertEqual(evaluate(case), {
                "verdict": "SDK_ERROR", "evaluator": "node", "exception": "TypeError",
            })
        crash = subprocess.CompletedProcess(["node"], 1, b"", b"")
        with patch("hydra.subprocess.run", return_value=crash):
            self.assertEqual(evaluate(case)["verdict"], "INFRA_ERROR")

    def test_distinct_segment_priority_is_independent_of_document_order(self):
        for case in generate(2718, 2, families=("segment-precedence",)):
            result = evaluate(case)
            self.assertEqual(result["verdict"], "PASS")
            self.assertEqual(result["observation"]["python"]["value"], "segment-value")
            self.assertEqual(result["relations"]["segment-order-with-unique-priorities"]["verdict"], "PASS")

    def test_interrupted_reducer_retains_only_completed_steps(self):
        fixture = json.loads((ROOT / "fixtures/controls/reduced-segment.json").read_text())
        observation = fixture["report"]
        with patch("hydra.evaluate", return_value=observation) as evaluator:
            reduced = minimize(fixture["scenario"], observation, lambda: evaluator.call_count > 0)
        self.assertEqual(reduced["status"], "CANCELLED")
        self.assertEqual((evaluator.call_count, len(reduced["history"])), (1, 1))
        self.assertNotIn("scenario", reduced)

    def test_generated_diagnostic_yields_independent_regression(self):
        fixture = json.loads((ROOT / "fixtures/controls/reduced-segment.json").read_text())
        proposal = spec_proposal(fixture)
        self.assertEqual(proposal["status"], "GENERATED_UNVERIFIED")
        self.assertIn('| checkout | false | "false" |', proposal["gherkin"])
        self.assertEqual(proposal["expected_result"]["value"], "segment-value")
        candidate = contract_candidate(fixture, proposal)
        self.assertTrue(candidate["source"]["injected"])
        self.assertFalse(candidate["scenario"]["injected"])
        self.assertEqual(candidate["report"]["verdict"], "PASS")
        self.assertEqual(replay(candidate, ci=True)[0]["replay"], "HUMAN_REVIEW_REQUIRED")
        updated = copy.deepcopy(candidate)
        updated["expected_result"]["enabled"] = False
        self.assertEqual(replay(updated, ci=True, check_proposal=True)[1], 1)
        updated["expected_result"] = copy.deepcopy(proposal["expected_result"])
        self.assertEqual(replay(updated, ci=True, check_proposal=True)[1], 0)

    def test_recorded_snapshot_and_missing_worker_cannot_pass_ci(self):
        fixture = json.loads((ROOT / "fixtures/segment-match.json").read_text())
        with patch("hydra.subprocess.run", side_effect=FileNotFoundError("node")):
            result, code = replay(fixture, ci=True)
        self.assertEqual((result["verdict"], code), ("INFRA_ERROR", 2))
        fixture["manifest"] = {"snapshot": "incorrect"}
        result, code = replay(fixture, ci=True)
        self.assertEqual((result["replay"], code), ("FIXTURE_INTEGRITY_FAILURE", 2))
        for invalid in (None, [], {**fixture, "report": []}, {**fixture, "manifest": 1}):
            self.assertEqual(replay(invalid, ci=True)[1], 2)

    def test_unsupported_proposal_and_exported_secret_marker(self):
        fixture = json.loads((ROOT / "fixtures/controls/reduced-segment.json").read_text())
        scenario = fixture["scenario"]
        scenario["traits"]["unmapped"] = True
        self.assertEqual(spec_proposal(bundle(scenario, {}))["status"], "REVIEW_REQUIRED")
        scenario["document"]["api_key"] = "private-test-placeholder"
        with self.assertRaises(ValueError):
            bundle(scenario, {})

    def replay(self, path, *args):
        return subprocess.run([sys.executable, str(ROOT / "hydra.py"), "replay", str(path), *args],
                              capture_output=True, timeout=45)


if __name__ == "__main__":
    unittest.main()
