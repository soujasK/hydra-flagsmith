"""Offline Flagsmith conformance, evidence, and regression replay."""
import argparse
import copy
import hashlib
from importlib.metadata import version
import json
import os
import platform
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

from flagsmith import Flagsmith
from flagsmith.offline_handlers import LocalFileHandler

ROOT = Path(__file__).resolve().parent
INJECTED = "INJECTED FAULT â€” NOT AN UPSTREAM FLAGSMITH BUG"
DEFAULT_FAMILIES = ("trait-boundary", "segment-logic", "flag-state")
FAMILIES = (*DEFAULT_FAMILIES, "segment-precedence")
PRECEDENCE_ENABLED = (True, False)
PRECEDENCE_VALUES = ("competing", "another", None)
PRECEDENCE_ORDERS = (True, False)
PRECEDENCE_SPACE = len(PRECEDENCE_ENABLED) * len(PRECEDENCE_VALUES) * len(PRECEDENCE_ORDERS)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def versions():
    return {"python": version("flagsmith"), "node": json.loads(
        (ROOT / "node_modules/@flagsmith/nodejs/package.json").read_text()
    )["version"]}


def baseline():
    return json.loads((ROOT / "baseline.json").read_text())


def portable_checkout_document():
    document = baseline()
    document["feature_states"][0].update(enabled=True, feature_state_value="standard")
    segment = document["project"]["segments"][0]
    segment["feature_states"][0].update(enabled=True, feature_state_value="review")
    segment["rules"][0]["rules"][0]["conditions"][0].update(property_="plan", value="reviewer")
    return document


def checkout_expectation(traits):
    return {"found": True, "enabled": True, "valuePresent": True, "variant": None,
            "value": "review" if traits.get("plan") == "reviewer" else "standard"}


STRATEGIES = ("uniform", "boundary-biased")


def bias_toward_boundary(scenario):
    """Aim traits at the generated segment rule. The uniform stream is left untouched."""
    rng = random.Random(digest(["boundary-biased", scenario["seed"], scenario["index"]]))
    if rng.random() >= 0.5:
        return
    rule = scenario["document"]["project"]["segments"][0]["rules"][0]["rules"][0]
    for condition in rule["conditions"]:
        scenario["traits"][condition["property_"]] = condition["value"]
        if rule["type"] == "ANY":
            break


def candidates(seed, attempt_limit, injected, families, strategy="uniform"):
    if strategy not in STRATEGIES:
        raise ValueError("Unknown generator strategy")
    rng = random.Random(seed)
    base = baseline()
    for index in range(attempt_limit):
        doc = copy.deepcopy(base)
        family = rng.choice(families)
        trait = rng.choice([False, True, "", "0", 0, -1, "bar", "Î²", None])
        traits = {"noise": rng.randrange(1_000_000)}
        if trait is not None:
            traits["foo"] = trait
        rule = doc["project"]["segments"][0]["rules"][0]["rules"][0]
        if family == "trait-boundary":
            rule["conditions"][0]["value"] = rng.choice(["bar", "0", "true", "Î²", ""])
        if family == "segment-logic":
            rule["type"] = rng.choice(["ANY", "ALL"])
            rule["conditions"].append({"operator": "EQUAL", "property_": "other", "value": "yes"})
            traits["other"] = rng.choice(["yes", "no"])
        if family == "flag-state":
            state = doc["feature_states"][0]
            state["enabled"] = rng.choice([True, False])
            state["feature_state_value"] = rng.choice([None, "", "false", "standard", "Î²"])
        if family == "segment-precedence":
            segments = doc["project"]["segments"]
            competitor = copy.deepcopy(segments[0])
            competitor.update(id=2, name="Competing segment")
            override = competitor["feature_states"][0]
            override.update(django_id=3, segment_id=2, enabled=rng.choice(PRECEDENCE_ENABLED),
                            feature_state_value=rng.choice(PRECEDENCE_VALUES),
                            featurestate_uuid="5ad4b0f4-8cc1-44f3-97ff-a06ca20e308b")
            override["feature_segment"]["priority"] = 1
            segments.append(competitor)
            if rng.choice(PRECEDENCE_ORDERS):
                segments.reverse()
            traits["foo"] = "bar"
        scenario = {"schema": 1, "generator": 1, "seed": seed, "index": index,
                    "family": family, "origin": "generated-synthetic", "fixture_base": digest(base),
                    "feature": "checkout", "identity": "synthetic-reviewer", "traits": traits,
                    "document": doc, "injected": injected}
        if strategy != "uniform":
            scenario["strategy"] = strategy
            if family != "segment-precedence":
                bias_toward_boundary(scenario)
        yield scenario


class CampaignCoverage:
    def __init__(self, requested):
        self.counts = dict(requested=requested, generated=0, distinct_valid=0,
                           duplicates=0, rejected=0, attempted=0, evaluated=0,
                           evaluation_errors=0, skipped=0, attempt_limit=requested * 12,
                           state="running", reason=None)

    def finish(self, state, reason):
        self.counts.update(state=state, reason=reason,
                           skipped=self.counts["distinct_valid"] - self.counts["attempted"])
        return self.counts.copy()


def distinct_scenarios(seed, count, injected, families, coverage, stop=lambda: None, strategy="uniform"):
    counts = coverage.counts
    seen = set()
    # The precedence family has two enabled values, three override values and two orders.
    finite_size = PRECEDENCE_SPACE if set(families) == {"segment-precedence"} else None
    stream = iter(candidates(seed, counts["attempt_limit"], injected, families, strategy))
    while not stop():
        scenario = next(stream, None)
        if scenario is None:
            return
        counts["generated"] += 1
        try:
            validate(scenario)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            counts["rejected"] += 1
            continue
        signature = digest([scenario["document"], scenario["feature"], scenario["identity"],
                            {k: v for k, v in scenario["traits"].items() if k != "noise"}])
        if signature in seen:
            counts["duplicates"] += 1
            continue
        seen.add(signature)
        counts["distinct_valid"] += 1
        yield scenario
        if len(seen) == count or len(seen) == finite_size:
            return


