"""Verify overlapping workbench campaigns, cancellation, and SSE catch-up."""
import json
import os
import re
import time
from urllib.request import Request, urlopen

BASE = os.environ.get("HYDRA_TEST_URL", "http://127.0.0.1:8765") + "/api/"


def request(route, payload=None, headers=None):
    body = None if payload is None else json.dumps(payload).encode()
    request_headers = {} if headers is None else headers.copy()
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    with urlopen(Request(BASE + route, data=body, headers=request_headers), timeout=15) as response:
        content = response.read()
        return content.decode() if "text/event-stream" in response.headers.get("Content-Type", "") else json.loads(content)


def run(seed, count):
    settings = {"seed": seed, "count": count, "inject": False, "families": ["segment-logic"]}
    return "runs/" + request("runs", settings)["id"]


def wait(route):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        record = request(route)
        if record["state"] not in ("queued", "running", "cancelling"):
            return record
        time.sleep(0.2)
    raise TimeoutError(route)


cancelled = run(813, 20)
completed = run(814, 2)
assert request(cancelled + "/cancel", {})["accepted"]
first, second = wait(cancelled), wait(completed)
assert first["state"] == "cancelled" and len(first["cases"]) < 20
assert second["state"] == "completed" and len(second["cases"]) == 2
assert all(case["scenario"]["seed"] == 814 for case in second["cases"])
stream = request(completed + "/events")
ids = re.findall(r"^id: (\d+)$", stream, re.MULTILINE)
assert len(ids) >= 3 and ids == sorted(set(ids), key=int)
resumed = request(completed + "/events", headers={"Last-Event-ID": ids[-2]})
assert re.findall(r"^id: (\d+)$", resumed, re.MULTILINE) == ids[-1:]
print("Concurrent campaign isolation, durable cancellation, and SSE catch-up passed")
