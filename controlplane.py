"""Self-hosted Flagsmith as HYDRA's own control plane.

HYDRA keeps its own configuration in a separate Flagsmith project ("HYDRA control plane"):

* ``hydra_gate_policy``         remote config (JSON) for the experiment safety gate and release defaults
* ``hydra_cohort_gate``         a boolean released to the ``experiment-owners`` segment only
* ``hydra_generator_strategy``  a multivariate flag under a running Flagsmith Experiment that chooses the
                                scenario generator each campaign uses

The workbench reads these flags through the official Python SDK in local evaluation mode, records
experiment exposures with ``get_experiment_flag`` and sends conversion events with ``track_event``.
The experiment's statistics come from Flagsmith's own results API.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from hydra import ROOT, STRATEGIES, NoRedirect, digest, evaluate, generate
from cohort import DEFAULT_POLICY

CONFIG = Path(os.environ.get("HYDRA_CONTROL_PLANE_FILE", ROOT / ".hydra-local/control-plane.json"))
API_URL = os.environ.get("HYDRA_SANDBOX_URL", "http://127.0.0.1:8000/api/v1/")
STRATEGY_FLAG = "hydra_generator_strategy"
POLICY_FLAG = "hydra_gate_policy"
COHORT_FLAG = "hydra_cohort_gate"
WORKBENCH_IDENTITY = "hydra-workbench"
WORKBENCH_TRAITS = {"role": "experiment-owner", "surface": "workbench"}
PRIMARY_EVENT = "override_branch_reached"
GUARDRAIL_EVENT = "default_branch_reached"
DEFAULTS = {POLICY_FLAG: (True, json.dumps(DEFAULT_POLICY)), COHORT_FLAG: (True, None),
            STRATEGY_FLAG: (True, "uniform")}


class AdminAPI:
    """Minimal Flagsmith Admin API client for loopback self-hosted instances."""

    def __init__(self, base, token=None):
        self.base = base.rstrip("/")
        self.token = token
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def call(self, method, route, body=None, environment_key=None):
        headers = {"Content-Type": "application/json"}
        if environment_key:
            headers["X-Environment-Key"] = environment_key
        elif self.token:
            headers["Authorization"] = f"Token {self.token}"
        data = None if body is None else json.dumps(body).encode()
        with self.opener.open(Request(self.base + route, data, headers, method=method), timeout=15) as response:
            payload = response.read()
            return json.loads(payload) if payload else None


def provision(base=API_URL, output=CONFIG):
    """Create the HYDRA control-plane project, its flags, segment, metrics and running experiment."""
    api = AdminAPI(base)
    suffix = uuid4().hex[:10]
    password = uuid4().hex + "Aa1!"
    email = f"hydra-control-{suffix}@example.com"
    api.token = api.call("POST", "/auth/users/", {
        "email": email, "password": password, "re_password": password,
        "first_name": "HYDRA", "last_name": "Control plane"})["key"]
    org = api.call("POST", "/organisations/", {"name": f"HYDRA control plane {suffix}"})
    project = api.call("POST", "/projects/", {"name": "HYDRA control plane", "organisation": org["id"]})
    p = project["id"]
    environment = api.call("POST", "/environments/", {"name": "Workbench", "project": p})
    key = environment["api_key"]
    server_key = api.call("POST", f"/environments/{key}/api-keys/", {"name": "HYDRA local evaluation"})["key"]
    tag = api.call("POST", f"/projects/{p}/tags/", {"label": "hydra-control-plane", "color": "#2f6f4e", "project": p})

    def feature(name, description, **extra):
        return api.call("POST", f"/projects/{p}/features/", {
            "name": name, "description": description, "tags": [tag["id"]], **extra})

    policy = feature(POLICY_FLAG, "Remote config for HYDRA's experiment safety gate. Edit the JSON to change "
                     "cohort size, the baseline and candidate SDK releases, and the failure thresholds.",
                     default_enabled=True, initial_value=json.dumps(DEFAULT_POLICY, indent=1))
    gate = feature(COHORT_FLAG, "Progressive delivery of HYDRA's experiment safety gate. Off by default and "
                   "served to the experiment-owners segment.", default_enabled=False)
    owners = api.call("POST", f"/projects/{p}/segments/", {
        "name": "experiment-owners", "project": p,
        "rules": [{"type": "ALL", "conditions": [], "rules": [{
            "type": "ANY", "rules": [],
            "conditions": [{"property": "role", "operator": "EQUAL", "value": "experiment-owner"}]}]}]})
    api.call("POST", f"/environments/{key}/features/{gate['id']}/create-segment-override/", {
        "enabled": True, "feature_state_value": {"type": "unicode", "string_value": ""},
        "feature_segment": {"segment": owners["id"]}})
    strategy = feature(STRATEGY_FLAG, "Scenario generator used by each HYDRA campaign. Under experiment: "
                       "does boundary-biased generation reach segment overrides more often?",
                       type="MULTIVARIATE", default_enabled=True, initial_value="uniform")
    option = api.call("POST", f"/projects/{p}/features/{strategy['id']}/mv-options/", {
        "feature": strategy["id"], "type": "unicode", "string_value": "boundary-biased",
        "default_percentage_allocation": 0, "key": "boundary_biased"})
    warehouse = api.call("POST", f"/environments/{key}/warehouse-connections/",
                         {"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}})
    primary = api.call("POST", f"/environments/{key}/experiment-metrics/", {
        "name": "Override branch reached", "aggregation": "occurrence", "direction": "up",
        "description": "The campaign produced at least one case where both SDKs served the segment override.",
        "definition": {"version": 1, "event": PRIMARY_EVENT}})
    guardrail = api.call("POST", f"/environments/{key}/experiment-metrics/", {
        "name": "Default branch reached", "aggregation": "occurrence", "direction": "up",
        "description": "The campaign still produced at least one case that fell through to the environment default.",
        "definition": {"version": 1, "event": GUARDRAIL_EVENT}})
    experiment = api.call("POST", f"/environments/{key}/experiments/", {
        "feature": strategy["id"], "name": "Boundary-biased scenario generation",
        "hypothesis": "Aiming generated traits at segment rules will increase the share of campaigns that reach "
                      "the segment-override branch without reducing coverage of the default branch.",
        "metrics": [{"metric": primary["id"], "expected_direction": "increase"},
                    {"metric": guardrail["id"], "expected_direction": "not_decrease"}],
        "experiment_rollout": {"enabled": True, "rollout_percentage": 100,
                               "feature_state_value": {"type": "string", "value": "uniform"},
                               "multivariate_feature_state_values": [
                                   {"multivariate_feature_option": option["id"], "percentage_allocation": 50}]}})
    api.call("POST", f"/environments/{key}/experiments/{experiment['id']}/start/", {})
    # Local-only sign-in for the Flagsmith dashboard; the file lives in the ignored .hydra-local directory.
    config = {"schema": 1, "dashboard_email": email, "dashboard_password": password, "environment_key": key, "server_key": server_key, "admin_token": api.token,
              "project_id": p, "environment_id": environment["id"], "experiment_id": experiment["id"],
              "features": {POLICY_FLAG: policy["id"], COHORT_FLAG: gate["id"], STRATEGY_FLAG: strategy["id"]},
              "variant_option_id": option["id"], "segment_id": owners["id"], "warehouse_id": warehouse["id"],
              "metrics": {PRIMARY_EVENT: primary["id"], GUARDRAIL_EVENT: guardrail["id"]}}
    from tempfile import NamedTemporaryFile
    output.parent.mkdir(exist_ok=True, mode=0o700)
    with NamedTemporaryFile("w", dir=output.parent, delete=False) as handle:
        json.dump(config, handle)
    os.replace(handle.name, output)
    return config


def experiment_metadata(flag):
    experiment = getattr(flag, "experiment", None)
    if experiment is None:
        return None
    from dataclasses import asdict, is_dataclass
    return asdict(experiment) if is_dataclass(experiment) else dict(vars(experiment))


class ControlPlane:
    """Read HYDRA's flags from Flagsmith with local evaluation, and fall back to defaults offline."""

    def __init__(self, config_path=CONFIG, api_url=API_URL):
        self.config_path = Path(config_path)
        self.api_url = api_url.rstrip("/") + "/"
        self.lock = Lock()
        self.sdk = None
        self.error = None

    @property
    def config(self):
        try:
            return json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def admin(self):
        config = self.config
        if not config:
            raise ValueError("The Flagsmith control plane is not provisioned. Run python controlplane.py.")
        return AdminAPI(self.api_url, config["admin_token"]), config

    def client(self):
        with self.lock:
            if self.sdk is not None:
                return self.sdk
            config = self.config
            if not config:
                return None
            from flagsmith import Flagsmith
            from flagsmith.analytics import EventProcessorConfig
            from flagsmith.models import DefaultFlag

            def fallback(name):
                enabled, value = DEFAULTS.get(name, (False, None))
                return DefaultFlag(enabled=enabled, value=value)
            try:
                self.sdk = Flagsmith(
                    environment_key=config["server_key"], api_url=self.api_url,
                    enable_local_evaluation=True, environment_refresh_interval_seconds=5,
                    enable_events=True, default_flag_handler=fallback,
                    event_processor_config=EventProcessorConfig(
                        events_api_url=self.api_url.rsplit("v1/", 1)[0], flush_interval_seconds=2),
                    request_timeout_seconds=5)
                self.error = None
            except Exception as error:  # Flagsmith unreachable: HYDRA keeps working on defaults
                self.error = type(error).__name__
                self.sdk = None
            return self.sdk

    def flags(self, identity=WORKBENCH_IDENTITY, traits=None):
        traits = WORKBENCH_TRAITS if traits is None else traits
        sdk = self.client()
        rows = {}
        if sdk is None:
            for name, (enabled, value) in DEFAULTS.items():
                rows[name] = {"enabled": enabled, "value": value, "variant": None, "source": "built-in default"}
            return {"connected": False, "error": self.error, "identity": identity, "traits": traits, "flags": rows}
        flags = sdk.get_identity_flags(identity, traits)
        for name in (POLICY_FLAG, COHORT_FLAG, STRATEGY_FLAG):
            flag = flags.get_flag(name)
            rows[name] = {"enabled": flag.enabled, "value": flag.value, "variant": getattr(flag, "variant", None),
                          "source": "built-in default" if flag.is_default else "Flagsmith local evaluation",
                          "experiment": experiment_metadata(flag)}
        return {"connected": True, "identity": identity, "traits": traits, "flags": rows}

    def policy(self):
        state = self.flags()
        policy = dict(DEFAULT_POLICY)
        row = state["flags"][POLICY_FLAG]
        if row["enabled"] and row["value"]:
            try:
                loaded = json.loads(row["value"])
                policy.update({k: loaded[k] for k in DEFAULT_POLICY if k in loaded})
            except (TypeError, ValueError):
                return policy, "invalid remote config ignored"
        return policy, row["source"]

    def strategy_for(self, identity, traits=None):
        """Resolve the campaign's generator and record an experiment exposure in Flagsmith."""
        sdk = self.client()
        if sdk is None:
            return "uniform", None, "built-in default"
        flag = sdk.get_experiment_flag(STRATEGY_FLAG, identity, traits)
        value = flag.value if flag.value in STRATEGIES else "uniform"
        return value, getattr(flag, "variant", None), "Flagsmith experiment" if getattr(flag, "experiment", None) else "Flagsmith flag"

    def track(self, event, identity, value=None, metadata=None):
        sdk = self.client()
        if sdk is not None:
            sdk.track_event(event, identifier=identity, value=value, metadata=metadata)

    def flush(self):
        if self.sdk is not None:
            self.sdk.flush_events()

    def environment_document(self):
        config = self.config
        if not config:
            raise ValueError("The Flagsmith control plane is not provisioned.")
        api = AdminAPI(self.api_url)
        return api.call("GET", "/environment-document/", environment_key=config["server_key"])

    def experiment(self):
        api, config = self.admin()
        base = f"/environments/{config['environment_key']}/experiments/{config['experiment_id']}"
        record = api.call("GET", base + "/")
        results = api.call("GET", base + "/results/")
        exposures = api.call("GET", base + "/exposures/")
        return {"experiment": record, "results": results.get("results"), "exposures": exposures.get("exposures"),
                "dashboard": f"/project/{config['project_id']}/environment/{config['environment_key']}/experiments"}

    def refresh(self):
        api, config = self.admin()
        base = f"/environments/{config['environment_key']}/experiments/{config['experiment_id']}"
        outcome = {}
        for part in ("results", "exposures"):
            try:
                api.call("POST", f"{base}/{part}/refresh/", {})
                outcome[part] = "requested"
            except HTTPError as error:
                outcome[part] = "throttled" if error.code == 429 else f"HTTP {error.code}"
        return outcome

    def ship(self, variant_key):
        """Ship the chosen variation with the same flag: rollout 100%, environment default, then complete."""
        api, config = self.admin()
        key, experiment = config["environment_key"], config["experiment_id"]
        winner = variant_key == "boundary_biased"
        option = config["variant_option_id"]
        api.call("PATCH", f"/environments/{key}/experiments/{experiment}/rollout/", {
            "enabled": True, "rollout_percentage": 100,
            "feature_state_value": {"type": "string", "value": "uniform"},
            "multivariate_feature_state_values": [
                {"multivariate_feature_option": option, "percentage_allocation": 100 if winner else 0}]})
        states = api.call("GET", f"/environments/{key}/featurestates/?feature={config['features'][STRATEGY_FLAG]}")
        state = next(row for row in states["results"] if row["feature_segment"] is None and row["identity"] is None)
        api.call("PUT", f"/features/featurestates/{state['id']}/", {
            "enabled": True, "feature": state["feature"], "environment": state["environment"],
            "feature_state_value": {"type": "unicode", "string_value": "uniform"},
            "multivariate_feature_state_values": [
                {**({"id": row["id"]} if "id" in row else {}), "multivariate_feature_option": option,
                 "percentage_allocation": 100 if winner else 0}
                for row in state["multivariate_feature_state_values"]] or [
                {"multivariate_feature_option": option, "percentage_allocation": 100 if winner else 0}]})
        record = api.call("POST", f"/environments/{key}/experiments/{experiment}/complete/", {})
        return {"shipped": variant_key, "status": record["status"], "serves": "boundary-biased" if winner else "uniform"}


