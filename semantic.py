"""Semantic evidence derived from cases the SDKs actually evaluated."""
from collections import Counter

from hydra import counts_as_evaluated, digest

CATALOG = {
    "single-segment-string-equality": "One segment and a string trait in an equality condition",
    "single-segment-typed-boundary": "One segment and a missing, boolean or numeric trait",
    "multi-condition-rule": "Multiple conditions or operators in a segment rule",
    "competing-distinct-priorities": "Multiple matching segment overrides with distinct priorities",
}
UNSUPPORTED = {
    "identity_override_generation": "The standard campaign does not generate identity overrides. The Node upgrade gate has a bounded historical generator.",
    "multivariate_generation": "The standard campaign generates standard flags. The Node upgrade gate exercises multivariate identity overrides.",
    "non_equality_generation": "The current generator only produces equality conditions.",
    "remote_evaluation": "Campaigns use offline evaluation.",
}


def describe(scenario):
    environment = scenario["document"]
    traits = scenario["traits"]
    segments = environment["project"]["segments"]
    conditions, depth = [], 0

    def visit(rules, level):
        nonlocal depth
        for rule in rules:
            depth = max(depth, level)
            conditions.extend(rule["conditions"])
            visit(rule["rules"], level + 1)

    for segment in segments:
        visit(segment["rules"], 1)
    types = {
        str: "string", bool: "boolean", int: "integer", float: "number", type(None): "null",
    }
    trait_types = sorted({types.get(type(traits[cond["property_"]]), "other")
                          if cond["property_"] in traits else "missing" for cond in conditions})
    segment_overrides = [item for segment in segments for item in segment["feature_states"]]
    priorities = [item["feature_segment"]["priority"] for item in segment_overrides
                  if item.get("feature_segment") and "priority" in item["feature_segment"]]
    matches = None
    # Infer matches only for the generator's two-segment precedence family with exact string input.
    if scenario["family"] == "segment-precedence" and len(segments) == 2 and len(conditions) == 2:
        if all(cond["operator"] == "EQUAL" and type(traits.get(cond["property_"])) is str
               and traits[cond["property_"]] == cond["value"] for cond in conditions):
            matches = 2
    if matches == 2 and len(set(priorities)) == 2:
        pattern = "competing-distinct-priorities"
    elif len(conditions) > 1:
        pattern = "multi-condition-rule"
    elif len(conditions) == 1 and trait_types == ["string"]:
        pattern = "single-segment-string-equality"
    elif len(conditions) == 1 and trait_types and trait_types[0] in {"missing", "boolean", "integer", "number", "null"}:
        pattern = "single-segment-typed-boundary"
    else:
        pattern = "uncatalogued"
    return {
        "pattern": pattern, "trait_types": trait_types,
        "operators": sorted({cond["operator"] for cond in conditions}),
        "logical_depth": depth, "conditions": len(conditions),
        "segments": len(segments), "matching_segments_inferred": matches,
        "priorities": sorted(priorities),
        "override_type": ("identity" if environment.get("identity_overrides")
                          else "segment" if segment_overrides else "environment"),
        "multivariate": any(row["feature"]["type"] == "MULTIVARIATE" for row in environment["feature_states"]),
        "mode": "offline",
    }


def summarize(records):
    patterns = Counter()
    combinations = {}
    for record in records:
        if not counts_as_evaluated(record["report"]):
            continue
        description = describe(record["scenario"])
        key = digest(description)
        combination = combinations.setdefault(key, {**description, "evaluations": 0})
        combination["evaluations"] += 1
        patterns[description["pattern"]] += 1
    return {
        "scope": "Pinned sdk-spec local identity flags, matching and fallback segment scenarios.",
        "catalog": [{"pattern": key, "description": description, "evaluations": patterns[key],
                     "basis": "known_spec_pattern" if key == "single-segment-string-equality" else "generated_combination"}
                    for key, description in CATALOG.items()],
        "combinations": list(combinations.values()),
        "unsupported": UNSUPPORTED,
    }
