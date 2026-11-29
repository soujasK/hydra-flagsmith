"""Experiment safety gate: will an SDK upgrade move identities between experiment variants?

Flagsmith buckets an identity into a percentage split by hashing the identity key with the
feature state. HYDRA freezes one environment document that contains a running experiment,
evaluates the same cohort of identities in every installed SDK, and compares three things:

* assignment: the value each identity receives (does the upgrade reshuffle the cohort?)
* attribution: the variant key the SDK reports (can exposures still be recorded?)
* split health: the observed split against the configured rollout (sample ratio mismatch)
"""
import copy
import json
import math
import os
import re
import sys
from pathlib import Path
import subprocess
import tempfile
from uuid import UUID

from flagsmith import Flagsmith
from flagsmith.offline_handlers import LocalFileHandler

from hydra import ROOT, canonical, digest, versions
from upgrade import PACKAGES

SLOTS = ("python", *PACKAGES)
DEFAULT_POLICY = {"cohort_identities": 400, "baseline": "8.1.1", "candidate": "current",
                  "max_moved_identities": 0, "require_variant_attribution": True}
SRM_THRESHOLD = 0.001


def cohort_identities(count):
    return [f"cohort-{index:05d}" for index in range(count)]


def experiment_rollouts(document, feature):
    """Return the experiment rollout overrides Flagsmith wrote for `feature`."""
    rollouts = []
    for segment in document["project"]["segments"]:
        for state in segment["feature_states"]:
            experiment = (state.get("metadata") or {}).get("experiment")
            if state["feature"]["name"] != feature or not experiment:
                continue
            split = [condition for rule in segment["rules"] for condition in rule["conditions"]
                     if condition["operator"] == "PERCENTAGE_SPLIT"]
            variants = [{"key": item["multivariate_feature_option"].get("key"),
                         "value": item["multivariate_feature_option"]["value"],
                         "weight": float(item["percentage_allocation"])}
                        for item in state["multivariate_feature_state_values"]]
            rollouts.append({"segment": segment["name"], "segment_id": segment["id"],
                             "experiment": experiment,
                             "rollout_percentage": float(split[0]["value"]) if len(split) == 1 else None,
                             "control_value": state["feature_state_value"],
                             "control_weight": 100.0 - sum(item["weight"] for item in variants),
                             "variants": variants})
    return rollouts


def _python(path, feature, identities):
    sdk = Flagsmith(offline_mode=True, offline_handler=LocalFileHandler(path))
    results = []
    for entry in identities:
        identifier, traits = (entry, {}) if isinstance(entry, str) else (entry["identifier"], entry.get("traits") or {})
        flag = next((item for item in sdk.get_identity_flags(identifier, traits).all_flags()
                     if item.feature_name == feature), None)
        results.append({"found": False} if flag is None else {
            "found": True, "enabled": flag.enabled, "valuePresent": True,
            "value": flag.value, "variant": flag.variant})
    return results


RELEASE = re.compile(r"^(node|python)@(\d{1,3}\.\d{1,3}\.\d{1,3})$")
SDK_CACHE = Path(os.environ.get("HYDRA_SDK_CACHE", ROOT / ".hydra-sdks"))
PYTHON_WORKER = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from importlib.metadata import version
try:
    from flagsmith import Flagsmith
    from flagsmith.offline_handlers import LocalFileHandler
except ImportError:
    print(json.dumps({"error": "release_has_no_offline_mode"}))
    raise SystemExit(0)
request = json.load(sys.stdin)
try:
    sdk = Flagsmith(offline_mode=True, offline_handler=LocalFileHandler(request["path"]))
    results = []
    for entry in request["identities"]:
        identifier, traits = (entry, {}) if isinstance(entry, str) else (entry["identifier"], entry.get("traits") or {})
        flag = next((item for item in sdk.get_identity_flags(identifier, traits).all_flags()
                     if item.feature_name == request["feature"]), None)
        results.append({"found": False} if flag is None else {
            "found": True, "enabled": flag.enabled, "valuePresent": True,
            "value": flag.value, "variant": getattr(flag, "variant", None)})
    print(json.dumps({"version": version("flagsmith"), "results": results}))