MIN_IDENTITIES = 50


def decide(experiment):
    """Turn Flagsmith's Bayesian results into a ship, hold or keep-control recommendation."""
    record, results = experiment.get("experiment") or {}, experiment.get("results") or {}
    payload = results.get("payload") or {}
    attached = {row["metric"]: row for row in record.get("metrics", [])}
    rows = []
    for metric in payload.get("metrics", []):
        meta = attached.get(metric["metric_id"], {})
        variants = metric.get("variants", {})
        for key, inference in (metric.get("inference") or {}).items():
            control, variant = variants.get("control", {}), variants.get(key, {})
            ci_low, ci_high = inference.get("ci_low"), inference.get("ci_high")
            direction = meta.get("expected_direction", "increase")
            if min(control.get("n", 0), variant.get("n", 0)) < MIN_IDENTITIES:
                verdict = "collecting_data"
            elif direction == "increase":
                verdict = ("win" if inference["chance_to_win"] >= 0.95 and ci_low > 0
                           else "loss" if inference["chance_to_win"] <= 0.05 and ci_high < 0 else "inconclusive")
            elif direction == "not_decrease":
                verdict = "guardrail_breached" if ci_high < 0 else "guardrail_held"
            elif direction == "not_increase":
                verdict = "guardrail_breached" if ci_low > 0 else "guardrail_held"
            else:
                verdict = "win" if ci_high < 0 else "inconclusive"
            rows.append({"metric_id": metric["metric_id"], "metric": meta.get("metric_name", str(metric["metric_id"])),
                         "expected_direction": direction, "variant": key,
                         "control_rate": control.get("sum", 0) / control["n"] if control.get("n") else None,
                         "variant_rate": variant.get("sum", 0) / variant["n"] if variant.get("n") else None,
                         "control_n": control.get("n", 0), "variant_n": variant.get("n", 0),
                         "lift": inference.get("lift"), "ci_low": ci_low, "ci_high": ci_high,
                         "chance_to_win": inference.get("chance_to_win"), "verdict": verdict})
    primary = [row for row in rows if row["expected_direction"] in ("increase", "decrease")]
    guards = [row for row in rows if row["expected_direction"].startswith("not_")]
    srm = payload.get("srm_p_value")
    if not rows:
        recommendation, reason = "NO_RESULTS", "Run a trial and refresh results in Flagsmith."
    elif srm is not None and srm < 0.001:
        recommendation, reason = "DO_NOT_ACT", "Flagsmith reports a sample ratio mismatch."
    elif any(row["verdict"] == "collecting_data" for row in rows):
        recommendation, reason = "COLLECTING_DATA", f"Each variation needs at least {MIN_IDENTITIES} identities."
    elif any(row["verdict"] == "win" for row in primary) and any(row["verdict"] == "guardrail_breached" for row in guards):
        recommendation, reason = "HOLD_GUARDRAIL_BREACHED", ("The primary metric improved, but a guardrail metric "
                                                             "credibly decreased. Keep control or redesign the variation.")
    elif any(row["verdict"] == "win" for row in primary):
        recommendation, reason = "SHIP_VARIATION", "The primary metric improved and every guardrail held."
    elif primary and all(row["verdict"] == "loss" for row in primary):
        recommendation, reason = "KEEP_CONTROL", "The variation credibly reduced the primary metric."
    else:
        recommendation, reason = "INCONCLUSIVE", "The credible interval still crosses zero."
    return {"recommendation": recommendation, "reason": reason, "metrics": rows, "srm_p_value": srm,
            "as_of": results.get("as_of")}


