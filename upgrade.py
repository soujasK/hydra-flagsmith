"""Bounded Node SDK upgrade checks for frozen, uninjected fixtures."""
import json
from pathlib import Path
import re
import subprocess
import tempfile

from hydra import ROOT, canonical, checkout_expectation, digest, fixture_integrity, portable_checkout_document

PACKAGES = {"8.1.0": "flagsmith-before", "8.1.1": "flagsmith-after", "current": "@flagsmith/nodejs"}
EXAMPLE = ROOT / "fixtures/node-upgrade-273.json"


def observe(slot, request, expected_hash):
    package = PACKAGES[slot]
    try:
        metadata = json.loads((ROOT / "node_modules" / package / "package.json").read_text())
        sdk_version = metadata["version"]
        if slot != "current" and (sdk_version != slot or metadata["name"] != "flagsmith-nodejs"):
            raise ValueError("Pinned release mismatched")
        child = subprocess.run(["node", str(ROOT / "worker.mjs"), slot],
                               input=canonical(request), capture_output=True, timeout=8)
        raw = json.loads(child.stdout)
        if not isinstance(raw, dict):
            raise ValueError("Invalid worker report")
    except (KeyError, TypeError, OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {"status": "EXECUTION_FAILURE", "reason": type(error).__name__}
    result = {"version": sdk_version, "snapshot": raw.get("snapshot"), "mode": "offline"}
    if child.returncode and result["snapshot"] is None:
        return {**result, "status": "EXECUTION_FAILURE", "reason": raw.get("error", "worker_exit")}
    if result["snapshot"] != expected_hash:
        return {**result, "status": "UNSUPPORTED_COMPARISON", "reason": "snapshot_mismatch"}
    if child.returncode != 0:
        return {**result, "status": "EXECUTION_FAILURE", "reason": raw.get("kind", raw.get("error", "worker_exit"))}
    flag = raw.get("result", {})
    if not isinstance(flag, dict) or flag.get("found") is not True or type(flag.get("enabled")) is not bool:
        return {**result, "status": "UNSUPPORTED_COMPARISON", "reason": "missing_or_unsupported_flag"}
    return {**result, "status": "EVALUATED", "output": flag}


def captured_checkout_expectation(fixture):
    scenario = fixture["scenario"]
    if (not fixture_integrity(fixture) or fixture.get("contract") != "PROVISIONED_SANDBOX"
            or scenario.get("family") != "sandbox-regression" or scenario.get("origin") != "generated-synthetic"
            or scenario.get("feature") != "checkout" or scenario.get("identity") != "synthetic-reviewer"
            or not re.fullmatch(r"[a-f0-9]{64}", scenario.get("live_snapshot", ""))
            or canonical(scenario["document"]) != canonical(portable_checkout_document())
            or scenario["traits"] not in ({}, {"plan": "reviewer"}, {"plan": ""}, {"plan": "review"})):
        raise ValueError("Unsupported checkout export")
    expected = checkout_expectation(scenario["traits"])
    if canonical(fixture.get("expected_result")) != canonical(expected):
        raise ValueError("Checkout expectation differs from the provisioned contract")
    return expected


def compare(fixture, baseline="8.1.0", candidate="8.1.1"):
    if baseline not in PACKAGES or candidate not in PACKAGES:
        return {"classification": "UNSUPPORTED_COMPARISON", "reason": "unknown_slot"}, 2
    try:
        scenario = fixture["scenario"]
        document = scenario["document"]
        scenario_hash = digest(scenario)
        captured = "fixture_schema" in fixture
        checkout = captured_checkout_expectation(fixture) if captured else None
        if ((not captured and fixture["schema"] != 1) or fixture["scenario_hash"] != scenario_hash
                or scenario.get("injected") or not isinstance(scenario["traits"], dict)
                or not isinstance(scenario["feature"], str) or not isinstance(scenario["identity"], str)
                or document.get("api_key") != "hydra_fixture" or document.get("next")
                or document.get("results") or document.get("pagination") or len(canonical(document)) > 512_000):
            raise ValueError("Unsupported input")
        expected = fixture.get("reviewed") if not captured else None
        if expected is not None and (type(expected["enabled"]) is not bool
                or not isinstance(expected["allowed_values"], list) or not expected["allowed_values"]
                or not isinstance(expected["basis"], str) or not expected["basis"].startswith("https://")):
            raise ValueError("Unsupported assertion")
    except (AttributeError, TypeError, KeyError, ValueError, RecursionError):
        return {"classification": "UNSUPPORTED_COMPARISON", "reason": "invalid_or_unsupported_fixture"}, 2

    snapshot = digest(document)
    with tempfile.TemporaryDirectory(prefix="hydra-upgrade-") as folder:
        path = Path(folder) / "environment.json"
        path.write_bytes(canonical(document))
        request = {"path": str(path), "feature": scenario["feature"],
                   "identity": scenario["identity"], "traits": scenario["traits"]}
        a, b = ([observe(slot, request, snapshot) for _ in range(2)] for slot in (baseline, candidate))

    report = {"scenario_hash": scenario_hash, "snapshot": snapshot, "mode": "offline",
              "request": {"feature": request["feature"], "identity": request["identity"], "traits": request["traits"]},
              "reviewed": expected, "baseline_slot": baseline, "candidate_slot": candidate,
              "baseline": a[0], "candidate": b[0], "attempts": {"baseline": a, "candidate": b}}
    if captured:
        report["checkout"] = {"capture_snapshot": scenario["live_snapshot"], "expected": checkout,
                              "basis": "Provisioned checkout flag and reviewer segment"}
    def finish(classification, reason, code):
        return {**report, "classification": classification, "reason": reason, "exit_code": code}, code

    if a[0] != a[1] or b[0] != b[1]:
        return finish("UNSUPPORTED_COMPARISON", "unstable_repeats", 2)
    if "UNSUPPORTED_COMPARISON" in {a[0]["status"], b[0]["status"]}:
        return finish("UNSUPPORTED_COMPARISON", "a_runtime_could_not_supply_comparable_evidence", 2)
    if b[0]["status"] != "EVALUATED":
        return finish("EXECUTION_FAILURE", "candidate_failed_to_evaluate", 2)

    if captured:
        for name, row in (("baseline", a[0]), ("candidate", b[0])):
            if row["status"] == "EVALUATED":
                report[name + "_contract"] = "PASS" if canonical(row["output"]) == canonical(checkout) else "VIOLATION"
        if a[0]["status"] != "EVALUATED":
            return finish("EXECUTION_FAILURE", "baseline_failed_to_evaluate", 2)
        if report["candidate_contract"] == "VIOLATION":
            return finish("VERIFIED_CONTRACT_VIOLATION", "candidate_violates_provisioned_checkout_contract", 1)
        if report["baseline_contract"] == "VIOLATION":
            return finish("CHECKOUT_CONTRACT_RESTORED", "only_candidate_satisfies_provisioned_checkout_contract", 0)
        return finish("UNCHANGED", "both_releases_satisfy_provisioned_checkout_contract", 0)

    def satisfies(row):
        output = row.get("output", {})
        return (output.get("enabled") is expected["enabled"] and output.get("valuePresent") is True
                and any(canonical(output.get("value")) == canonical(value) for value in expected["allowed_values"]))
    if expected is not None:
        report["candidate_contract"] = "PASS" if satisfies(b[0]) else "VIOLATION"
        if not satisfies(b[0]):
            return finish("VERIFIED_CONTRACT_VIOLATION", "repeatable_candidate_output_violates_reviewed_expectation", 1)

    known = json.loads(EXAMPLE.read_bytes())
    if (expected == known["reviewed"] and scenario_hash == known["scenario_hash"] and baseline == "8.1.0"
            and a[0].get("reason") == "BIGINT_SERIALIZATION"
            and candidate in {"8.1.1", "current"}):
        report["historical_issue"] = known["history"]["issue"]
        return finish("DOCUMENTED_FIX", "repeatable_historical_error_and_passing_candidate_contract", 0)
    if a[0]["status"] != "EVALUATED":
        return finish("EXECUTION_FAILURE", "baseline_failed_to_evaluate", 2)
    if canonical(a[0]["output"]) == canonical(b[0]["output"]):
        return finish("UNCHANGED", "both_versions_produced_the_same_typed_output", 0 if expected else 2)
    return finish("OBSERVED_CHANGE", "typed_outputs_differ_without_an_applicable_release_rule", 2)


def comparison_summary(report, code):
    lines = [f'{report["classification"]} (exit {code})', report["reason"].replace("_", " ")]
    for name in ("baseline", "candidate"):
        row = report.get(name)
        if row:
            outcome = json.dumps(row["output"], sort_keys=True) if "output" in row else row.get("reason", row["status"])
            lines.append(f'{name.capitalize()} {row.get("version", "unavailable")}  {outcome}')
    if "snapshot" in report:
        lines.append("Evaluated document SHA-256  " + report["snapshot"])
    if "checkout" in report:
        lines.append("Original capture SHA-256    " + report["checkout"]["capture_snapshot"])
    return "\n".join(lines)