except Exception as error:  # an SDK failure is evidence
    print(json.dumps({"error": type(error).__name__, "raised": True}))
"""


def normalize_slot(slot):
    """Map `node@X.Y.Z` / `python@X.Y.Z` onto a pinned slot when it is already installed."""
    if slot in SLOTS:
        return slot
    match = RELEASE.match(str(slot))
    if not match:
        raise ValueError("slot")
    sdk, release = match.groups()
    if sdk == "python" and release == versions()["python"]:
        return "python"
    if sdk == "node":
        for pinned in PACKAGES:
            try:
                if json.loads((ROOT / "node_modules" / PACKAGES[pinned] / "package.json").read_text())["version"] == release:
                    return pinned
            except (OSError, ValueError, KeyError):
                continue
    return slot


def install_release(sdk, release):
    """Install one official SDK release into the HYDRA cache (once) and return its folder."""
    folder = SDK_CACHE / f"{sdk}-{release}"
    marker = folder / ".hydra-ready"
    if marker.exists():
        return folder
    folder.mkdir(parents=True, exist_ok=True)
    if sdk == "node":
        package = "@flagsmith/nodejs" if int(release.split(".")[0]) >= 9 else "flagsmith-nodejs"
        subprocess.run(["npm", "install", "--prefix", str(folder), "--no-save", "--no-audit", "--no-fund",
                        "--silent", f"{package}@{release}"], check=True, capture_output=True, timeout=300,
                       shell=os.name == "nt")
        (folder / "hydra-load.mjs").write_text(f"export * from '{package}';\n", encoding="utf-8")
        (folder / "package-name").write_text(package, encoding="utf-8")
    else:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                        "--no-input", "--target", str(folder), f"flagsmith=={release}"],
                       check=True, capture_output=True, timeout=300)
    marker.write_text(release, encoding="utf-8")
    return folder


def observe_release(slot, path, feature, identities, expected_snapshot):
    sdk, release = RELEASE.match(slot).groups()
    request = canonical({"path": str(path), "feature": feature, "identities": identities})
    try:
        folder = install_release(sdk, release)
    except (OSError, subprocess.SubprocessError):
        return {"slot": slot, "sdk": sdk, "version": release, "status": "EXECUTION_FAILURE",
                "reason": "release_could_not_be_installed"}
    row = {"slot": slot, "sdk": sdk, "version": release}
    try:
        if sdk == "python":
            child = subprocess.run([sys.executable, "-c", PYTHON_WORKER, str(folder)], input=request,
                                   capture_output=True, timeout=120)
            raw = json.loads(child.stdout or b'{"error": "worker_exit"}')
            raw["snapshot"] = digest_file(path)
        else:
            child = subprocess.run(["node", str(ROOT / "worker.mjs"), "release", str(folder / "hydra-load.mjs")],
                                   input=request, capture_output=True, timeout=120)
            raw = json.loads(child.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {**row, "status": "EXECUTION_FAILURE", "reason": type(error).__name__}
    row["snapshot"] = raw.get("snapshot")
    if child.returncode or "results" not in raw:
        return {**row, "status": "EXECUTION_FAILURE", "reason": raw.get("kind") or raw.get("error", "worker_exit"),
                **({"raised_by_sdk": True} if raw.get("raised") or raw.get("kind") else {})}
    if row["snapshot"] != expected_snapshot:
        return {**row, "status": "UNSUPPORTED_COMPARISON", "reason": "snapshot_mismatch"}
    return {**row, "status": "EVALUATED", "results": raw["results"]}


def observe_slot(slot, path, feature, identities, expected_snapshot):
    if RELEASE.match(slot):
        return observe_release(slot, path, feature, identities, expected_snapshot)
    if slot == "python":
        try:
            results = _python(path, feature, identities)
        except Exception as error:  # an SDK failure is evidence, not a crash
            return {"slot": slot, "status": "EXECUTION_FAILURE", "reason": type(error).__name__}
        return {"slot": slot, "sdk": "python", "version": versions()["python"], "status": "EVALUATED",
                "snapshot": digest_file(path), "results": results}
    try:
        package = json.loads((ROOT / "node_modules" / PACKAGES[slot] / "package.json").read_text())
        child = subprocess.run(["node", str(ROOT / "worker.mjs"), slot], capture_output=True, timeout=60,
                               input=canonical({"path": str(path), "feature": feature, "identities": identities}))
        raw = json.loads(child.stdout)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        return {"slot": slot, "status": "EXECUTION_FAILURE", "reason": type(error).__name__}
    row = {"slot": slot, "sdk": "node", "version": package["version"], "snapshot": raw.get("snapshot")}
    if child.returncode:
        return {**row, "status": "EXECUTION_FAILURE", "reason": raw.get("kind") or raw.get("error", "worker_exit")}
    if row["snapshot"] != expected_snapshot:
        return {**row, "status": "UNSUPPORTED_COMPARISON", "reason": "snapshot_mismatch"}
    return {**row, "status": "EVALUATED", "results": raw["results"]}


def digest_file(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evaluate_cohort(document, feature, identities, slots):
    with tempfile.TemporaryDirectory(prefix="hydra-cohort-") as folder:
        path = Path(folder) / "environment.json"
        path.write_bytes(canonical(document))
        snapshot = digest_file(path)
        return snapshot, {slot: observe_slot(slot, path, feature, identities, snapshot) for slot in slots}


def _gammq(a, x):
    """Regularized upper incomplete gamma Q(a, x), for chi-square tail probabilities."""
    if x <= 0:
        return 1.0
    if x < a + 1:
        term = total = 1.0 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-12:
                break
        return max(0.0, 1.0 - total * math.exp(-x + a * math.log(x) - math.lgamma(a)))
    b = x + 1 - a
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def split_health(results, rollout):
    """Compare observed variant keys with the configured rollout and weights (SRM check)."""
    if rollout is None or rollout["rollout_percentage"] is None:
        return None
    share = rollout["rollout_percentage"] / 100
    expected = {"control": share * rollout["control_weight"] / 100, "not_enrolled": 1 - share}
    for variant in rollout["variants"]:
        expected[variant["key"]] = share * variant["weight"] / 100
    observed = dict.fromkeys(expected, 0)
    for result in results:
        key = result.get("variant") if result.get("found") else None
        observed[key if key in observed else "not_enrolled"] += 1
    total = len(results)
    chi2 = sum((observed[key] - total * p) ** 2 / (total * p) for key, p in expected.items() if p > 0)
    df = sum(1 for p in expected.values() if p > 0) - 1
    p_value = _gammq(df / 2, chi2 / 2) if df > 0 else 1.0
    return {"observed": observed, "expected_share": expected, "chi_square": round(chi2, 4),
            "degrees_of_freedom": df, "p_value": round(p_value, 6),
            "sample_ratio_mismatch": p_value < SRM_THRESHOLD, "threshold": SRM_THRESHOLD}


def what_if(document, feature, identities, rollout):
    """Evaluate edited copies in the Python SDK to show how many identities each edit would move."""
    if rollout is None:
        return []
    _, reference = evaluate_cohort(document, feature, identities, ["python"])
    base = reference["python"].get("results")
    if base is None:
        return []

    def locate(doc):
        segment = next(s for s in doc["project"]["segments"] if s["id"] == rollout["segment_id"])
        state = next(s for s in segment["feature_states"] if s["feature"]["name"] == feature)
        return segment, state

    edits = []
    first = rollout["variants"][0] if rollout["variants"] else None
    if first and rollout["control_weight"] >= 10:
        doc = copy.deepcopy(document)
        _, state = locate(doc)
        state["multivariate_feature_state_values"][0]["percentage_allocation"] = first["weight"] + 10
        edits.append((f"Move 10 points of traffic from control to {first['key']}", doc))
    if rollout["rollout_percentage"]:
        doc = copy.deepcopy(document)
        segment, _ = locate(doc)
        for rule in segment["rules"]:
            for condition in rule["conditions"]:
                if condition["operator"] == "PERCENTAGE_SPLIT":
                    condition["value"] = str(rollout["rollout_percentage"] / 2)
        edits.append(("Halve the experiment rollout", doc))
    doc = copy.deepcopy(document)
    _, state = locate(doc)
    state["django_id"] = (state.get("django_id") or 0) + 100_000
    state["featurestate_uuid"] = str(UUID(int=int(UUID(state["featurestate_uuid"])) ^ 1))
    edits.append(("Recreate the experiment override (new feature state id)", doc))
    rows = []
    for label, doc in edits:
        _, observed = evaluate_cohort(doc, feature, identities, ["python"])
        after = observed["python"].get("results")
        if after is None:
            continue
        moved = sum(1 for a, b in zip(base, after) if a.get("variant") != b.get("variant"))
        changed_value = sum(1 for a, b in zip(base, after) if canonical(a.get("value")) != canonical(b.get("value")))
        rows.append({"edit": label, "moved_variant": moved, "changed_value": changed_value,
                     "moved_share": round(moved / len(identities), 4), "snapshot": digest(doc)})
    return rows


def fixture_from_document(document, feature, origin, policy=None, live_snapshot=None):
    document = copy.deepcopy(document)
    # Keep the environment's client-side key: Flagsmith hashes it together with the identity for percentage
    # splits, so replacing it would evaluate a reshuffled copy of the real users. Client-side keys are public by
    # design; a server-side key must never be stored.
    if not isinstance(document.get("api_key"), str) or document["api_key"].startswith("ser."):
        raise ValueError("The environment document must carry its client-side environment key.")
    if "ser." in json.dumps(document):
        raise ValueError("Refusing to store a server-side key in a fixture.")
    scenario = {"feature": feature, "document": document}
    return {"cohort_schema": 1, "origin": origin, "scenario": scenario, "scenario_hash": digest(scenario),
            "live_snapshot": live_snapshot, "policy": {**DEFAULT_POLICY, **(policy or {})}}


def summarize_slot(row):
    if row.get("status") != "EVALUATED":
        return {k: v for k, v in row.items() if k != "results"}
    values, variants = {}, {}
    for result in row["results"]:
        value = json.dumps(result.get("value")) if result.get("found") else "missing"
        values[value] = values.get(value, 0) + 1
        key = result.get("variant") or "none"
        variants[key] = variants.get(key, 0) + 1
    return {**{k: v for k, v in row.items() if k != "results"}, "values": values, "variants": variants}


def load_identities(rows):
    """Real identities: strings, or objects with identifier/identity, optional traits and the served variant."""
    identities = []
    for row in rows:
        if isinstance(row, str):
            identities.append({"identifier": row, "traits": {}})
        else:
            identifier = row.get("identifier") or row.get("identity")
            if not isinstance(identifier, str) or not identifier:
                raise ValueError("identity")
            traits = row.get("traits") or {}
            if not isinstance(traits, dict):
                raise ValueError("traits")
            identities.append({"identifier": identifier, "traits": traits,
                               **({"served_variant": row["variant"]} if row.get("variant") else {})})
    if not 10 <= len(identities) <= 5000:
        raise ValueError("cohort size")
    return identities


def gate(fixture, baseline=None, candidate=None, policy=None, include_what_if=True, identities=None):
    try:
        if fixture.get("cohort_schema") != 1 or fixture["scenario_hash"] != digest(fixture["scenario"]):
            raise ValueError("integrity")
        scenario = fixture["scenario"]
        document, feature = scenario["document"], scenario["feature"]
        policy = {**DEFAULT_POLICY, **fixture.get("policy", {}), **(policy or {})}
        baseline = normalize_slot(baseline or policy["baseline"])
        candidate = normalize_slot(candidate or policy["candidate"])
        if baseline == candidate:
            raise ValueError("slots")
        count = int(policy["cohort_identities"])
        if not 10 <= count <= 5000:
            raise ValueError("cohort size")
        if len(canonical(document)) > 512_000:
            raise ValueError("size")
    except (KeyError, TypeError, ValueError, AttributeError):
        return {"classification": "UNSUPPORTED_COMPARISON", "reason": "invalid_or_unsupported_fixture",
                "exit_code": 2}, 2
    served = None
    if identities is not None:
        try:
            real = load_identities(identities)
        except (ValueError, TypeError, AttributeError):
            return {"classification": "UNSUPPORTED_COMPARISON", "reason": "invalid_identities", "exit_code": 2}, 2
        served = [row.get("served_variant") for row in real]
        identities = [{"identifier": row["identifier"], "traits": row["traits"]} for row in real]
        count = len(identities)
    else:
        identities = cohort_identities(count)
    rollouts = experiment_rollouts(document, feature)
    rollout = rollouts[0] if len(rollouts) == 1 else None
    slots = list(dict.fromkeys(["python", baseline, candidate]))
    snapshot, rows = evaluate_cohort(document, feature, identities, slots)
    report = {"identity_source": "real identities" if served is not None else "synthetic identities",
              "feature": feature, "snapshot": snapshot, "live_snapshot": fixture.get("live_snapshot"),
              "origin": fixture.get("origin"), "policy": policy, "baseline_slot": baseline,
              "candidate_slot": candidate, "cohort_size": count, "rollout": rollout,
              "sdks": {slot: summarize_slot(row) for slot, row in rows.items()}}

    def finish(classification, reason, code):
        return {**report, "classification": classification, "reason": reason, "exit_code": code}, code

    if rollout is None:
        return finish("UNSUPPORTED_COMPARISON", "document_has_no_single_running_experiment_for_feature", 2)
    before, after, reference = rows[baseline], rows[candidate], rows["python"]
    if reference["status"] == "EVALUATED":
        report["split_health"] = split_health(reference["results"], rollout)
    if include_what_if:
        report["what_if"] = what_if(document, feature, identities, rollout)
    sdk_errors = {"release_could_not_be_installed", "OSError", "ValueError", "TimeoutExpired", "KeyError",
                  "FileNotFoundError", "worker_exit", "snapshot_mismatch",
                  "release_has_no_offline_mode"}
    if (before["status"] == "EVALUATED" and after["status"] == "EXECUTION_FAILURE"
            and (after.get("raised_by_sdk") or after.get("reason") not in sdk_errors)):
        return finish("CANDIDATE_CRASHES", f"candidate_sdk_raised_{after.get('reason')}_on_this_environment", 1)
    for name, row in (("baseline", before), ("candidate", after)):
        if row["status"] != "EVALUATED":
            return finish("EXECUTION_FAILURE" if row["status"] == "EXECUTION_FAILURE" else row["status"],
                          f"{name}_could_not_evaluate_the_cohort", 2)
    names = [entry if isinstance(entry, str) else entry["identifier"] for entry in identities]
    if served is not None and any(served):
        agreement = {}
        for slot, row in rows.items():
            if row.get("status") == "EVALUATED":
                checked = [(want, got.get("variant")) for want, got in zip(served, row["results"]) if want]
                agreement[slot] = {"checked": len(checked), "matches": sum(1 for want, got in checked if want == got)}
        report["served_variant_agreement"] = agreement
    pairs = list(zip(names, before["results"], after["results"]))
    moved = [identity for identity, a, b in pairs
             if (a.get("found"), a.get("enabled"), canonical(a.get("value")))
             != (b.get("found"), b.get("enabled"), canonical(b.get("value")))]
    lost = [identity for identity, a, b in pairs if a.get("variant") and not b.get("variant")]
    gained = [identity for identity, a, b in pairs if b.get("variant") and not a.get("variant")]
    enrolled = sum(1 for _, a, b in pairs if a.get("variant") or b.get("variant"))
    report.update(moved_identities=len(moved), moved_examples=moved[:10], attribution_lost=len(lost),
                  attribution_gained=len(gained), enrolled_identities=enrolled)
    if reference["status"] == "EVALUATED":
        report["candidate_matches_reference"] = all(
            canonical(b.get("value")) == canonical(r.get("value"))
            for b, r in zip(after["results"], reference["results"]))
    if len(moved) > int(policy["max_moved_identities"]):
        return finish("COHORT_MOVED", "upgrade_reassigns_identities_between_experiment_values", 1)
    if policy["require_variant_attribution"] and lost:
        return finish("ATTRIBUTION_LOST", "candidate_no_longer_reports_variant_keys_for_exposures", 1)
    if policy["require_variant_attribution"] and not any(b.get("variant") for _, _, b in pairs):
        return finish("ATTRIBUTION_UNAVAILABLE", "candidate_reports_no_variant_keys_so_exposures_cannot_be_recorded", 1)
    if gained:
        return finish("COHORT_STABLE_ATTRIBUTION_GAINED", "same_assignment_and_candidate_adds_variant_keys", 0)
    return finish("COHORT_STABLE", "every_identity_keeps_its_experiment_value_and_variant_key", 0)


def gate_summary(report, code):
    lines = [f"{report['classification']} (exit {code})", report["reason"].replace("_", " ")]
    for slot in (report.get("baseline_slot"), report.get("candidate_slot")):
        row = report.get("sdks", {}).get(slot)
        if row:
            detail = (f"values {row['values']}  variant keys {row['variants']}" if row.get("status") == "EVALUATED"
                      else row.get("reason", row.get("status")))
            lines.append(f"{slot:>8}  {row.get('sdk', '')} {row.get('version', '')}  {detail}")
    if "moved_identities" in report:
        lines.append(f"Moved identities {report['moved_identities']} / {report['cohort_size']}  "
                     f"attribution lost {report['attribution_lost']}  gained {report['attribution_gained']}")
    health = report.get("split_health")
    if health:
        lines.append(f"Split health  chi2 {health['chi_square']}  p {health['p_value']}  "
                     + ("SAMPLE RATIO MISMATCH" if health["sample_ratio_mismatch"] else "no mismatch"))
    for row in report.get("what_if", []):
        lines.append(f"What if: {row['edit']}  moves {row['moved_variant']} identities ({row['moved_share']:.1%})")
    if report.get("snapshot"):
        lines.append("Evaluated document SHA-256  " + report["snapshot"])
    return "\n".join(lines)


VERDICTS = {0: "✅ Safe to upgrade", 1: "❌ Upgrade would corrupt the running experiment", 2: "⚠️ Gate could not run"}


def gate_markdown(report, code):
    """Markdown report for a GitHub step summary or pull-request comment."""
    headline = {
        "COHORT_MOVED": f"❌ This SDK change would move {report.get('moved_identities')} of "
                        f"{report.get('cohort_size')} users between variations",
        "ATTRIBUTION_LOST": "❌ This SDK change would stop exposure attribution",
        "ATTRIBUTION_UNAVAILABLE": "⚠️ Assignment is unchanged, but this release reports no variant keys",
        "CANDIDATE_CRASHES": "💥 This SDK release crashes on your environment",
    }.get(report["classification"], VERDICTS.get(code, code))
    lines = [f"### HYDRA experiment safety gate: {headline}", "",
             f"**{report['classification']}** (exit {code}): {report['reason'].replace('_', ' ')}.", ""]
    if report.get("feature"):
        rollout = report.get("rollout") or {}
        experiment = (rollout.get("experiment") or {})
        name = experiment.get("name") if isinstance(experiment, dict) else None
        lines.append(f"Feature `{report['feature']}`" + (f" · experiment *{name}*" if name else "")
                     + f" · cohort of {report.get('cohort_size', '?')} identities"
                     + f" · `{report.get('baseline_slot')}` → `{report.get('candidate_slot')}`")
        lines.append("")
    sdks = report.get("sdks") or {}
    if sdks:
        lines += ["| Role | SDK | Values served | Variant keys reported |", "| --- | --- | --- | --- |"]
        for slot, row in sdks.items():
            role = ("Baseline" if slot == report.get("baseline_slot") else
                    "Candidate" if slot == report.get("candidate_slot") else "Reference")
            values = " · ".join(f"{k} {v}" for k, v in (row.get("values") or {}).items()) or row.get("status", "")
            keys = " · ".join(f"{k} {v}" for k, v in (row.get("variants") or {}).items()) or "—"
            lines.append(f"| {role} | {row.get('sdk', '')} {row.get('version', '')} | {values} | {keys} |")
        lines.append("")
    if "moved_identities" in report:
        lines.append(f"- Identities moved between variations: **{report['moved_identities']}** / {report['cohort_size']}")
        lines.append(f"- Variant attribution lost: **{report['attribution_lost']}** · gained: {report['attribution_gained']}")
    health = report.get("split_health")
    if health:
        lines.append(f"- Split health: χ² {health['chi_square']}, p {health['p_value']} · "
                     + ("**sample ratio mismatch**" if health["sample_ratio_mismatch"] else "no sample ratio mismatch"))
    if report.get("what_if"):
        lines += ["", "<details><summary>What would an edit to the running experiment do?</summary>", "",
                  "| Edit | Identities that change variation | Share |", "| --- | --- | --- |"]
        lines += [f"| {row['edit']} | {row['moved_variant']} | {row['moved_share']:.1%} |" for row in report["what_if"]]
        lines += ["", "</details>"]
    suggestion = report.get("suggestion")
    if code == 1 and suggestion and suggestion.get("release"):
        lines += ["", f"**✅ Nearest safe release: `{suggestion['release']}`**, gated against this same experiment "
                      f"({suggestion['cohort']} identities, {suggestion['classification'].replace('_', ' ').lower()}). "
                      f"Checked {len(suggestion['tried'])} newer release(s)."]
    elif code == 1 and suggestion:
        lines += ["", f"No safe newer release found among {len(suggestion['tried'])} checked."]
    if code == 1:
        lines += ["", "Full picture: run `python hydra.py cohort-matrix <fixture>` "
                      "([matrix for 66 official releases](https://github.com/soujasK/hydra-flagsmith/blob/main/audit/sdk-experiment-matrix.md))."]
    if report.get("snapshot"):
        lines += ["", f"<sub>Evaluated environment document SHA-256 `{report['snapshot']}` · "
                      "[HYDRA](https://github.com/soujasK/hydra-flagsmith)</sub>"]
    return "\n".join(lines)


NODE_RELEASES = ("5.0.0", "5.0.1", "5.1.0", "5.1.1", "6.0.0", "6.0.1", "6.1.0", "6.2.0", "7.0.2", "7.0.3",
                 "8.0.0", "8.0.1", "8.0.2", "8.1.0", "8.1.1", "8.1.2", "9.0.0", "9.0.1", "9.0.2", "9.0.3",
                 "9.1.0", "9.2.0", "9.3.0", "9.4.0", "9.5.0")
PYTHON_RELEASES = ("3.0.0", "3.0.1", "3.1.0", "3.2.0", "3.2.1", "3.2.2", "3.3.0", "3.4.0", "3.5.0", "3.6.0",
                   "3.7.0", "3.8.0", "3.9.0", "3.9.1", "3.9.2", "3.10.0", "3.10.1", "4.0.0", "4.0.1", "5.0.0",
                   "5.0.1", "5.0.2", "5.0.3", "5.1.0", "5.1.1", "5.2.0", "5.3.0", "5.3.1", "5.4.0", "5.5.0",
                   "6.0.0", "6.1.0", "6.2.0", "6.2.1", "6.2.2", "6.2.3", "6.3.0", "6.5.0", "6.5.1", "6.6.0", "6.7.0")
DEFAULT_RELEASES = tuple(f"node@{r}" for r in NODE_RELEASES) + tuple(f"python@{r}" for r in PYTHON_RELEASES)
VERDICT_SHORT = {"COHORT_STABLE": "✅ safe", "COHORT_STABLE_ATTRIBUTION_GAINED": "✅ safe",
                 "ATTRIBUTION_LOST": "⚠️ no variant keys", "ATTRIBUTION_UNAVAILABLE": "⚠️ no variant keys",
                 "COHORT_MOVED": "❌ reassigns users", "CANDIDATE_CRASHES": "💥 crashes",
                 "EXECUTION_FAILURE": "not runnable here"}


def matrix(fixture, releases=DEFAULT_RELEASES, reference="python", cohort=200, progress=lambda row: None):
    """Gate every release against one reference SDK on the same frozen experiment."""
    rows = []
    for release in releases:
        try:
            same = normalize_slot(release) == normalize_slot(reference)
        except ValueError:
            same = False
        if same:
            row = {"release": release, "classification": "REFERENCE", "exit_code": 0, "moved_identities": 0}
        else:
            report, code = gate(fixture, reference, release, {"cohort_identities": cohort}, include_what_if=False)
            candidate = (report.get("sdks") or {}).get(report.get("candidate_slot"), {})
            row = {"release": release, "classification": report["classification"], "exit_code": code,
                   "moved_identities": report.get("moved_identities"), "cohort_size": report.get("cohort_size"),
                   "values": candidate.get("values"), "variants": candidate.get("variants"),
                   "reason": candidate.get("reason"), "snapshot": report.get("snapshot")}
        rows.append(row)
        progress(row)
    return {"feature": fixture["scenario"]["feature"], "reference": reference, "cohort_size": cohort,
            "origin": fixture.get("origin"), "rows": rows}


def matrix_markdown(result):
    lines = [f"### HYDRA SDK × experiment compatibility matrix", "",
             f"Feature `{result['feature']}` · reference `{result['reference']}` · {result['cohort_size']} identities "
             "per release · same frozen environment document for every release", "",
             "| SDK release | Verdict | Identities moved | Values served | Variant keys |",
             "| --- | --- | --- | --- | --- |"]
    for row in result["rows"]:
        verdict = "reference" if row["classification"] == "REFERENCE" else VERDICT_SHORT.get(
            row["classification"], row["classification"])
        values = " · ".join(f"{k} {v}" for k, v in (row.get("values") or {}).items()) or row.get("reason") or "—"
        keys = " · ".join(f"{k} {v}" for k, v in (row.get("variants") or {}).items()) or "—"
        moved = row.get("moved_identities")
        lines.append(f"| `{row['release']}` | {verdict} | {'—' if moved is None else moved} | {values} | {keys} |")
    return "\n".join(lines)


def release_from_manifest(text, name=""):
    """Read the Flagsmith SDK release pinned in a package.json or requirements file."""
    if name.endswith(".json") or text.lstrip().startswith("{"):
        manifest = json.loads(text)
        for section in ("dependencies", "devDependencies"):
            for package in ("@flagsmith/nodejs", "flagsmith-nodejs"):
                spec = (manifest.get(section) or {}).get(package)
                if spec:
                    match = re.search(r"(\d+\.\d+\.\d+)", spec.split("@")[-1])
                    if match:
                        return f"node@{match.group(1)}"
        return None
    for line in text.splitlines():
        match = re.match(r"^\s*flagsmith\s*(?:\[[^\]]*\])?\s*[=~]=\s*(\d+\.\d+\.\d+)", line, re.IGNORECASE)
        if match:
            return f"python@{match.group(1)}"
    return None


def _release_key(release):
    return tuple(int(part) for part in release.split("@")[1].split("."))


def nearest_safe_release(fixture, baseline, candidate, cohort=200, limit=12):
    """When a change is unsafe, gate newer releases of the candidate's SDK and return the first one that passes."""
    try:
        slot = normalize_slot(candidate)
    except ValueError:
        return None
    if RELEASE.match(slot):
        sdk = slot.split("@")[0]
        floor = _release_key(slot)
    elif slot == "python":
        sdk, floor = "python", tuple(int(p) for p in versions()["python"].split("."))
    else:
        sdk = "node"
        try:
            floor = tuple(int(p) for p in json.loads((ROOT / "node_modules" / PACKAGES[slot] / "package.json").read_text())["version"].split("."))
        except (OSError, ValueError, KeyError):
            return None
    releases = NODE_RELEASES if sdk == "node" else PYTHON_RELEASES
    tried = []
    for release in releases:
        name = f"{sdk}@{release}"
        if _release_key(name) <= floor:
            continue
        if len(tried) >= limit:
            break
        report, code = gate(fixture, baseline, name, {"cohort_identities": cohort}, include_what_if=False)
        tried.append({"release": name, "classification": report["classification"], "exit_code": code})
        if code == 0:
            return {"release": name, "classification": report["classification"], "tried": tried, "cohort": cohort}
    return {"release": None, "tried": tried, "cohort": cohort}
