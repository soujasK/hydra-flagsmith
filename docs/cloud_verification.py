"""Verify HYDRA against a running experiment on Flagsmith Cloud.

1. Capture the environment through the Edge API with a server-side key (as the GitHub Action does).
2. Ask Flagsmith Cloud's own servers which value they serve each identity (remote evaluation).
3. Check that HYDRA's offline evaluation in the official SDKs assigns every identity the same value.
4. Gate an upgrade and a rollback against the Cloud experiment.

    FLAGSMITH_SERVER_KEY=ser.… python docs/cloud_verification.py FEATURE OUTPUT.json
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cohort import evaluate_cohort, experiment_rollouts  # noqa: E402

API = "https://edge.api.flagsmith.com/api/v1/"
FEATURE, OUTPUT = sys.argv[1], Path(sys.argv[2])
COUNT = int(os.environ.get("HYDRA_CLOUD_IDENTITIES", "200"))


def hydra(*args):
    return subprocess.run([sys.executable, str(ROOT / "hydra.py"), *args], capture_output=True, text=True)


with tempfile.TemporaryDirectory() as folder:
    fixture_path = Path(folder) / "cloud-cohort.json"
    capture = hydra("cohort-capture", str(fixture_path), "--api-url", API, "--feature", FEATURE)
    if capture.returncode:
        sys.exit("capture failed: " + capture.stderr[-400:])
    fixture = json.loads(fixture_path.read_bytes())
    document = fixture["scenario"]["document"]
    client_key = document["api_key"]
    rollouts = experiment_rollouts(document, FEATURE)

    identities = [f"cloud-check-{index:04d}" for index in range(COUNT)]
    served = []
    for identifier in identities:
        request = Request(API + "identities/?identifier=" + identifier,
                          headers={"X-Environment-Key": client_key, "User-Agent": "hydra-verification"})
        flags = json.load(urlopen(request, timeout=20))["flags"]
        flag = next(item for item in flags if item["feature"]["name"] == FEATURE)
        served.append(flag["feature_state_value"])

    _, rows = evaluate_cohort(document, FEATURE, identities, ["python", "current"])
    agreement = {}
    for slot, row in rows.items():
        values = [item.get("value") for item in row.get("results") or []]
        agreement[slot] = {"sdk": f"{row.get('sdk')} {row.get('version')}", "status": row["status"],
                           "matches_cloud": sum(1 for a, b in zip(values, served) if a == b), "checked": len(served)}

    gates = []
    for baseline, candidate in (("node@8.1.1", "node@9.5.0"), ("node@8.1.1", "node@8.0.1"), ("python@6.7.0", "python@4.0.1")):
        report_path = Path(folder) / "report.json"
        result = hydra("cohort-gate", str(fixture_path), "--baseline", baseline, "--candidate", candidate,
                       "--report", str(report_path), "--suggest")
        report = json.loads(report_path.read_bytes())
        gates.append({"baseline": baseline, "candidate": candidate, "classification": report["classification"],
                      "exit_code": result.returncode, "moved_identities": report.get("moved_identities"),
                      "cohort_size": report.get("cohort_size"),
                      "nearest_safe_release": (report.get("suggestion") or {}).get("release")})

served_counts = {value: served.count(value) for value in sorted(set(map(str, served)))}
result = {"flagsmith": "Flagsmith Cloud (edge.api.flagsmith.com)", "feature": FEATURE,
          "running_experiments_captured": len(rollouts),
          "experiment": (rollouts[0]["experiment"] if rollouts else None),
          "cloud_served_values": served_counts, "offline_vs_cloud": agreement, "gates": gates,
          "server_key_stored": "ser." in json.dumps(fixture)}
result["pass"] = (len(rollouts) == 1 and not result["server_key_stored"]
                  and all(v["matches_cloud"] == v["checked"] for v in agreement.values())
                  and gates[0]["exit_code"] == 0 and gates[1]["exit_code"] == 1)
OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
sys.exit(0 if result["pass"] else 1)
