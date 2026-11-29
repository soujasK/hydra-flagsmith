"""Generate and minimize bounded, issue-inspired Node conformance cases."""
import copy
from itertools import product
import random
from uuid import UUID

from hydra import baseline, canonical, digest
from upgrade import compare

BASIS = "https://github.com/Flagsmith/flagsmith-nodejs-client/pull/279"
ISSUE = "https://github.com/Flagsmith/flagsmith-nodejs-client/issues/273"
TARGET = "generated_checkout"
STRATEGY = "issue-inspired-multivariate-identity-priority-v1"


def option(index, weight, numeric):
    result = {"percentage_allocation": weight, "multivariate_feature_option": {"value": f"cohort-{index}"},
              "mv_fs_value_uuid": str(UUID(int=(1 << 100) + index))}
    if numeric:
        result["id"] = index
    return result


def historical_cases(seed):
    rng = random.Random(seed)
    dimensions = list(product(("uuid", "numeric"), (False, True), ((100, 0, 0), (25, 75))))
    rng.shuffle(dimensions)
    for index, (priority, matches, weights) in enumerate(dimensions):
        document = baseline()
        feature = {"id": 707, "name": TARGET, "type": "MULTIVARIATE"}
        default = {"feature": feature, "enabled": False, "feature_state_value": "default",
                   "feature_segment": None, "featurestate_uuid": str(UUID(int=(1 << 100) + 100)),
                   "multivariate_feature_state_values": [option(40, 100, True)]}
        document["feature_states"].append(default)
        identity = f"checkout-reviewer-{rng.randrange(100000)}"
        override = {**default, "enabled": True, "feature_state_value": "control",
                    "featurestate_uuid": str(UUID(int=(1 << 100) + 101)),
                    "multivariate_feature_state_values": [option(i, weight, priority == "numeric")
                                                          for i, weight in enumerate(weights, 1)]}
        document["identity_overrides"] = [{
            "identifier": identity if matches else "unmatched-reviewer",
            "identity_uuid": str(UUID(int=(1 << 100) + 102)),
            "environment_api_key": "hydra_fixture", "identity_features": [override],
        }]
        scenario = {"document": document, "feature": TARGET, "identity": identity,
                    "traits": {"irrelevant": f"fixture-{rng.randrange(1000)}"}}
        yield fixture(scenario, {"strategy": STRATEGY, "seed": seed, "index": index,
                                "priority": priority, "identity_matches": matches, "weights": weights})


def fixture(scenario, provenance):
    reviewed = None
    override = matching_override(scenario)
    if override is not None:
        values = [option["multivariate_feature_option"]["value"]
                  for option in override["multivariate_feature_state_values"]
                  if option["percentage_allocation"] > 0]
        reviewed = {"enabled": True, "allowed_values": values, "basis": BASIS}
    return {"schema": 1, "scenario": scenario, "scenario_hash": digest(scenario),
            "reviewed": reviewed, "provenance": provenance}


def matching_override(scenario):
    document = scenario["document"]
    features = [state["feature"] for state in document["feature_states"]]
    if len({feature["id"] for feature in features}) != len(features):
        return None
    target = [feature for feature in features if feature["name"] == scenario["feature"]]
    if len(target) != 1 or target[0]["type"] != "MULTIVARIATE":
        return None
    if document.get("segment_overrides") or any(
        item["feature"] == target[0] for segment in document["project"]["segments"]
        for item in segment["feature_states"]
    ):
        return None
    records = [record for record in document["identity_overrides"]
               if record["identifier"] == scenario["identity"]]
    if len(records) != 1:
        return None
    record = records[0]
    flags = record["identity_features"]
    if (record["environment_api_key"] != document["api_key"] or len(flags) != 1
            or flags[0]["feature"] != target[0] or flags[0]["enabled"] is not True):
        return None
    variants = flags[0]["multivariate_feature_state_values"]
    if (not variants or any(type(row["percentage_allocation"]) is not int or row["percentage_allocation"] < 0 for row in variants)
            or sum(row["percentage_allocation"] for row in variants) != 100
            or len({row["mv_fs_value_uuid"] for row in variants}) != len(variants)):
        return None
    return flags[0]


def historical_signature(specimen, report):
    try:
        override = matching_override(specimen["scenario"])
        expected = fixture(specimen["scenario"], {})["reviewed"]
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if (override is None or not all("id" not in item for item in override["multivariate_feature_state_values"])
            or expected != specimen.get("reviewed") or report.get("candidate_contract") != "PASS"):
        return None
    before, after = report.get("baseline", {}), report.get("candidate", {})
    attempts = report.get("attempts", {})
    if ((before.get("version"), after.get("version")) != ("8.1.0", "8.1.1")
            or before.get("status") != "EXECUTION_FAILURE" or before.get("reason") != "BIGINT_SERIALIZATION"
            or after.get("status") != "EVALUATED" or report.get("scenario_hash") != specimen["scenario_hash"]
            or report.get("snapshot") != digest(specimen["scenario"]["document"])
            or before.get("snapshot") != report.get("snapshot") or after.get("snapshot") != report.get("snapshot")
            or before.get("mode") != "offline" or after.get("mode") != "offline"
            or attempts.get("baseline") != [before, before] or attempts.get("candidate") != [after, after]):
        return None
    return digest(["node-8.1.0", "offline", "BIGINT_SERIALIZATION", specimen["scenario"]["feature"],
                   specimen["scenario"]["identity"], expected, after["output"]])


