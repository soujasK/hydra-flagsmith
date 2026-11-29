import copy
import json
import unittest
from unittest.mock import patch

from hydra import ROOT, baseline, digest, generate
import cohort
from cohort import cohort_identities, experiment_rollouts, fixture_from_document, gate, split_health
from controlplane import branch_outcome, decide

FIXTURE = ROOT / "fixtures/experiment-cohort.json"


def load():
    return json.loads(FIXTURE.read_bytes())


class GeneratorStrategy(unittest.TestCase):
    def test_uniform_stream_is_unchanged_and_bias_is_reproducible(self):
        self.assertEqual(list(generate(2718, 6)), list(generate(2718, 6, strategy="uniform")))
        biased = list(generate(2718, 6, strategy="boundary-biased"))
        self.assertEqual(biased, list(generate(2718, 6, strategy="boundary-biased")))
        self.assertTrue(all(case["strategy"] == "boundary-biased" for case in biased))
        self.assertNotIn("strategy", next(generate(2718, 1)))

    def test_bias_reaches_more_segment_overrides(self):
        def matches(case):
            rule = case["document"]["project"]["segments"][0]["rules"][0]["rules"][0]
            return all(case["traits"].get(c["property_"]) == c["value"] for c in rule["conditions"])
        uniform = sum(matches(case) for case in generate(91, 30))
        biased = sum(matches(case) for case in generate(91, 30, strategy="boundary-biased"))
        self.assertGreater(biased, uniform)

    def test_branch_outcome_uses_both_sdk_agreement(self):
        case = next(generate(3, 1))
        override = case["document"]["project"]["segments"][0]["feature_states"][0]
        hit = {"verdict": "PASS", "observation": {"python": {"enabled": True, "value": override["feature_state_value"]}}}
        miss = {"verdict": "PASS", "observation": {"python": {"enabled": True, "value": "some-value"}}}
        self.assertEqual(branch_outcome(case, hit), "override")
        self.assertEqual(branch_outcome(case, miss), "default")
        self.assertIsNone(branch_outcome(case, {"verdict": "CONFIRMED_MISMATCH"}))


class CohortGate(unittest.TestCase):
    def test_captured_experiment_rollout_is_recognised(self):
        rollout, = experiment_rollouts(load()["scenario"]["document"], "hydra_generator_strategy")
        self.assertEqual(rollout["rollout_percentage"], 100.0)
        self.assertEqual([v["key"] for v in rollout["variants"]], ["boundary_biased"])
        self.assertEqual(rollout["control_weight"], 50.0)

    def test_upgrade_keeps_cohort_and_gains_attribution(self):
        report, code = gate(load(), "8.1.1", "current", include_what_if=False)
        self.assertEqual((report["classification"], code), ("COHORT_STABLE_ATTRIBUTION_GAINED", 0))
        self.assertEqual(report["moved_identities"], 0)
        self.assertEqual(report["attribution_gained"], report["cohort_size"])
        self.assertTrue(report["candidate_matches_reference"])
        self.assertFalse(report["split_health"]["sample_ratio_mismatch"])

    def test_downgrade_loses_exposure_attribution(self):
        report, code = gate(load(), "current", "8.1.1", include_what_if=False)
        self.assertEqual((report["classification"], code), ("ATTRIBUTION_LOST", 1))

    def test_reshuffled_cohort_fails_the_gate(self):
        real = cohort.observe_slot

        def shuffled(slot, *args):
            row = real(slot, *args)
            if slot == "current" and row.get("results"):
                row["results"] = row["results"][1:] + row["results"][:1]
            return row
        with patch("cohort.observe_slot", side_effect=shuffled):
            report, code = gate(load(), "8.1.1", "current", include_what_if=False)
        self.assertEqual((report["classification"], code), ("COHORT_MOVED", 1))
        self.assertGreater(report["moved_identities"], 0)

    def test_integrity_and_unsupported_inputs(self):
        tampered = load()
        tampered["scenario"]["feature"] = "other"
        self.assertEqual(gate(tampered)[1], 2)
        plain = fixture_from_document(baseline(), "checkout", "synthetic")
        report, code = gate(plain, include_what_if=False)
        self.assertEqual((report["classification"], code), ("UNSUPPORTED_COMPARISON", 2))
        self.assertEqual(gate(load(), "current", "current")[1], 2)

    def test_what_if_quantifies_edits(self):
        fixture = load()
        rollout, = experiment_rollouts(fixture["scenario"]["document"], "hydra_generator_strategy")
        rows = cohort.what_if(fixture["scenario"]["document"], "hydra_generator_strategy", cohort_identities(200), rollout)
        moved = {row["edit"].split(" ")[0]: row["moved_variant"] for row in rows}
        self.assertGreater(moved["Recreate"], moved["Move"])
        self.assertTrue(all(0 < row["moved_variant"] < 200 for row in rows))

    def test_sample_ratio_mismatch_is_detected(self):
        rollout = {"rollout_percentage": 100.0, "control_weight": 50.0,
                   "variants": [{"key": "b", "weight": 50.0}]}
        skewed = [{"found": True, "variant": "control"}] * 300 + [{"found": True, "variant": "b"}] * 100
        balanced = [{"found": True, "variant": "control"}] * 205 + [{"found": True, "variant": "b"}] * 195
        self.assertTrue(split_health(skewed, rollout)["sample_ratio_mismatch"])
        self.assertFalse(split_health(balanced, rollout)["sample_ratio_mismatch"])


