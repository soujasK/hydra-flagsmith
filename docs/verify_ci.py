"""Rehearse the workflow's replay and coverage policies in fresh CLI processes."""
import argparse
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
parser.add_argument("--diagnostic", type=Path, default=Path("fixtures/controls/reduced-segment.json"))
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=False)


def check(name, command, code, environment=None):
    result = subprocess.run([sys.executable, "hydra.py", *map(str, command)], capture_output=True,
                            env=environment, text=True, encoding="utf-8", timeout=90)
    (args.output / (name + ".jsonl")).write_text(result.stdout, encoding="utf-8")
    if result.stderr:
        (args.output / (name + ".stderr.log")).write_text(result.stderr, encoding="utf-8")
    line = result.stdout.splitlines()
    summary = json.loads(line[-1]) if line else {}
    print(name, "exit", result.returncode, summary.get("contract_verdict", summary.get("verdict", "")), flush=True)
    assert result.returncode == code, (name, result.returncode, code)
    return summary


observed = check("diagnostic-replay", ["replay", args.diagnostic], 0)
assert observed["reproduced"] and observed["verdict"] == "INJECTED_FAULT"
check("diagnostic-ci", ["replay", args.diagnostic, "--ci"], 2)
candidate_path = args.output / "generated-regression.json"
proposal = check("sdk-spec-proposal", ["export-spec", args.diagnostic, "--regression-output", candidate_path], 0)
assert proposal["status"] == "GENERATED_UNVERIFIED"
(args.output / "matching-segment.feature").write_text(proposal["gherkin"], encoding="utf-8")
reviewed = check("reviewed-regression", ["replay", "fixtures/segment-match.json", "--ci"], 0)
assert reviewed["contract_verdict"] == "PASS"

candidate = json.loads(candidate_path.read_bytes())
assert candidate["source"]["injected"] and not candidate["scenario"]["injected"]
wrong = copy.deepcopy(candidate)
wrong["expected_result"]["enabled"] = False
wrong_path = args.output / "local-wrong-expectation.json"
wrong_path.write_text(json.dumps(wrong, indent=2), encoding="utf-8")
assert check("local-wrong-expectation-result", ["replay", wrong_path, "--ci", "--check-proposal"], 1)["contract_verdict"] == "VIOLATION"
assert check("corrected-expectation-result", ["replay", candidate_path, "--ci", "--check-proposal"], 0)["contract_verdict"] == "PASS"
invalid = args.output / "invalid-fixture.json"
invalid.write_text("{}", encoding="ascii")
check("invalid-fixture-result", ["replay", invalid, "--ci"], 2)
without_node = {**os.environ, "PATH": str(args.output.resolve())}
assert check("worker-unavailable", ["replay", candidate_path, "--ci", "--check-proposal"], 2, without_node)["verdict"] == "INFRA_ERROR"
for required, code in ((30, 1), (12, 0)):
    summary = check(f"coverage-{required}", ["fuzz", "--seed", 7, "--cases", 30, "--family",
                    "segment-precedence", "--min-evaluated", required], code)
    assert summary["coverage"]["evaluated"] == 12
    assert summary["coverage"]["reason"] == "finite_scenario_space_exhausted"
print("CI rehearsal passed", flush=True)