def generate(seed, count, injected=False, families=DEFAULT_FAMILIES, strategy="uniform"):
    yield from distinct_scenarios(seed, count, injected, families, CampaignCoverage(count), strategy=strategy)


def counts_as_evaluated(report):
    return report.get("verdict") in {
        "PASS", "CONFIRMED_MISMATCH", "METAMORPHIC_VIOLATION", "INJECTED_FAULT", "UNSTABLE",
    }


def run_campaign(seed, count, injected, families, coverage, checkpoint, stop=lambda: None, strategy="uniform"):
    counts = coverage.counts
    def interrupted():
        reason = stop()
        if reason:
            state = "cancelled" if reason == "cancel_requested" else "partially_completed"
            coverage.finish(state, reason)
        return reason

    for scenario in distinct_scenarios(seed, count, injected, families, coverage, interrupted, strategy):
        if interrupted():
            break
        counts["attempted"] += 1
        checkpoint(None, None)
        started = time.monotonic()
        report = evaluate(scenario)
        report["duration_ms"] = round((time.monotonic() - started) * 1000)
        if counts_as_evaluated(report):
            counts["evaluated"] += 1
        else:
            counts["evaluation_errors"] += 1
        checkpoint(scenario, report)
        if not counts_as_evaluated(report):
            return coverage.finish("failed", "evaluation_" + report["verdict"].lower())
        if counts["evaluated"] == count:
            return coverage.finish("completed", "requested_count_met")
    if counts["reason"]:
        return counts.copy()
    if set(families) == {"segment-precedence"} and counts["distinct_valid"] == PRECEDENCE_SPACE:
        return coverage.finish("generator_exhausted", "finite_scenario_space_exhausted")
    if counts["generated"] >= counts["attempt_limit"]:
        return coverage.finish("partially_completed", "candidate_attempt_limit_reached")
    return coverage.finish("generator_exhausted", "candidate_stream_exhausted")


def validate(scenario):
    if scenario["schema"] != 1 or type(scenario["injected"]) is not bool:
        raise ValueError("schema")
    doc, feature = scenario["document"], scenario["feature"]
    if not isinstance(scenario["identity"], str) or not scenario["identity"]:
        raise ValueError("identity")
    if not isinstance(scenario["traits"], dict) or len(canonical(scenario)) > 512_000:
        raise ValueError("size")
    names = [item["feature"]["name"] for item in doc["feature_states"]]
    if len(set(names)) != len(names) or feature not in names:
        raise ValueError("target")
    if doc.get("next") or doc.get("pagination") or doc.get("results"):
        raise ValueError("incomplete environment document")
    if scenario["origin"] != "generated-synthetic":
        return
    states = doc["feature_states"]
    features = {item["feature"]["id"]: item["feature"]["name"] for item in states}
    if len(features) != len(states) or doc.get("identity_overrides") or doc.get("segment_overrides"):
        raise ValueError("unsupported generated document")
    segments = doc["project"]["segments"]
    if len({segment["id"] for segment in segments}) != len(segments):
        raise ValueError("duplicate segment id")
    for segment in segments:
        for state in segment["feature_states"]:
            feature = state["feature"]
            if features.get(feature["id"]) != feature["name"] or state["segment_id"] != segment["id"]:
                raise ValueError("invalid override reference")
        pending = [(rule, 1) for rule in segment["rules"]]
        while pending:
            rule, level = pending.pop()
            if level > 5 or rule["type"] not in {"ALL", "ANY"}:
                raise ValueError("unsupported rule")
            for condition in rule["conditions"]:
                if condition["operator"] != "EQUAL" or not isinstance(condition["property_"], str):
                    raise ValueError("unsupported condition")
            pending.extend((child, level + 1) for child in rule["rules"])


class SDKFailure(Exception):
    def __init__(self, evaluator, kind):
        self.evaluator = evaluator
        self.kind = kind


def pair(scenario):
    doc = scenario["document"]
    payload = canonical(doc)
    snapshot = hashlib.sha256(payload).hexdigest()
    with tempfile.TemporaryDirectory(prefix="hydra-") as folder:
        path = Path(folder) / "environment.json"
        path.write_bytes(payload)
        try:
            handler = LocalFileHandler(path)
            sdk = Flagsmith(offline_mode=True, offline_handler=handler)
            flags = sdk.get_identity_flags(scenario["identity"], scenario["traits"])
            flag = next((f for f in flags.all_flags() if f.feature_name == scenario["feature"]), None)
            python = {"found": False} if flag is None else {
                "found": True, "enabled": flag.enabled, "valuePresent": True,
                "value": flag.value, "variant": flag.variant,
            }
        except Exception as error:
            raise SDKFailure("python", type(error).__name__) from error
        worker = subprocess.run(["node", str(ROOT / "worker.mjs")], input=canonical({
            "path": str(path), "feature": scenario["feature"],
            "identity": scenario["identity"], "traits": scenario["traits"],
        }), capture_output=True, timeout=8)
        if worker.returncode:
            if worker.returncode == 2:
                try:
                    failure = json.loads(worker.stdout)
                except ValueError:
                    failure = {}
                if isinstance(failure, dict) and failure.get("error") in {
                    "Error", "TypeError", "RangeError", "SyntaxError", "ReferenceError"
                }:
                    raise SDKFailure("node", failure["error"])
            raise subprocess.CalledProcessError(worker.returncode, worker.args)
        try:
            node = json.loads(worker.stdout)
            node["result"]
            node["snapshot"]
        except (ValueError, KeyError, TypeError) as error:
            raise OSError("Invalid Node worker response") from error
    return {"python": python, "node": node["result"], "python_snapshot": snapshot,
            "node_snapshot": node["snapshot"], "mode": "offline"}


