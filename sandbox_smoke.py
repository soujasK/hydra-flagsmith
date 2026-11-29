"""Provision and verify a disposable, loopback-only Flagsmith sandbox."""
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from hydra import NoRedirect, capture, evaluate

BASE = "http://127.0.0.1:8000/api/v1"


def verify_checkout(base, server_key, compose=False):
    scenario = capture(base, "checkout", "synthetic-reviewer", server_key=server_key, compose_sandbox=compose)
    for traits, expected in (({}, "standard"), ({"plan": "reviewer"}, "review")):
        report = evaluate({**scenario, "traits": traits})
        observation = report.get("observation", {})
        print(json.dumps({"verdict": report["verdict"], "versions": report.get("versions"),
                          "snapshot": observation.get("python_snapshot"), "traits": traits,
                          "value": observation.get("python", {}).get("value")}))
        if report["verdict"] != "PASS" or observation["python"]["value"] != expected:
            return 2
    return 0


def provision(base=BASE, key_file=None, compose=False):
    token = None
    suffix = uuid4().hex[:12]
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def post(route, body, environment_key=None):
        headers = {"Content-Type": "application/json"}
        if environment_key:
            headers["X-Environment-Key"] = environment_key
        elif token:
            headers["Authorization"] = f"Token {token}"
        request = Request(base + route, json.dumps(body).encode(), headers, method="POST")
        with opener.open(request, timeout=8) as response:
            return json.load(response)

    password = uuid4().hex + "Aa1!"
    account = post("/auth/users/", {
        "email": f"hydra-{suffix}@example.com", "password": password,
        "re_password": password, "first_name": "HYDRA", "last_name": "Sandbox",
    })
    token = account["key"]
    org = post("/organisations/", {"name": f"HYDRA {suffix}"})
    project = post("/projects/", {"name": "HYDRA conformance", "organisation": org["id"]})
    project_path = f"/projects/{project['id']}"
    environment = post("/environments/", {"name": "Hydra review", "project": project["id"]})
    environment_path = f"/environments/{environment['api_key']}"
    server_key = post(environment_path + "/api-keys/", {"name": "Hydra offline proof"})["key"]
    feature = post(project_path + "/features/", {
        "name": "checkout", "default_enabled": True, "initial_value": "standard",
    })
    segment = post(project_path + "/segments/", {
        "name": "reviewers", "project": project["id"],
        "rules": [{"type": "ALL", "conditions": [], "rules": [{
            "type": "ANY", "rules": [],
            "conditions": [{"property": "plan", "operator": "EQUAL", "value": "reviewer"}],
        }]}],
    })
    post(environment_path + f"/features/{feature['id']}/create-segment-override/", {
        "enabled": True,
        "feature_state_value": {"type": "unicode", "string_value": "review"},
        "feature_segment": {"segment": segment["id"]},
    })
    post("/identities/", {"identifier": "synthetic-reviewer",
                          "traits": [{"trait_key": "plan", "trait_value": "reviewer"}]},
         environment_key=environment["api_key"])
    if verify_checkout(base, server_key, compose):
        return 2
    if key_file:
        from tempfile import NamedTemporaryFile
        key_file.parent.mkdir(exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=key_file.parent, delete=False) as output:
            output.write(server_key.encode())
        os.replace(output.name, key_file)
    return 0


def compose_demo():
    import fcntl
    key = Path("/seed/sandbox-key")
    base = "http://flagsmith:8000/api/v1"
    with (key.parent / ".provision.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if key.is_file():
            print("Verifying the existing checkout environment.")
            return verify_checkout(base, key.read_text().strip(), compose=True)
        return provision(base, key, compose=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--compose-demo"]:
            sys.exit(compose_demo())
        key_file = Path(".hydra-local/sandbox-key") if sys.argv[1:] == ["--connect-workbench"] else None
        sys.exit(provision(key_file=key_file))
    except HTTPError as error:
        print(f"Local Flagsmith returned HTTP {error.code} for {error.url.split('/api/v1')[-1].split('/')[1]}.",
              file=sys.stderr)
        sys.exit(2)
    except (OSError, ValueError, KeyError) as error:
        print(f"Sandbox could not be verified ({type(error).__name__}).", file=sys.stderr)
        sys.exit(2)