def complexity(scenario):
    document = scenario["document"]
    segments = document["project"]["segments"]
    def rules(items):
        return sum(1 + rules(rule["rules"]) for rule in items)
    return {"flags": len(document["feature_states"]), "segments": len(segments),
            "rules": sum(rules(segment["rules"]) for segment in segments),
            "traits": len(scenario["traits"]), "identity_overrides": len(document["identity_overrides"]),
            "override_variants": sum(len(flag["multivariate_feature_state_values"])
                                     for row in document["identity_overrides"] for flag in row["identity_features"]),
            "canonical_bytes": len(canonical(scenario))}


def reduction_candidates(scenario):
    document = scenario["document"]
    for key in sorted(scenario["traits"]):
        yield ["traits", key]
    for index in reversed(range(len(document["project"]["segments"]))):
        yield ["document", "project", "segments", index]
    for index in reversed(range(len(document["feature_states"]))):
        if document["feature_states"][index]["feature"]["name"] != scenario["feature"]:
            yield ["document", "feature_states", index]
    rows = document["identity_overrides"]
    for i, override in enumerate(rows):
        if override["identifier"] != scenario["identity"]:
            continue
        for j, flag in enumerate(override["identity_features"]):
            for k in reversed(range(len(flag["multivariate_feature_state_values"]))):
                if flag["multivariate_feature_state_values"][k]["percentage_allocation"] == 0:
                    yield ["document", "identity_overrides", i, "identity_features", j,
                           "multivariate_feature_state_values", k]


def minimize_historical(original, original_report):
    target = historical_signature(original, original_report)
    if target is None:
        raise ValueError("No verified historical failure to minimize")
    current = original
    history = []
    for path in reduction_candidates(original["scenario"]):
        scenario = copy.deepcopy(current["scenario"])
        container = scenario
        for key in path[:-1]:
            container = container[key]
        removed = container.pop(path[-1])
        candidate = fixture(scenario, current["provenance"])
        report, _ = compare(candidate)
        signature = historical_signature(candidate, report)
        accepted = signature == target
        history.append({"path": path, "removed": removed, "accepted": accepted, "signature": signature,
                        "before": complexity(current["scenario"]), "after": complexity(scenario),
                        "report": report})
        if accepted:
            current = candidate
    replay, _ = compare(current)
    verified = historical_signature(current, replay) == target
    if verified:
        current = {**current, "historical_predicate": {"issue": ISSUE, "signature": target}}
    return {"verified": verified, "fixture": current, "history": history, "replay": replay, "signature": target,
            "before": complexity(original["scenario"]), "after": complexity(current["scenario"])}


def discover(seed):
    rows = []
    for specimen in historical_cases(seed):
        report, _ = compare(specimen)
        signature = historical_signature(specimen, report)
        rows.append({"fixture": specimen, "report": report, "historical_signature": signature})
    hits = [row for row in rows if row["historical_signature"]]
    # Prefer the case that gives the reducer additional zero-weight choices to remove.
    witness = max(hits, key=lambda row: complexity(row["fixture"]["scenario"])["override_variants"], default=None)
    reduction = minimize_historical(witness["fixture"], witness["report"]) if witness else None
    return {"seed": seed, "strategy": STRATEGY, "tested": len(rows), "matches": len(hits), "cases": rows,
            "selected": witness, "reduction": reduction}


def compare_export(specimen, baseline, candidate):
    """Compare released SDKs and recognize a reviewed historical witness on fresh evidence."""
    report, code = compare(specimen, baseline, candidate)
    if isinstance(specimen, dict) and specimen.get("historical_predicate"):
        signature = historical_signature(specimen, report)
        if signature and specimen["historical_predicate"] == {"issue": ISSUE, "signature": signature}:
            return {**report, "classification": "DOCUMENTED_FIX", "exit_code": 0,
                    "reason": "repeatable_historical_error_and_passing_candidate_contract",
                    "historical_issue": ISSUE}, 0
    return report, code


def check(specimen, slot):
    report, _ = compare(specimen)
    predicate = specimen.get("historical_predicate", {})
    signature = historical_signature(specimen, report)
    if not signature or predicate != {"issue": ISSUE, "signature": signature}:
        return {"verdict": "INCONCLUSIVE", "report": report}, 2
    verdict, code = ("HISTORICAL_CONTRACT_FAILURE", 1) if slot == "8.1.0" else ("PASS", 0)
    return {"verdict": verdict, "signature": signature, "report": report,
            "evaluated_release": slot}, code