def classify(observation):
    if observation["mode"] != "offline" or observation["python_snapshot"] != observation["node_snapshot"]:
        return "INCOMPARABLE"
    if not observation["python"]["found"] or not observation["node"]["found"]:
        return "INCOMPARABLE"
    return "PASS" if canonical(observation["python"]) == canonical(observation["node"]) else "DIFFERENT"


def transformations(scenario):
    doc = scenario["document"]
    segments = doc["project"].get("segments", [])
    if scenario["origin"] != "generated-synthetic" or doc.get("identity_overrides"):
        return
    def references(rules):
        for rule in rules:
            yield from (c.get("property", c.get("property_")) for c in rule.get("conditions", []))
            yield from references(rule.get("rules", []))
    used = {key for seg in segments for key in references(seg["rules"])}
    if "hydra_extra" not in used and "hydra_extra" not in scenario["traits"]:
        extra = copy.deepcopy(scenario)
        extra["traits"]["hydra_extra"] = True
        yield "irrelevant-trait", extra
    if scenario["family"] == "segment-precedence" and len(segments) == 2:
        overrides = [state for segment in segments for state in segment["feature_states"]]
        priorities = [state.get("feature_segment", {}).get("priority") for state in overrides]
        if (len(overrides) == 2 and all(type(priority) is int for priority in priorities)
                and len(set(priorities)) == 2
                and all(state["feature"]["name"] == scenario["feature"] for state in overrides)):
            reordered = copy.deepcopy(scenario)
            reordered["document"]["project"]["segments"].reverse()
            yield "segment-order-with-unique-priorities", reordered
    if all(s["feature"]["type"] == "STANDARD" and not s["feature"].get("dependencies")
           for s in doc["feature_states"]) and not doc.get("segment_overrides") :
        extra = copy.deepcopy(scenario)
        feature = copy.deepcopy(doc["feature_states"][0])
        feature["feature"] = {"id": 991, "name": "hydra_unrelated", "type": "STANDARD"}
        feature["django_id"] = 991
        feature["featurestate_uuid"] = "14dbc9b6-a6ce-4318-b641-b6827dc38ec3"
        if all(s["feature"]["id"] != 991 and s["feature"]["name"] != "hydra_unrelated"
               for s in doc["feature_states"]):
            extra["document"]["feature_states"].append(feature)
            yield "unrelated-flag", extra


def observation_signature(verdict, observation, relations):
    return digest([verdict, observation["python"], observation["node"], {
        name: [r["affected"], r["observation"]["python"], r["observation"]["node"]]
        for name, r in relations.items() if r["verdict"] == "VIOLATION"
    }])


def observe(scenario, metamorphic=True):
    observation = pair(scenario)
    verdict = classify(observation)
    relations = {}
    if verdict != "INCOMPARABLE" and metamorphic:
        for relation, changed in transformations(scenario):
            comparison = pair(changed)
            if classify(comparison) == "INCOMPARABLE":
                relations[relation] = {"verdict": "SKIPPED", "observation": comparison}
                continue
            affected = [sdk for sdk in ("python", "node")
                        if canonical(observation[sdk]) != canonical(comparison[sdk])]
            relations[relation] = {"verdict": "VIOLATION" if affected else "PASS",
                                   "affected": affected, "observation": comparison}
    underlying = verdict
    if verdict == "PASS" and scenario["injected"] and not any(
        relation["verdict"] == "VIOLATION" for relation in relations.values()
    ):
        observation["node_before_injection"] = observation["node"]
        observation["node"] = {**observation["node"], "enabled": not observation["node"]["enabled"]}
        verdict = "INJECTED_FAULT"
    elif verdict == "PASS" and any(r["verdict"] == "VIOLATION" for r in relations.values()):
        verdict = "METAMORPHIC_VIOLATION"
    signature = observation_signature(verdict, observation, relations)
    return {"verdict": verdict, "underlying": underlying, "observation": observation,
            "relations": relations, "signature": signature}


def evaluate(scenario, metamorphic=True):
    try:
        validate(scenario)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {"verdict": "INVALID_SCENARIO"}
    try:
        first = observe(scenario, metamorphic)
        first["versions"] = versions()
        if first["verdict"] in {"DIFFERENT", "METAMORPHIC_VIOLATION", "INJECTED_FAULT"}:
            repeats = [first["signature"]] + [observe(scenario, metamorphic)["signature"] for _ in range(2)]
            first["repeats"] = repeats
            if len(set(repeats)) != 1:
                first["verdict"] = "UNSTABLE"
            elif first["verdict"] == "DIFFERENT":
                first["verdict"] = "CONFIRMED_MISMATCH"
        if scenario["injected"]:
            first["notice"] = INJECTED
        return first
    except SDKFailure as error:
        return {"verdict": "SDK_ERROR", "evaluator": error.evaluator, "exception": error.kind}
    except subprocess.TimeoutExpired:
        return {"verdict": "TIMEOUT", "evaluator": "node"}
    except (OSError, subprocess.CalledProcessError):
        return {"verdict": "INFRA_ERROR"}
    except Exception as error:
        return {"verdict": "SDK_ERROR", "exception": type(error).__name__}


