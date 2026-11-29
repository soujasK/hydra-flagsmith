"""Collect the two local reliability controls shown in the demo."""
import copy
import json
from pathlib import Path
import re
import sys
import time
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hydra import classify, evaluate


def snapshot_control():
    fixture = Path(__file__).resolve().parents[1] / "fixtures" / "segment-match.json"
    original = json.loads(fixture.read_bytes())["scenario"]
    updated = copy.deepcopy(original)
    updated["document"]["project"]["segments"] = []
    old = evaluate(original, metamorphic=False)["observation"]
    new = evaluate(updated, metamorphic=False)["observation"]
    mixed = {**old, "node": new["node"], "node_snapshot": new["node_snapshot"]}
    verdict = classify(mixed)
    assert mixed["python_snapshot"] != mixed["node_snapshot"]
    assert mixed["python"]["value"] != mixed["node"]["value"] and verdict == "INCOMPARABLE"
    return {"python_snapshot": mixed["python_snapshot"], "node_snapshot": mixed["node_snapshot"],
            "python_value": mixed["python"]["value"], "node_value": mixed["node"]["value"],
            "verdict": verdict}


def request(route, payload=None, headers=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = Request("http://127.0.0.1:8765/api/" + route, body,
                  headers={"Content-Type": "application/json", **(headers or {})})
    with urlopen(req, timeout=20) as response:
        data = response.read()
    return data.decode() if route.endswith("/events") else json.loads(data)


def campaign_control():
    routes = []
    for seed, count in [(813, 20), (814, 6)]:
        result = request("runs", {"seed": seed, "count": count, "inject": False,
                                  "families": ["segment-precedence"]})
        routes.append("runs/" + result["id"])

    def checkpoint(states):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            records = [request(route) for route in routes]
            if [r["state"] for r in records] == states:
                return [{"id": r["id"], "seed": r["settings"]["seed"], "state": r["state"],
                         "evaluated": r["coverage"]["evaluated"], "requested": r["coverage"]["requested"]}
                        for r in records]
            time.sleep(0.05)
        raise RuntimeError(f"Campaigns did not reach {states}")

    overlap = checkpoint(["running", "running"])
    assert request(routes[0] + "/cancel", {})["accepted"]
    final = checkpoint(["cancelled", "completed"])
    assert final[0]["evaluated"] < 20 and final[1]["evaluated"] == 6
    assert all(case["scenario"]["seed"] == 814 for case in request(routes[1])["cases"])
    events = routes[1] + "/events"
    ids = re.findall(r"^id: (\d+)$", request(events), re.M)
    resumed = request(events, headers={"Last-Event-ID": ids[-2]})
    replayed = re.findall(r"^id: (\d+)$", resumed, re.M)
    assert replayed == ids[-1:]
    return {"overlap": overlap, "final": final, "resume_after": ids[-2], "received": replayed}


if __name__ == "__main__":
    print(json.dumps({"snapshots": snapshot_control(), "campaigns": campaign_control()}, indent=2))
