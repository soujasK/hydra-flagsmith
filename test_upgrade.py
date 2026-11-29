import copy
import json
import unittest
from unittest.mock import patch

from hydra import bundle, checkout_expectation, digest, evaluate, generate, portable_checkout_document, reduction_edits
from semantic import summarize
from upgrade import EXAMPLE, compare


class UpgradeEvidence(unittest.TestCase):
    def checkout_fixture(self, traits):
        scenario = {**next(generate(7, 1)), "family": "sandbox-regression", "identity": "synthetic-reviewer",
                    "feature": "checkout", "document": portable_checkout_document(), "traits": traits,
                    "live_snapshot": "1" * 64}
        return {**bundle(scenario, evaluate(scenario)), "contract": "PROVISIONED_SANDBOX",
                "expected_result": checkout_expectation(traits)}

    def test_checkout_release_gate_checks_independent_expectation(self):
        for traits, value in (({}, "standard"), ({"plan": "reviewer"}, "review")):
            fixture = self.checkout_fixture(traits)
            report, code = compare(fixture, "8.1.1", "current")
            self.assertEqual((report["classification"], code), ("UNCHANGED", 0))
            self.assertEqual(report["baseline_contract"], report["candidate_contract"])
            self.assertEqual(report["candidate_contract"], "PASS")
            self.assertEqual(report["candidate"]["output"]["value"], value)
            self.assertEqual(report["snapshot"], fixture["manifest"]["snapshot"])
            self.assertEqual(report["checkout"]["capture_snapshot"], fixture["scenario"]["live_snapshot"])

        before = report["baseline"]
        after = report["candidate"]
        wrong = {**after, "output": {**after["output"], "valuePresent": False}}
        failed = {"status": "EXECUTION_FAILURE", "reason": "TimeoutExpired"}
        for samples, expected in (([before, before, wrong, wrong], ("VERIFIED_CONTRACT_VIOLATION", 1)),
                                  ([before, before, wrong, after], ("UNSUPPORTED_COMPARISON", 2)),
                                  ([failed, failed, after, after], ("EXECUTION_FAILURE", 2)),
                                  ([failed, failed, wrong, wrong], ("EXECUTION_FAILURE", 2))):
            with self.subTest(expected=expected), patch("upgrade.observe", side_effect=samples):
                result, code = compare(fixture, "8.1.1", "current")
                self.assertEqual((result["classification"], code), expected)

    def test_checkout_export_refuses_edited_contract_or_document(self):
        fixture = self.checkout_fixture({"plan": "reviewer"})
        for key, value in (("expected_result", checkout_expectation({})), ("contract", "REVIEW_REQUIRED")):
            self.assertEqual(compare({**fixture, key: value})[1], 2)
        scenario = fixture["scenario"]
        scenario["document"]["feature_states"][0]["feature_state_value"] = "edited"
        forged = {**bundle(scenario, evaluate(scenario)), "contract": "PROVISIONED_SANDBOX",
                  "expected_result": checkout_expectation(scenario["traits"])}
        self.assertEqual(compare(forged)[1], 2)

    def fixture(self):
        return json.loads(EXAMPLE.read_bytes())

    def test_real_affected_and_corrected_sdk(self):
        report, code = compare(self.fixture())
        self.assertEqual((report["classification"], code), ("DOCUMENTED_FIX", 0))
        self.assertEqual(report["baseline"]["reason"], "BIGINT_SERIALIZATION")
        self.assertEqual(report["candidate_contract"], "PASS")
        self.assertEqual(report["snapshot"], report["baseline"]["snapshot"])
        self.assertEqual(report["snapshot"], report["candidate"]["snapshot"])
        for samples in report["attempts"].values():
            self.assertEqual(samples[0], samples[1])

    def test_negative_contract_and_missing_worker(self):
        wrong = self.fixture()
        wrong["reviewed"]["allowed_values"] = ["impossible"]
        report, code = compare(wrong, "8.1.1", "current")
        self.assertEqual((report["classification"], code), ("VERIFIED_CONTRACT_VIOLATION", 1))
        with patch("upgrade.subprocess.run", side_effect=FileNotFoundError("node")):
            report, code = compare(self.fixture())
        self.assertEqual((report["classification"], code), ("EXECUTION_FAILURE", 2))

    def test_rejects_tampering_and_injection(self):
        fixture = self.fixture()
        fixture["scenario"]["traits"]["different"] = True
        self.assertEqual(compare(fixture)[1], 2)
        fixture["scenario"]["injected"] = True
        fixture["scenario_hash"] = digest(fixture["scenario"])
        self.assertEqual(compare(fixture)[1], 2)

    def test_observed_unreviewed_change_is_inconclusive(self):
        fixture = self.fixture()
        fixture.pop("reviewed")
        def observed(slot, *_):
            return {"status": "EVALUATED", "output": {"enabled": True, "value": slot}}
        with patch("upgrade.observe", side_effect=observed):
            report, code = compare(fixture)
        self.assertEqual((report["classification"], code), ("OBSERVED_CHANGE", 2))

    def test_only_real_evaluated_rows_count_toward_catalog(self):
        records = [dict(scenario=scenario, report={"verdict": verdict})
                   for scenario, verdict in zip(generate(7, 2, families=("segment-precedence",)),
                                                ("PASS", "INFRA_ERROR"))]
        coverage = summarize(records)
        self.assertEqual(sum(c["evaluations"] for c in coverage["combinations"]), 1)
        combination = coverage["combinations"][0]
        self.assertEqual(combination["matching_segments_inferred"], 2)
        self.assertEqual(combination["conditions"], 2)
        self.assertEqual(combination["override_type"], "segment")
        self.assertIn("identity_override_generation", coverage["unsupported"])

    def test_hierarchical_edits_keep_target_and_references(self):
        scenario = next(generate(7, 1, families=("segment-precedence",)))
        extra = copy.deepcopy(scenario["document"]["feature_states"][0])
        extra["feature"] = {"id": 20, "name": "unrelated", "type": "STANDARD"}
        scenario["document"]["feature_states"].append(extra)
        edits = [name for name, *_ in reduction_edits(scenario)]
        self.assertIn("remove unrelated flag unrelated", edits)
        self.assertNotIn("remove unrelated flag checkout", edits)
        self.assertIn("remove segment Competing segment", edits)