def reduction_edits(scenario):
    for trait in sorted(scenario["traits"]):
        yield "remove trait " + trait, ["traits", trait], False
    if scenario["origin"] != "generated-synthetic":
        return
    document = scenario["document"]
    segment_path = ["document", "project", "segments"]
    segments = document["project"]["segments"]
    states = document["feature_states"]
    referenced = {item["feature"]["id"] for seg in segments for item in seg["feature_states"]}
    if not any(item["feature"].get("dependencies") for item in states):
        for i in reversed(range(len(states))):
            feature = states[i]["feature"]
            if feature["name"] != scenario["feature"] and feature["id"] not in referenced:
                yield "remove unrelated flag " + feature["name"], ["document", "feature_states", i], False

    def conditions(rules, path):
        for i, rule in enumerate(rules):
            rule_path = [*path, i]
            if len(rule["conditions"]) > 1:
                for j in reversed(range(len(rule["conditions"]))):
                    # Keep at least one condition in this group.
                    if j > 0:
                        yield "remove rule condition", [*rule_path, "conditions", j], False
            yield from conditions(rule["rules"], [*rule_path, "rules"])

    for i, segment in enumerate(segments):
        yield from conditions(segment["rules"], [*segment_path, i, "rules"])
    if len(segments) > 1:
        for i in reversed(range(len(segments))):
            yield "remove segment " + segments[i]["name"], [*segment_path, i], False
    if segments:
        yield "remove all synthetic segments", segment_path, True


def minimize(scenario, expected, cancelled=lambda: False):
    current = copy.deepcopy(scenario)
    log = []
    target = expected.get("signature")
    if (not target or expected["verdict"] not in {"INJECTED_FAULT", "CONFIRMED_MISMATCH", "METAMORPHIC_VIOLATION"}):
        return {"status": "INELIGIBLE", "history": []}
    edits = list(reduction_edits(scenario))
    for label, path, clear in edits[:32]:
        if cancelled():
            return {"status": "CANCELLED", "history": log}
        candidate = copy.deepcopy(current)
        container = candidate
        for key in path[:-1]:
            container = container[key]
        before = container[path[-1]]
        if clear and not before:
            continue
        change = {"path": path, "before": before}
        if clear:
            container[path[-1]] = []
            change["after"] = []
        else:
            del container[path[-1]]
            change["removed"] = True
        result = evaluate(candidate)
        accepted = result["verdict"] == expected["verdict"] and result.get("signature") == target
        log.append({"edit": label, "change": change, "accepted": accepted,
                    "preserved_signature": accepted, "candidate_hash": digest(candidate),
                    "before_bytes": len(canonical(current)), "after_bytes": len(canonical(candidate)),
                    "result": result})
        if accepted:
            current = candidate
    if cancelled():
        return {"status": "CANCELLED", "history": log}
    final = evaluate(current)
    status = "VERIFIED" if final["verdict"] == expected["verdict"] and final.get("signature") == target else "UNSTABLE"
    if len(edits) > 32 and status == "VERIFIED":
        status = "BUDGET_EXHAUSTED"
    return {"status": status, "history": log, "scenario": current, "result": final,
            "complexity": {"unit": "canonical_json_bytes", "original": len(canonical(scenario)),
                           "final": len(canonical(current)), "attempt_limit": 32}}


SPEC_REVISION = "942568f18f0b0178c61975c6d6e3b73ec7bf9864"
SPEC_BASIS = ("https://github.com/Flagsmith/sdk-spec/blob/" + SPEC_REVISION
              + "/features/local__get_identity_flags.feature")


def bundle(scenario, report):
    if (scenario["origin"] != "generated-synthetic"
            or scenario["document"].get("api_key") != baseline()["api_key"]):
        raise ValueError("Only synthetic workbench snapshots can be exported")
    return {"fixture_schema": 1, "scenario": scenario, "scenario_hash": digest(scenario),
            "report": report, "report_hash": digest(report), "contract": "REVIEW_REQUIRED",
            "manifest": {"platform": platform.system(), "python_runtime": platform.python_version(),
                         "sdk_versions": report.get("versions"),
                         "snapshot": digest(scenario["document"]),
                         "replay_command": "python hydra.py replay PATH",
                         "limitations": ["Offline evaluation only", "Synthetic data",
                                         "An SDK difference alone does not establish expected behavior"]},
            "notice": INJECTED if scenario["injected"] else None}


def fixture_integrity(fixture):
    if not isinstance(fixture, dict) or fixture.get("fixture_schema") != 1:
        return False
    scenario, report = fixture.get("scenario"), fixture.get("report")
    manifest = fixture.get("manifest", {})
    if not all(isinstance(part, dict) for part in (scenario, report, manifest)):
        return False
    observation = report.get("observation", {})
    if not isinstance(scenario.get("document"), dict) or not isinstance(observation, dict):
        return False
    try:
        if fixture.get("scenario_hash") != digest(scenario):
            return False
        if "report_hash" in fixture and fixture["report_hash"] != digest(report):
            return False
        snapshot = digest(scenario["document"])
        if observation or report.get("signature") is not None:
            verdict = report["verdict"]
            if verdict == "CONFIRMED_MISMATCH":
                verdict = "DIFFERENT"
            elif verdict == "UNSTABLE":
                verdict = report["underlying"]
                if verdict == "PASS":
                    verdict = ("METAMORPHIC_VIOLATION" if any(
                        r["verdict"] == "VIOLATION" for r in report["relations"].values()) else "INJECTED_FAULT")
            if observation_signature(verdict, observation, report["relations"]) != report["signature"]:
                return False
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return False
    return (manifest.get("snapshot", snapshot) == snapshot
            and all(observation.get(key, snapshot) == snapshot
                    for key in ("python_snapshot", "node_snapshot")))