def branch_outcome(scenario, report):
    """Classify one evaluated case by the branch both SDKs served."""
    if report.get("verdict") != "PASS":
        return None
    override = scenario["document"]["project"]["segments"][0]["feature_states"][0]
    python = report["observation"]["python"]
    served_override = python["enabled"] is override["enabled"] and python["value"] == override["feature_state_value"]
    return "override" if served_override else "default"


def run_campaign_trial(plane, identity, seed, cases):
    strategy, variant, source = plane.strategy_for(identity, {"runner": "hydra-trial"})
    outcomes = []
    for scenario in generate(seed, cases, strategy=strategy):
        report = evaluate(scenario, metamorphic=False)
        outcomes.append({"verdict": report["verdict"], "branch": branch_outcome(scenario, report),
                         "python": report.get("observation", {}).get("python", {}).get("value"),
                         "node": report.get("observation", {}).get("node", {}).get("value")})
    reached = {branch for branch in (row["branch"] for row in outcomes) if branch}
    metadata = {"seed": seed, "strategy": strategy, "cases": cases}
    if "override" in reached:
        plane.track(PRIMARY_EVENT, identity, metadata=metadata)
    if "default" in reached:
        plane.track(GUARDRAIL_EVENT, identity, metadata=metadata)
    return {"identity": identity, "seed": seed, "strategy": strategy, "variant": variant, "source": source,
            "override_reached": "override" in reached, "default_reached": "default" in reached,
            "evaluated": sum(1 for row in outcomes if row["branch"]), "cases": outcomes}


