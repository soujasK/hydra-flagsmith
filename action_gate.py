"""Zero-config driver for the HYDRA GitHub Action.

Everything is optional except the server-side key (or a frozen fixture):
* the Flagsmith API defaults to Flagsmith Cloud's Edge API;
* the experiment feature is found in the environment document;
* on pull requests, the SDK change is read from the manifests the pull request changed
  (package.json, requirements*.txt), in any directory.
"""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from cohort import (experiment_rollouts, fixture_from_document, gate, gate_markdown, nearest_safe_release,
                    release_from_manifest)
from hydra import digest

CLOUD = "https://edge.api.flagsmith.com/api/v1/"
MANIFEST = re.compile(r"(^|/)(package\.json|requirements[^/]*\.txt)$")


def env(name, default=""):
    return (os.environ.get(name) or default).strip()


def github(path, raw=False):
    request = Request("https://api.github.com/" + path, headers={
        "Authorization": "Bearer " + env("GH_TOKEN"), "User-Agent": "hydra-flagsmith-action",
        "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"})
    with urlopen(request, timeout=30) as response:
        body = response.read()
    return body.decode("utf-8") if raw else json.loads(body)


def changed_manifests(event):
    pr = event["pull_request"]
    repo = env("GITHUB_REPOSITORY")
    files, page = [], 1
    while True:
        batch = github(f"repos/{repo}/pulls/{pr['number']}/files?per_page=100&page={page}")
        files += batch
        if len(batch) < 100:
            break
        page += 1
    return [item["filename"] for item in files if MANIFEST.search(item["filename"])]


def release_at(repo, path, sha):
    try:
        return release_from_manifest(github(f"repos/{repo}/contents/{quote(path)}?ref={sha}", raw=True), path)
    except Exception:  # file added or removed in the pull request, or not a Flagsmith pin
        return None


def pairs(event):
    baseline, candidate = env("INPUT_BASELINE"), env("INPUT_CANDIDATE")
    if baseline and candidate:
        return [{"manifest": None, "baseline": baseline, "candidate": candidate}]
    if not event.get("pull_request"):
        return []
    pr = event["pull_request"]
    manifests = [env("INPUT_MANIFEST")] if env("INPUT_MANIFEST") else changed_manifests(event)
    found = []
    for path in manifests:
        before = release_at(pr["base"]["repo"]["full_name"], path, pr["base"]["sha"])
        after = release_at(pr["head"]["repo"]["full_name"], path, pr["head"]["sha"])
        if before and after and before != after:
            found.append({"manifest": path, "baseline": before, "candidate": after})
    return found


def fixtures():
    if env("INPUT_FIXTURE"):
        fixture = json.loads(Path(env("INPUT_FIXTURE")).read_bytes())
        return [(fixture["scenario"]["feature"], fixture)]
    key = env("FLAGSMITH_SERVER_KEY")
    if not key.startswith("ser."):
        raise ValueError("HYDRA needs `flagsmith-server-key` (a server-side key, ser.…) or a `fixture`.")
    from controlplane import AdminAPI
    document = AdminAPI(env("INPUT_API_URL", CLOUD)).call("GET", "/environment-document/", environment_key=key)
    features = [env("INPUT_FEATURE")] if env("INPUT_FEATURE") else sorted({
        state["feature"]["name"] for segment in document["project"]["segments"] for state in segment["feature_states"]
        if (state.get("metadata") or {}).get("experiment")})
    return [(name, fixture_from_document(document, name, "live-flagsmith-experiment", live_snapshot=digest(document)))
            for name in features if experiment_rollouts(document, name)]


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    out = Path(env("RUNNER_TEMP", ".")) / "hydra"
    out.mkdir(parents=True, exist_ok=True)
    event = json.loads(Path(env("GITHUB_EVENT_PATH")).read_bytes()) if env("GITHUB_EVENT_PATH") else {}
    policy = {"cohort_identities": int(env("INPUT_COHORT", "400")),
              "max_moved_identities": int(env("INPUT_MAX_MOVED", "0"))}
    changes = pairs(event)
    sections, worst, rows = [], 0, []
    if not changes:
        sections.append("### HYDRA experiment safety gate: no Flagsmith SDK change to check\n\n"
                        "This pull request does not change a pinned Flagsmith SDK release "
                        "(package.json or requirements*.txt). Nothing to gate.")
    else:
        experiments = fixtures()
        if not experiments:
            sections.append("### HYDRA experiment safety gate: no running experiment\n\n"
                            "The environment has no running Flagsmith Experiment, so this SDK change cannot move "
                            "anyone between variations.")
        for change in changes:
            for feature, fixture in experiments:
                report, code = gate(fixture, change["baseline"], change["candidate"], policy)
                if code == 1 and env("INPUT_SUGGEST", "true") == "true":
                    report["suggestion"] = nearest_safe_release(fixture, report["baseline_slot"], report["candidate_slot"])
                worst = max(worst, code)
                where = f"`{change['manifest']}`: " if change["manifest"] else ""
                sections.append(f"<sub>{where}{change['baseline']} → {change['candidate']} · feature `{feature}`</sub>\n\n"
                                + gate_markdown(report, code))
                rows.append({**change, "feature": feature, "classification": report["classification"],
                             "exit_code": code, "moved_identities": report.get("moved_identities")})
    markdown = "\n\n---\n\n".join(sections) + "\n"
    (out / "cohort-gate.md").write_text(markdown, encoding="utf-8")
    (out / "cohort-gate.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if env("GITHUB_STEP_SUMMARY"):
        with open(env("GITHUB_STEP_SUMMARY"), "a", encoding="utf-8") as summary:
            summary.write(markdown)
    first = rows[0] if rows else {}
    outputs = {"exit-code": worst, "classification": first.get("classification", "NO_SDK_CHANGE" if not changes else ""),
               "moved-identities": first.get("moved_identities", ""), "baseline": first.get("baseline", ""),
               "candidate": first.get("candidate", ""), "report": out / "cohort-gate.json",
               "markdown": out / "cohort-gate.md", "checked": len(rows)}
    if env("GITHUB_OUTPUT"):
        with open(env("GITHUB_OUTPUT"), "a", encoding="utf-8") as handle:
            handle.writelines(f"{key}={value}\n" for key, value in outputs.items())
    for row in rows:
        if row["exit_code"] == 1:
            level = "error" if env("INPUT_FAIL", "true") == "true" else "warning"
            print(f"::{level} title=HYDRA experiment safety gate::{row['baseline']} → {row['candidate']} would corrupt "
                  f"the running experiment on {row['feature']} (see the job summary)")
    print(markdown)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # report, never leak the key
        detail = str(error) if isinstance(error, ValueError) else f"{type(error).__name__}: the gate could not run"
        print(f"::error title=HYDRA::{detail}")
        if env("GITHUB_OUTPUT"):
            with open(env("GITHUB_OUTPUT"), "a", encoding="utf-8") as handle:
                handle.write("exit-code=2\n")
        sys.exit(2)