def map_matching_segment(scenario):
    """Map only the same one-flag, one-condition shape as the pinned spec."""
    if scenario.get("origin") != "generated-synthetic":
        return None
    doc = copy.deepcopy(scenario["document"])
    reference = baseline()
    try:
        state, = doc["feature_states"]
        segment, = doc["project"]["segments"]
        override, = segment["feature_states"]
        outer, = segment["rules"]
        inner, = outer["rules"]
        condition, = inner["conditions"]
        feature = scenario["feature"]
        identity = scenario["identity"]
        trait, = scenario["traits"]
        value = scenario["traits"][trait]
        if (feature != state["feature"]["name"] or condition["operator"] != "EQUAL"
                or trait != condition["property_"] or value != condition["value"]
                or any(not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", name)
                       for name in (feature, identity, trait, value))
                or type(state["enabled"]) is not bool or override["enabled"] is not True
                or any(not isinstance(item, str) or not re.fullmatch(r"[a-zA-Z0-9_-]*", item)
                       for item in (state["feature_state_value"], override["feature_state_value"]))):
            return None
        base_enabled, base_value = state["enabled"], state["feature_state_value"]
        override_value = override["feature_state_value"]
        # Only allow variation in the fields that the spec steps can recreate.
        ref_state = reference["feature_states"][0]
        ref_segment = reference["project"]["segments"][0]
        state.update(enabled=ref_state["enabled"], feature_state_value=ref_state["feature_state_value"])
        override["feature_state_value"] = ref_segment["feature_states"][0]["feature_state_value"]
        condition.update(ref_segment["rules"][0]["rules"][0]["conditions"][0])
        if doc != reference:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    expected = {"found": True, "enabled": True, "valuePresent": True,
                "value": override_value, "variant": None}
    return expected, f"""@local-evaluation
Feature: Matching a segment applies its override

  Scenario: Matching identity receives {feature} override
    Given a Flagsmith environment
    And the SDK evaluates flags locally
    And the environment has the following features:
      | feature | enabled | value |
      | {feature} | {json.dumps(base_enabled)} | {json.dumps(base_value)} |
    And a segment "hydra_match" where trait "{trait}" equals {json.dumps(value)}
    And segment "hydra_match" overrides feature "{feature}" with enabled true and value {json.dumps(override_value)}
    When the application gets the flags for identity "{identity}" with traits:
      | trait | value |
      | {trait} | {json.dumps(value)} |
    Then the application receives the following flags:
      | feature | enabled | value |
      | {feature} | true | {json.dumps(override_value)} |
"""


def spec_proposal(fixture):
    if not fixture_integrity(fixture):
        raise ValueError("Fixture digest mismatch")
    scenario = fixture["scenario"]
    mapped = map_matching_segment(scenario)
    if mapped is not None:
        expected, gherkin = mapped
        authored = fixture.get("expected_result")
        if authored is None or canonical(authored) == canonical(expected):
            return {
                "status": "GENERATED_UNVERIFIED", "basis": SPEC_BASIS,
                "sdk_spec_revision": SPEC_REVISION, "scenario_hash": fixture["scenario_hash"],
                "expected_result": expected, "gherkin": gherkin,
                "notice": INJECTED if scenario["injected"] else None,
                "reason": ("Candidate derived from the documented matching-segment behavior. "
                           "The Gherkin recreates the input without diagnostic injection. "
                           "Review and run it in sdk-spec before contribution."),
            }
    return {"status": "REVIEW_REQUIRED", "scenario_hash": fixture["scenario_hash"],
            "reason": "The scenario or authored expectation does not map to the supported SDK-spec contract.",
            "notice": fixture.get("notice")}


def contract_candidate(fixture, proposal):
    if proposal["status"] != "GENERATED_UNVERIFIED":
        raise ValueError("No independently supported expectation")
    source = fixture["scenario"]
    if source["injected"]:
        diagnostic, code = replay(fixture)
        if code != 0 or diagnostic["verdict"] != "INJECTED_FAULT" or not diagnostic["reproduced"]:
            raise ValueError("The diagnostic source could not be independently reproduced")
    scenario = {**source, "injected": False}
    fresh = bundle(scenario, evaluate(scenario))
    return {**fresh, "expected_result": proposal["expected_result"],
            "contract": "PROPOSED_FROM_PINNED_SPEC",
            "contract_basis": proposal["basis"],
            "source": {"scenario_hash": fixture["scenario_hash"], "injected": source["injected"]}}


