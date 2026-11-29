"""Operational-realism checks for the edit guard against the live self-hosted Flagsmith and workbench.

Scenarios: a lost webhook, an edit made while HYDRA is offline, a burst of concurrent edits and a
forged webhook. The experiment split and gate policy are restored afterwards.

    python docs/edit_guard_realism.py audit/edit-guard-realism.json
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from controlplane import AdminAPI  # noqa: E402
from hydra import digest  # noqa: E402

BENCH = "http://127.0.0.1:8765"
CONFIG = json.loads((ROOT / ".hydra-local/control-plane.json").read_text())
API = AdminAPI("http://127.0.0.1:8000/api/v1/", CONFIG["admin_token"])
KEY = CONFIG["environment_key"]
CONTAINER = "flagsmith-workbench-1"


def guard():
    return json.load(urlopen(BENCH + "/api/edit-guard", timeout=10))


def live_snapshot():
    return digest(AdminAPI("http://127.0.0.1:8000/api/v1/").call("GET", "/environment-document/",
                                                                environment_key=CONFIG["server_key"]))


def set_split(percent):
    API.call("PATCH", f"/environments/{KEY}/experiments/{CONFIG['experiment_id']}/rollout/", {
        "enabled": True, "rollout_percentage": 100, "feature_state_value": {"type": "string", "value": "uniform"},
        "multivariate_feature_state_values": [{"multivariate_feature_option": CONFIG["variant_option_id"],
                                               "percentage_allocation": percent}]})


def set_policy(cohort):
    feature = CONFIG["features"]["hydra_gate_policy"]
    state = next(s for s in API.call("GET", f"/environments/{KEY}/featurestates/?feature={feature}")["results"]
                 if s["feature_segment"] is None and s["identity"] is None)
    policy = {"cohort_identities": cohort, "baseline": "8.1.1", "candidate": "current",
              "max_moved_identities": 0, "require_variant_attribution": True}
    API.call("PUT", f"/features/featurestates/{state['id']}/", {
        "enabled": True, "feature": feature, "environment": CONFIG["environment_id"],
        "feature_state_value": {"type": "unicode", "string_value": json.dumps(policy, indent=1)}})


def webhook(enabled):
    for hook in API.call("GET", f"/environments/{KEY}/webhooks/"):
        if hook["url"].endswith("/api/flagsmith-webhook"):
            API.call("PATCH", f"/environments/{KEY}/webhooks/{hook['id']}/", {"enabled": enabled})


def wait_for(predicate, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except OSError:
            pass
        time.sleep(1)
    return None


def new_events(before):
    return [event for event in guard()["events"] if event["at"] >= before]


def stamp():
    time.sleep(1.1)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


results = {}
try:
    set_split(50)
    wait_for(lambda: guard()["checked_at"] and not any(
        e.get("source") == "webhook" and not e.get("already_measured") for e in new_events(stamp())), 5)
    time.sleep(25)

    # 1. Lost webhook: Flagsmith is told not to call HYDRA; reconciliation must still measure the edit.
    webhook(False)
    since = stamp()
    set_split(60)
    found = wait_for(lambda: [e for e in new_events(since) if e.get("moved_variant")], 60)
    results["lost_webhook"] = {"detected": bool(found), "event": found[0] if found else None,
                               "pass": bool(found) and found[0]["source"].startswith("reconciliation")}
    webhook(True)

    # 2. HYDRA offline: the edit happens while the workbench is stopped.
    subprocess.run(["docker", "stop", CONTAINER], check=True, capture_output=True)
    set_split(50)
    since = stamp()
    subprocess.run(["docker", "start", CONTAINER], check=True, capture_output=True)
    found = wait_for(lambda: [e for e in new_events(since) if e.get("source", "").startswith("startup")], 120)
    results["offline_edit"] = {"detected": bool(found), "event": found[0] if found else None,
                               "pass": bool(found) and found[0]["moved_variant"] == results["lost_webhook"]["event"]["moved_variant"]}

    # 3. Burst of concurrent edits from six threads; the guard must converge on Flagsmith's final state.
    wait_for(lambda: guard()["state"] == "watching", 60)
    since = stamp()
    edits = [lambda: set_split(55), lambda: set_policy(401), lambda: set_split(60),
             lambda: set_policy(402), lambda: set_split(45), lambda: set_policy(400)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda edit: edit(), edits))
    set_split(50)

    def converged():
        latest = next((e for e in guard()["events"] if not e.get("already_measured") and e.get("snapshot")), None)
        return latest is not None and latest["snapshot"] == live_snapshot() and latest
    # Flagsmith rebuilds the environment document asynchronously, so require the guard's last measured state
    # to equal Flagsmith's current document on two checks a reconciliation interval apart.
    first = wait_for(converged, 90)
    time.sleep(25)
    final = converged()
    events = new_events(since)
    moved_total = sum(e.get("moved_variant", 0) for e in events if not e.get("already_measured"))
    results["concurrent_burst"] = {"edits": len(edits) + 1, "events_recorded": len(events),
                                   "errors": [e for e in events if e.get("error")],
                                   "final_state_matches_flagsmith": bool(first and final),
                                   "users_moved_summed_over_events": moved_total,
                                   "pass": bool(first and final) and not any(e.get("error") for e in events)}

    # 4. Forged webhook.
    try:
        urlopen(Request(BENCH + "/api/flagsmith-webhook", b'{"event_type":"FLAG_UPDATED"}',
                        {"X-Flagsmith-Signature": "0" * 64, "Content-Type": "application/json"}), timeout=10)
        status = 200
    except HTTPError as error:
        status = error.code
    results["forged_webhook"] = {"status": status, "pass": status == 401}
finally:
    webhook(True)
    set_split(50)
    set_policy(400)

results["all_pass"] = all(v.get("pass") for v in results.values() if isinstance(v, dict))
output = json.dumps(results, indent=2)
print(output)
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(output + "\n", encoding="utf-8")
sys.exit(0 if results["all_pass"] else 1)
