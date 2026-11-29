import copy
import json
import unittest

from discovery import STRATEGY, check, compare_export, historical_cases, historical_signature
from hydra import ROOT, canonical, digest
from upgrade import EXAMPLE


class HistoricalDiscovery(unittest.TestCase):
    def test_seed_enumerates_distinct_shapes_without_using_curated_fixture(self):
        cases = list(historical_cases(7))
        self.assertEqual(canonical(cases), canonical(list(historical_cases(7))))
        self.assertNotEqual(canonical(cases), canonical(list(historical_cases(11))))
        self.assertEqual(len({row["scenario_hash"] for row in cases}), 8)
        self.assertEqual(len({(row["provenance"]["priority"], row["provenance"]["identity_matches"],
                               tuple(row["provenance"]["weights"])) for row in cases}), 8)
        curated = json.loads(EXAMPLE.read_bytes())
        for row in cases:
            self.assertEqual(row["scenario_hash"], digest(row["scenario"]))
            self.assertNotEqual(row["scenario_hash"], curated["scenario_hash"])
            self.assertEqual(row["provenance"]["strategy"], STRATEGY)

    def test_generated_witness_replays_and_rejects_unsound_evidence(self):
        specimen = json.loads((ROOT / "fixtures/node-generated-273.json").read_bytes())
        result, code = check(specimen, "8.1.0")
        self.assertEqual((result["verdict"], code), ("HISTORICAL_CONTRACT_FAILURE", 1))
        report = result["report"]
        self.assertEqual(result["signature"], historical_signature(specimen, report))
        comparison, comparison_code = compare_export(specimen, "8.1.0", "8.1.1")
        self.assertEqual((comparison["classification"], comparison_code), ("DOCUMENTED_FIX", 0))
        tampered = {**specimen, "historical_predicate": {"issue": "unknown", "signature": result["signature"]}}
        comparison, comparison_code = compare_export(tampered, "8.1.0", "8.1.1")
        self.assertEqual((comparison["classification"], comparison_code), ("EXECUTION_FAILURE", 2))
        output = report["candidate"]["output"]
        self.assertTrue(output["enabled"])
        self.assertTrue(output["valuePresent"])
        self.assertEqual(output["value"], "cohort-1")

        for update in (
            {"baseline": {**report["baseline"], "reason": "WORKER_TIMEOUT"}},
            {"candidate": {**report["candidate"], "snapshot": "wrong"}},
            {"attempts": {**report["attempts"], "baseline": [report["baseline"]]}},
            {"candidate_contract": "FAIL"},
        ):
            with self.subTest(update=update):
                self.assertIsNone(historical_signature(specimen, {**report, **update}))
        no_contract = {**specimen, "reviewed": None}
        self.assertIsNone(historical_signature(no_contract, report))
        changed_input = copy.deepcopy(specimen)
        changed_input["scenario"]["identity"] = "unmatched"
        self.assertIsNone(historical_signature(changed_input, report))