def replay(fixture, ci=False, check_proposal=False):
    if not fixture_integrity(fixture):
        return {"verdict": "INVALID_SCENARIO", "replay": "FIXTURE_INTEGRITY_FAILURE"}, 2
    if ci and fixture.get("contract") == "PROPOSED_FROM_PINNED_SPEC" and not check_proposal:
        return {"verdict": "INCONCLUSIVE", "replay": "HUMAN_REVIEW_REQUIRED"}, 2
    scenario = fixture["scenario"]
    result = evaluate(scenario)
    if "versions" not in result:
        return {**result, "replay": "EVALUATION_UNAVAILABLE"}, 2
    if result["versions"] != fixture["report"].get("versions"):
        return {**result, "replay": "SDK_VERSION_MISMATCH"}, 2
    recorded = fixture["report"]
    reproduced = (result.get("signature") is not None
                  and result.get("signature") == recorded.get("signature")
                  and result["verdict"] == recorded.get("verdict"))
    result["reproduced"] = reproduced
    if ci and (scenario["injected"] or any(r["verdict"] == "SKIPPED" for r in result.get("relations", {}).values())):
        return result, 2
    expectation = fixture.get("expected_result")
    if expectation is not None and result["verdict"] in {"PASS", "CONFIRMED_MISMATCH"}:
        matches = all(canonical(result["observation"][sdk]) == canonical(expectation)
                      for sdk in ("python", "node"))
        if not matches:
            for _ in range(2):
                repeated = evaluate(scenario)
                if repeated.get("signature") != result.get("signature") or repeated["verdict"] != result["verdict"]:
                    return {**result, "contract_verdict": "INCONCLUSIVE"}, 2
        result["contract_verdict"] = "PASS" if matches else "VIOLATION"
        return result, 0 if matches else 1
    if result["verdict"] == "PASS":
        if recorded.get("verdict") != "PASS" or (ci and not result.get("relations")):
            return {**result, "replay": "NO_ASSERTION_ESTABLISHED"}, 2
        return result, 0
    if result["verdict"] == "METAMORPHIC_VIOLATION":
        return result, 1
    if not ci and result["verdict"] == "INJECTED_FAULT" and reproduced:
        return result, 0
    return result, 2


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def capture(url, feature, identity, *, server_key=None, compose_sandbox=False):
    import os
    address = urlsplit(url)
    hosts = {"localhost", "127.0.0.1", "::1"} | ({"flagsmith"} if compose_sandbox else set())
    if address.scheme != "http" or address.hostname not in hosts:
        raise ValueError("Snapshot capture requires a local HTTP server")
    if address.username or address.password or address.query or address.fragment or address.path not in ("/api/v1", "/api/v1/"):
        raise ValueError("Use the local /api/v1/ base URL")
    request = Request(url.rstrip("/") + "/environment-document/",
                      headers={"X-Environment-Key": server_key or os.environ["FLAGSMITH_SERVER_KEY"]})
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=8) as response:
        if response.headers.get("Link"):
            raise ValueError("Pagination is unsupported")
        payload = response.read(512_001)
        if len(payload) > 512_000:
            raise ValueError("Environment document is larger than the limit")
        doc = json.loads(payload)
    scenario = {"schema": 1, "generator": 1, "origin": "local-captured", "family": "baseline",
                "document": doc, "feature": feature, "identity": identity, "traits": {}, "injected": False}
    try:
        validate(scenario)
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("Incomplete or unsupported environment document") from error
    return scenario


