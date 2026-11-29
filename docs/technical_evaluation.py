"""Run a bounded conformance sample and preserve the observed evidence."""
import copy
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

from hydra import (
    CampaignCoverage, bundle, classify, evaluate, generate, minimize, run_campaign,
    transformations, versions,
)
from semantic import summarize
from upgrade import EXAMPLE, compare


def main(destination):
    destination.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    cases = []
    coverage = run_campaign(7, 12, False, ("segment-precedence",), CampaignCoverage(12),
                            lambda scenario, report: cases.append({"scenario": scenario, "report": report})
                            if scenario else None)
    assert coverage["evaluated"] == 12
    assert all(case["report"]["verdict"] == "PASS" for case in cases)
    spec = summarize(cases)

    source = next(generate(7, 1, True, families=("segment-precedence",)))
    expanded = dict(transformations(source))["unrelated-flag"]
    original = evaluate(expanded)
    assert original["verdict"] == "INJECTED_FAULT"
    reduced = minimize(expanded, original)
    assert reduced["status"] == "VERIFIED"
    assert any(step["accepted"] and step["edit"].startswith("remove unrelated flag") for step in reduced["history"])
    assert any(step["accepted"] and step["edit"].startswith("remove segment ") for step in reduced["history"])
    fixture = bundle(reduced["scenario"], reduced["result"])
    fixture.update(reduction_history=reduced["history"], original_scenario=expanded, original_report=original)
    file = destination / "hierarchical-reduction.json"
    file.write_text(json.dumps(fixture, indent=2), encoding="utf-8")
    replay = subprocess.run([sys.executable, "hydra.py", "replay", str(file)], capture_output=True, check=True)
    reproduced = json.loads(replay.stdout)
    assert reproduced["reproduced"]

    observed = cases[0]["report"]["observation"]
    different = copy.deepcopy(cases[0]["scenario"])
    different["document"]["project"]["segments"] = []
    alternate = evaluate(different)["observation"]
    assert observed["python"]["value"] != alternate["node"]["value"]
    mixed = {**observed, "node": alternate["node"], "node_snapshot": alternate["node_snapshot"]}
    controls = [
        ("Matched output", "PASS", classify(observed)),
        ("Conflicting output and mismatched hash", "INCOMPARABLE", classify(mixed)),
        ("Stale or online-unverified state marker", "INCOMPARABLE", classify({**observed, "mode": "online-unverified"})),
        ("Missing target", "INCOMPARABLE", classify({**observed, "node": {"found": False}})),
        ("Injected case", "INJECTED_FAULT", original["verdict"]),
    ]
    historical, code = compare(json.loads(EXAMPLE.read_bytes()))
    assert code == 0
    controls.append(("Pinned Node historical fixture", "DOCUMENTED_FIX", historical["classification"]))
    assert all(expected == actual for _, expected, actual in controls)
    response = {"platform": platform.platform(), "versions": versions(), "seed": 7, "coverage": coverage,
                "semantic_coverage": spec, "controls": controls, "complexity": reduced["complexity"],
                "seconds_including_subprocesses": round(time.monotonic() - started, 2)}
    (destination / "evaluation.json").write_text(json.dumps(response, indent=2), encoding="utf-8")
    (destination / "node-upgrade.json").write_text(json.dumps(historical, indent=2), encoding="utf-8")
    print(json.dumps(response))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