class ReusableGate(unittest.TestCase):
    def run_cli(self, *args, env=None):
        import os
        import subprocess
        import sys
        return subprocess.run([sys.executable, str(ROOT / "hydra.py"), *args], capture_output=True, text=True,
                              env={**os.environ, **(env or {})})

    def test_markdown_report_states_the_verdict(self):
        report, code = gate(load(), "current", "8.1.1", include_what_if=False)
        markdown = cohort.gate_markdown(report, code)
        self.assertIn("would stop exposure attribution", markdown)
        self.assertIn("cohort-matrix", markdown)
        self.assertIn("**ATTRIBUTION_LOST**", markdown)
        self.assertIn("| Candidate | node 8.1.1 |", markdown)
        failed, code = gate({}, "8.1.1", "current")
        self.assertIn("could not run", cohort.gate_markdown(failed, code))

    def test_cli_policy_overrides_report_and_markdown(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            report, markdown = Path(folder, "r.json"), Path(folder, "summary.md")
            result = self.run_cli("cohort-gate", str(FIXTURE), "--cohort-identities", "50",
                                  "--report", str(report), "--markdown", str(markdown))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(report.read_text())["cohort_size"], 50)
            self.assertIn("Safe to upgrade", markdown.read_text(encoding="utf-8"))
            self.assertEqual(self.run_cli("cohort-gate", str(Path(folder, "missing.json"))).returncode, 2)

    def test_manifest_detection(self):
        detect = cohort.release_from_manifest
        self.assertEqual(detect('{"dependencies": {"flagsmith-nodejs": "^8.1.1"}}', "package.json"), "node@8.1.1")
        self.assertEqual(detect('{"dependencies": {"@flagsmith/nodejs": "9.5.0"}}', "package.json"), "node@9.5.0")
        self.assertEqual(detect("requests==2.0\nflagsmith==5.5.0\n", "requirements.txt"), "python@5.5.0")
        self.assertEqual(detect("flagsmith~=6.7.0", "requirements.txt"), "python@6.7.0")
        self.assertIsNone(detect('{"dependencies": {}}', "package.json"))
        self.assertIsNone(detect("flagsmith>=5", "requirements.txt"))

    def test_any_release_slots_map_onto_installed_sdks(self):
        self.assertEqual(cohort.normalize_slot("node@8.1.1"), "8.1.1")
        self.assertEqual(cohort.normalize_slot("python@6.7.0"), "python")
        self.assertEqual(cohort.normalize_slot("node@9.4.0"), "node@9.4.0")
        for bad in ("node@latest", "ruby@1.0.0", "node@9.5.0; rm -rf /", "../8.1.1"):
            with self.assertRaises(ValueError):
                cohort.normalize_slot(bad)
        report, code = gate(load(), "node@9.5.0", "current")
        self.assertEqual((report["classification"], code), ("UNSUPPORTED_COMPARISON", 2))

    def test_capture_keeps_the_bucketing_key_and_never_a_server_key(self):
        document = load()["scenario"]["document"]
        document = {**document, "api_key": "AbCdEfClientSideKey"}
        fixture = fixture_from_document(document, "hydra_generator_strategy", "test")
        self.assertEqual(fixture["scenario"]["document"]["api_key"], "AbCdEfClientSideKey")
        with self.assertRaises(ValueError):
            fixture_from_document({**document, "api_key": "ser.secret"}, "hydra_generator_strategy", "test")
        with self.assertRaises(ValueError):
            fixture_from_document({**document, "note": "ser.leaked"}, "hydra_generator_strategy", "test")

    def test_real_identities_with_traits_and_served_variants(self):
        rows = [{"identifier": f"user-{i}", "traits": {"plan": "pro"}, "variant": None} for i in range(20)]
        report, code = gate(load(), "8.1.1", "current", include_what_if=False, identities=rows)
        self.assertEqual((report["identity_source"], report["cohort_size"], code), ("real identities", 20, 0))
        bad, code = gate(load(), "8.1.1", "current", identities=[{"traits": {}}] * 20)
        self.assertEqual(code, 2)

    def test_advisor_names_the_nearest_safe_release(self):
        fixture = load()
        suggestion = cohort.nearest_safe_release(fixture, "current", "8.1.1", cohort=50)
        self.assertEqual(suggestion["release"], "node@9.3.0")
        self.assertTrue(all(row["exit_code"] != 0 for row in suggestion["tried"][:-1]))
        report, code = gate(fixture, "current", "8.1.1", include_what_if=False)
        report["suggestion"] = suggestion
        self.assertIn("Nearest safe release: `node@9.3.0`", cohort.gate_markdown(report, code))

    def test_candidate_crash_blocks_the_upgrade(self):
        crashed = {"slot": "8.1.0", "sdk": "node", "version": "8.1.0", "status": "EXECUTION_FAILURE",
                   "reason": "BIGINT_SERIALIZATION"}
        real = cohort.observe_slot

        def observe(slot, *args):
            return crashed if slot == "8.1.0" else real(slot, *args)
        with patch.object(cohort, "observe_slot", observe):
            report, code = gate(load(), "8.1.1", "8.1.0", include_what_if=False)
        self.assertEqual((report["classification"], code), ("CANDIDATE_CRASHES", 1))

    def test_zero_config_driver_detects_manifests_and_explicit_mode(self):
        import os
        import action_gate
        self.assertTrue(action_gate.MANIFEST.search("services/api/package.json"))
        self.assertTrue(action_gate.MANIFEST.search("requirements-prod.txt"))
        self.assertFalse(action_gate.MANIFEST.search("package.json.bak"))
        with patch.dict(os.environ, {"INPUT_BASELINE": "node@8.1.1", "INPUT_CANDIDATE": "node@9.5.0"}):
            self.assertEqual(action_gate.pairs({}), [{"manifest": None, "baseline": "node@8.1.1", "candidate": "node@9.5.0"}])
        with patch.dict(os.environ, {"INPUT_BASELINE": "", "INPUT_CANDIDATE": ""}):
            self.assertEqual(action_gate.pairs({}), [])

    def test_live_capture_requires_a_server_side_key(self):
        result = self.run_cli("cohort-capture", "unused.json", "--api-url", "http://127.0.0.1:9/api/v1/",
                              "--feature", "f", env={"FLAGSMITH_SERVER_KEY": "client-side-key"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("server-side key", result.stderr)


class Decision(unittest.TestCase):
    def experiment(self, primary, guard, n=120):
        def metric(metric_id, lift, low, high, chance):
            return {"metric_id": metric_id, "variants": {"control": {"n": n, "sum": n / 2}, "b": {"n": n, "sum": n / 2}},
                    "inference": {"b": {"lift": lift, "ci_low": low, "ci_high": high, "chance_to_win": chance}}}
        return {"experiment": {"metrics": [{"metric": 1, "metric_name": "Primary", "expected_direction": "increase"},
                                           {"metric": 2, "metric_name": "Guard", "expected_direction": "not_decrease"}]},
                "results": {"as_of": "now", "payload": {"metrics": [metric(1, *primary), metric(2, *guard)]}}}

    def test_recommendations(self):
        win, flat, drop = (0.4, 0.2, 0.6, 0.999), (0.0, -0.1, 0.1, 0.5), (-0.2, -0.3, -0.1, 0.001)
        self.assertEqual(decide(self.experiment(win, flat))["recommendation"], "SHIP_VARIATION")
        self.assertEqual(decide(self.experiment(win, drop))["recommendation"], "HOLD_GUARDRAIL_BREACHED")
        self.assertEqual(decide(self.experiment(drop, flat))["recommendation"], "KEEP_CONTROL")
        self.assertEqual(decide(self.experiment(flat, flat))["recommendation"], "INCONCLUSIVE")
        self.assertEqual(decide(self.experiment(win, flat, n=20))["recommendation"], "COLLECTING_DATA")
        self.assertEqual(decide({"experiment": {}, "results": None})["recommendation"], "NO_RESULTS")


if __name__ == "__main__":
    unittest.main()