def main():
    parser = argparse.ArgumentParser(prog="hydra")
    commands = parser.add_subparsers(dest="command", required=True)
    fuzz = commands.add_parser("fuzz")
    fuzz.add_argument("--seed", type=int, default=2718)
    fuzz.add_argument("--cases", type=int, choices=range(1, 101), default=6, metavar="1-100")
    fuzz.add_argument("--inject", action="store_true")
    fuzz.add_argument("--family", action="append", choices=FAMILIES)
    fuzz.add_argument("--output", type=Path)
    fuzz.add_argument("--min-evaluated", type=int, metavar="N")
    fuzz.add_argument("--strategy", choices=[*STRATEGIES, "flagsmith"], default="uniform",
                      help="Scenario generator; 'flagsmith' lets the HYDRA control-plane experiment choose")
    cohort_gate = commands.add_parser("cohort-gate", help="Will an SDK upgrade reshuffle a running experiment?")
    cohort_gate.add_argument("fixture", type=Path)
    cohort_gate.add_argument("--baseline", metavar="SDK", help="python, 8.1.0, 8.1.1, current, or any release as node@X.Y.Z / python@X.Y.Z")
    cohort_gate.add_argument("--candidate", metavar="SDK", help="python, 8.1.0, 8.1.1, current, or any release as node@X.Y.Z / python@X.Y.Z")
    cohort_gate.add_argument("--summary", action="store_true")
    cohort_gate.add_argument("--policy-from-flagsmith", action="store_true",
                             help="Read the gate policy from the hydra_gate_policy remote config")
    cohort_gate.add_argument("--cohort-identities", type=int, metavar="10-5000")
    cohort_gate.add_argument("--max-moved-identities", type=int, metavar="N")
    cohort_gate.add_argument("--report", type=Path, help="Also write the full JSON report to this path")
    cohort_gate.add_argument("--markdown", type=Path, help="Append a Markdown report (e.g. $GITHUB_STEP_SUMMARY)")
    cohort_gate.add_argument("--identities", type=Path, metavar="JSON",
                             help="Real identities instead of the synthetic cohort: a JSON list of identifiers or of "
                                  "{identifier, traits, variant} objects (variant = what the user was actually served)")
    cohort_gate.add_argument("--suggest", action="store_true",
                             help="When the change is unsafe, find the nearest newer release that passes")
    cohort_matrix = commands.add_parser("cohort-matrix", help="Gate every official SDK release against one experiment")
    cohort_matrix.add_argument("fixture", type=Path)
    cohort_matrix.add_argument("--releases", nargs="+", metavar="SDK@X.Y.Z", help="Default: every Node 5.x-9.x and Python 3.x-6.x release")
    cohort_matrix.add_argument("--reference", default="python")
    cohort_matrix.add_argument("--cohort-identities", type=int, default=200)
    cohort_matrix.add_argument("--report", type=Path)
    cohort_matrix.add_argument("--markdown", type=Path)
    sdk_release = commands.add_parser("sdk-release", help="Print the Flagsmith SDK release pinned in a manifest")
    sdk_release.add_argument("manifest", type=Path, help="package.json or requirements.txt")
    cohort_capture = commands.add_parser(
        "cohort-capture", help="Freeze a running Flagsmith experiment as a CI fixture",
        description="Without --api-url, captures HYDRA's own control-plane experiment. With --api-url and "
                    "--feature, captures any Flagsmith environment (self-hosted or cloud) using the server-side "
                    "key from the environment variable named by --server-key-env.")
    cohort_capture.add_argument("output", type=Path)
    cohort_capture.add_argument("--api-url", help="Flagsmith API base, e.g. https://flags.example.com/api/v1/")
    cohort_capture.add_argument("--feature", help="Feature that has a running experiment")
    cohort_capture.add_argument("--server-key-env", default="FLAGSMITH_SERVER_KEY",
                                help="Environment variable holding the server-side key (never pass keys as arguments)")
    experiment = commands.add_parser("experiment", help="HYDRA's own Flagsmith experiment")
    experiment.add_argument("action", choices=["status", "trial", "refresh", "ship"])
    experiment.add_argument("--campaigns", type=int, default=120)
    experiment.add_argument("--cases", type=int, default=3)
    experiment.add_argument("--variant", choices=["control", "boundary_biased"])
    experiment.add_argument("--approve", action="store_true", help="Required to change Flagsmith when shipping")
    commands.add_parser("flags", help="Show HYDRA's control-plane flags as Flagsmith serves them")
    play = commands.add_parser("replay")
    play.add_argument("fixture", type=Path)
    play.add_argument("--ci", action="store_true")
    play.add_argument("--check-proposal", action="store_true")
    export = commands.add_parser("export-spec")
    export.add_argument("fixture", type=Path)
    export.add_argument("--format", choices=["gherkin"], default="gherkin")
    export.add_argument("--regression-output", type=Path)
    upgrade = commands.add_parser("upgrade-node")
    upgrade.add_argument("fixture", type=Path)
    upgrade.add_argument("--baseline", choices=["8.1.0", "8.1.1", "current"], default="8.1.0")
    upgrade.add_argument("--candidate", choices=["8.1.0", "8.1.1", "current"], default="8.1.1")
    upgrade.add_argument("--summary", action="store_true", help="Print the two SDK outcomes and gate decision")
    discovery = commands.add_parser("discover-node")
    discovery.add_argument("--seed", type=int, default=7)
    discovery.add_argument("--output", type=Path)
    historical = commands.add_parser("check-node-history")
    historical.add_argument("fixture", type=Path)
    historical.add_argument("--slot", choices=["8.1.0", "8.1.1"], required=True)
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--full", action="store_true")
    local = commands.add_parser("capture")
    local.add_argument("url")
    local.add_argument("feature")
    local.add_argument("identity")
    commands.add_parser("serve")
    args = parser.parse_args()
    try:
        if args.command == "serve":
            from workbench import serve
            return serve()
        if args.command == "fuzz":
            minimum = args.cases if args.min_evaluated is None else args.min_evaluated
            if not 1 <= minimum <= args.cases:
                parser.error("--min-evaluated must be between 1 and --cases")
            coverage = CampaignCoverage(args.cases)
            verdicts = set()

            def write_evidence(scenario, report):
                if scenario is None:
                    return
                verdicts.add(report["verdict"])
                print(json.dumps(report))
                if args.output:
                    args.output.mkdir(parents=True, exist_ok=True)
                    (args.output / f"case-{scenario['index']}.json").write_bytes(
                        canonical(bundle(scenario, report)))

            strategy, source = args.strategy, "command line"
            if strategy == "flagsmith":
                from controlplane import ControlPlane
                strategy, variant, source = ControlPlane().strategy_for(f"cli-campaign-{args.seed}", {"runner": "cli"})
            outcome = run_campaign(args.seed, args.cases, args.inject, args.family or DEFAULT_FAMILIES,
                                   coverage, write_evidence, strategy=strategy)
            gate = outcome["evaluated"] >= minimum
            print(json.dumps({"coverage": outcome, "minimum_evaluated": minimum, "coverage_gate_passed": gate,
                              "strategy": strategy, "strategy_source": source}))
            if outcome["state"] == "failed":
                return 2
            if not gate or "METAMORPHIC_VIOLATION" in verdicts:
                return 1
            return 2 if verdicts - {"PASS", "INJECTED_FAULT"} else 0
        if args.command in {"replay", "export-spec"}:
            fixture = json.loads(args.fixture.read_bytes())
            if args.command == "export-spec":
                proposal = spec_proposal(fixture)
                if args.regression_output:
                    candidate = contract_candidate(fixture, proposal)
                    with args.regression_output.open("x", encoding="utf-8") as output:
                        json.dump(candidate, output, indent=2)
                print(json.dumps(proposal))
                return 0
            result, code = replay(fixture, args.ci, args.check_proposal)
            print(json.dumps(result))
            return code
        if args.command == "discover-node":
            from discovery import discover
            result = discover(args.seed)
            if args.output:
                with args.output.open("x", encoding="utf-8") as output:
                    json.dump(result, output, indent=2)
            else:
                print(json.dumps(result))
            return 0 if result["reduction"] and result["reduction"]["verified"] else 2
        if args.command == "check-node-history":
            from discovery import check
            result, code = check(json.loads(args.fixture.read_bytes()), args.slot)
            print(json.dumps(result))
            return code
        if args.command == "upgrade-node":
            from discovery import compare_export
            from upgrade import comparison_summary
            report, code = compare_export(json.loads(args.fixture.read_bytes()), args.baseline, args.candidate)
            print(comparison_summary(report, code) if args.summary else json.dumps(report))
            return code
        if args.command == "cohort-gate":
            from cohort import gate, gate_markdown, gate_summary
            policy = {}
            if args.policy_from_flagsmith:
                from controlplane import ControlPlane
                policy, _ = ControlPlane().policy()
            if args.cohort_identities is not None:
                policy = {**policy, "cohort_identities": args.cohort_identities}
            if args.max_moved_identities is not None:
                policy = {**policy, "max_moved_identities": args.max_moved_identities}
            try:
                fixture = json.loads(args.fixture.read_bytes())
            except (OSError, ValueError):
                fixture = {}
            real = None
            if args.identities:
                try:
                    real = json.loads(args.identities.read_bytes())
                except (OSError, ValueError):
                    real = []
            report, code = gate(fixture, args.baseline, args.candidate, policy or None, identities=real)
            if code == 1 and args.suggest:
                from cohort import nearest_safe_release
                report["suggestion"] = nearest_safe_release(fixture, report["baseline_slot"], report["candidate_slot"])
            if args.report:
                args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
            if args.markdown:
                with args.markdown.open("a", encoding="utf-8") as output:
                    output.write(gate_markdown(report, code) + "\n")
            print(gate_summary(report, code) if args.summary else json.dumps(report))
            return code
        if args.command == "sdk-release":
            from cohort import release_from_manifest
            release = release_from_manifest(args.manifest.read_text(encoding="utf-8"), args.manifest.name)
            if not release:
                print("No pinned Flagsmith SDK release found", file=sys.stderr)
                return 2
            print(release)
            return 0
        if args.command == "cohort-matrix":
            from cohort import DEFAULT_RELEASES, matrix, matrix_markdown
            def show(row):
                print(f"{row['release']:>16}  {row['classification']}", file=sys.stderr, flush=True)
            result = matrix(json.loads(args.fixture.read_bytes()), tuple(args.releases or DEFAULT_RELEASES),
                            args.reference, args.cohort_identities, show)
            if args.report:
                args.report.write_text(json.dumps(result, indent=2), encoding="utf-8")
            markdown = matrix_markdown(result)
            if args.markdown:
                with args.markdown.open("a", encoding="utf-8") as output:
                    output.write(markdown + "\n")
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            print(markdown)
            return 0
        if args.command == "cohort-capture" and args.api_url:
            from cohort import fixture_from_document
            from controlplane import AdminAPI
            key = os.environ.get(args.server_key_env, "")
            if not args.feature or not key.startswith("ser."):
                print(f"cohort-capture needs --feature and a server-side key (ser.…) in ${args.server_key_env}",
                      file=sys.stderr)
                return 2
            document = AdminAPI(args.api_url).call("GET", "/environment-document/", environment_key=key)
            fixture = fixture_from_document(document, args.feature, "live-flagsmith-experiment",
                                            live_snapshot=digest(document))
            from cohort import experiment_rollouts
            rollouts = experiment_rollouts(document, args.feature)
            with args.output.open("x", encoding="utf-8") as output:
                json.dump(fixture, output, indent=2)
            print(json.dumps({"fixture": str(args.output), "feature": args.feature,
                              "running_experiments": len(rollouts), "live_snapshot": fixture["live_snapshot"]}))
            return 0 if len(rollouts) == 1 else 2
        if args.command in {"cohort-capture", "experiment", "flags"}:
            from controlplane import STRATEGY_FLAG, ControlPlane, decide, run_trial
            plane = ControlPlane()
            if plane.config is None:
                raise ValueError("Provision the control plane first: python controlplane.py")
            if args.command == "flags":
                print(json.dumps(plane.flags(), indent=2))
                return 0
            if args.command == "cohort-capture":
                from cohort import fixture_from_document
                document = plane.environment_document()
                policy, _ = plane.policy()
                fixture = fixture_from_document(document, STRATEGY_FLAG, "live-self-hosted-experiment", policy,
                                                live_snapshot=digest(document))
                with args.output.open("x", encoding="utf-8") as output:
                    json.dump(fixture, output, indent=2)
                print(json.dumps({"fixture": str(args.output), "live_snapshot": fixture["live_snapshot"]}))
                return 0
            if args.action == "trial":
                result = run_trial(plane, args.campaigns, args.cases)
                print(json.dumps({k: v for k, v in result.items() if k != "rows"}))
                return 0
            if args.action == "refresh":
                print(json.dumps(plane.refresh()))
                return 0
            if args.action == "ship":
                if not args.variant or not args.approve:
                    print("Shipping changes Flagsmith. Pass --variant and --approve after reviewing "
                          "python hydra.py experiment status.", file=sys.stderr)
                    return 2
                print(json.dumps(plane.ship(args.variant)))
                return 0
            decision = decide(plane.experiment())
            print(json.dumps(decision, indent=2))
            return {"SHIP_VARIATION": 0, "KEEP_CONTROL": 0, "HOLD_GUARDRAIL_BREACHED": 1}.get(decision["recommendation"], 2)
        if args.command == "capture":
            result = evaluate(capture(args.url, args.feature, args.identity))
            print(json.dumps({"verdict": result["verdict"], "versions": result.get("versions"),
                              "snapshot": result.get("observation", {}).get("python_snapshot")}))
            return 0 if result["verdict"] == "PASS" else 2
        if args.full:
            return subprocess.call([sys.executable, "-m", "unittest", "-v"], cwd=ROOT)
        scenario = next(generate(2718, 1))
        result = evaluate(scenario)
        print(json.dumps(result))
        return 0 if result["verdict"] == "PASS" else 2
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        print(json.dumps({"verdict": "INFRA_ERROR", "type": type(error).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