def run_trial(plane, campaigns=120, cases=3, progress=lambda done, total: None, workers=4):
    """Run seeded HYDRA campaigns as experiment traffic. Each campaign is one Flagsmith identity."""
    batch = uuid4().hex[:6]
    first = random.Random(batch).randrange(10**6, 10**7)
    jobs = [(f"campaign-{batch}-{index:03d}", first + index) for index in range(campaigns)]
    rows, done = [], 0
    with ThreadPoolExecutor(workers) as pool:
        for row in pool.map(lambda job: run_campaign_trial(plane, job[0], job[1], cases), jobs):
            rows.append(row)
            done += 1
            progress(done, campaigns)
    plane.flush()
    summary = {}
    for row in rows:
        bucket = summary.setdefault(row["strategy"], {"campaigns": 0, "override_reached": 0, "default_reached": 0})
        bucket["campaigns"] += 1
        bucket["override_reached"] += row["override_reached"]
        bucket["default_reached"] += row["default_reached"]
    return {"batch": batch, "campaigns": campaigns, "cases_per_campaign": cases, "summary": summary,
            "rows": [{k: v for k, v in row.items() if k != "cases"} for row in rows],
            "digest": digest(rows), "finished_at": time.time()}


if __name__ == "__main__":
    import sys
    try:
        target = Path(sys.argv[1]) if len(sys.argv) > 1 else CONFIG
        if target.is_file():
            print(f"Control plane already provisioned in {target}.")
        else:
            created = provision(API_URL, target)
            print(json.dumps({"project_id": created["project_id"], "experiment_id": created["experiment_id"]}))
    except HTTPError as error:
        sys.exit(f"Flagsmith returned HTTP {error.code}: {error.read()[:300]!r}")
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Control plane provisioning failed ({type(error).__name__}).")
