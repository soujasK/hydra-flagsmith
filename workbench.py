"""Loopback workbench and durable campaign event stream."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from threading import Lock
from uuid import uuid4

from semantic import summarize
from hydra import (DEFAULT_FAMILIES, FAMILIES, ROOT, CampaignCoverage, bundle, canonical, capture,
                   checkout_expectation, counts_as_evaluated, digest, evaluate, minimize, portable_checkout_document,
                   replay, run_campaign, spec_proposal, versions)

POOL = ThreadPoolExecutor(max_workers=2)
DB = Path(os.environ.get("HYDRA_DB", ROOT / "hydra.sqlite"))
ACTIVE = ("queued", "running", "cancelling")
SANDBOX_KEY = Path(os.environ.get("HYDRA_SANDBOX_KEY_FILE", ROOT / ".hydra-local/sandbox-key"))
SANDBOX_URL = os.environ.get("HYDRA_SANDBOX_URL", "http://127.0.0.1:8000/api/v1/")

SANDBOX_SNAPSHOT_LOCK = Lock()
SANDBOX_SNAPSHOT = None
UPGRADE_LOCK = Lock()
SANDBOX_CAMPAIGN_LOCK = Lock()


def sandbox_variants(scenario):
    variants = [("Missing plan", {}), ("Matching plan", {"plan": "reviewer"}),
                ("Empty plan", {"plan": ""}), ("Different plan", {"plan": "review"})]
    return [{"label": label, "traits": traits, "report": evaluate({**scenario, "traits": traits})}
            for label, traits in variants]


def record_sandbox_campaign(frozen):
    """Persist portable reproductions of the four provisioned checkout inputs."""
    source = frozen["scenario"]
    doc = source["document"]
    try:
        state, = doc["feature_states"]
        segment, = doc["project"]["segments"]
        override, = segment["feature_states"]
        outer, = segment["rules"]
        inner, = outer["rules"]
        condition, = inner["conditions"]
        supported = (state["feature"]["name"] == "checkout" and state["feature"]["type"] == "STANDARD"
                     and override["feature"] == state["feature"] and state["enabled"] is True
                     and override["enabled"] is True and state["feature_state_value"] == "standard"
                     and override["feature_state_value"] == "review" and outer["type"] == "ALL"
                     and inner["type"] in ("ALL", "ANY") and not outer["conditions"] and not inner["rules"]
                     and condition == {"operator": "EQUAL", "property_": "plan", "value": "reviewer"}
                     and not any(s.get("multivariate_feature_state_values") or s["feature"].get("dependencies")
                                 for s in (state, override))
                     and not doc.get("identity_overrides") and not doc.get("segment_overrides"))
    except (KeyError, ValueError, TypeError):
        supported = False
    if not supported:
        raise ValueError("Portable campaigns support the checkout configuration provisioned by sandbox_smoke.py.")
    portable = portable_checkout_document()
    records = []
    for index, sample in enumerate(sandbox_variants(source)):
        scenario = {"schema": 1, "generator": 1, "family": "sandbox-regression", "index": index,
                    "origin": "generated-synthetic", "injected": False, "identity": "synthetic-reviewer",
                    "feature": "checkout", "document": portable, "traits": sample["traits"],
                    "live_snapshot": frozen["snapshot"], "input_label": sample["label"]}
        started = time.monotonic()
        report = evaluate(scenario)
        live = sample["report"]
        if not all(r.get("verdict") == "PASS" for r in (live, report)):
            raise ValueError("Both SDKs must return comparable results for each live and portable input.")
        if any(canonical(live["observation"][sdk]) != canonical(report["observation"][sdk])
               for sdk in ("python", "node")):
            raise ValueError("Live and portable outputs differ. Inspect the captured variant results.")
        report["duration_ms"] = round((time.monotonic() - started) * 1000)
        records.append((scenario, report))
    run = uuid4().hex
    count = len(records)
    coverage = CampaignCoverage(count)
    coverage.counts.update(generated=count, distinct_valid=count, attempted=count, evaluated=count, attempt_limit=count)
    settings = {"source": "sandbox-regression", "snapshot": frozen["snapshot"], "count": count,
                "families": ["sandbox-regression"], "inject": False}
    with db() as connection:
        connection.execute("INSERT INTO runs(id,state,settings,coverage) VALUES(?,?,?,?)",
                           (run, "completed", json.dumps(settings), json.dumps(coverage.finish("completed","requested_count_met"))))
        for scenario, report in records:
            connection.execute("INSERT INTO cases VALUES(?,?,?,?,NULL)",
                               (uuid4().hex, run, json.dumps(scenario), json.dumps(report)))
        emit(connection, run, "state", {"state": "completed"})
    return run


@contextmanager
def db():
    connection = sqlite3.connect(DB, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with db() as connection:
        connection.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, state TEXT, settings TEXT);
            CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, run TEXT, scenario TEXT,
                report TEXT, reduction TEXT);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run TEXT, kind TEXT, data TEXT);
            CREATE TABLE IF NOT EXISTS replays(case_id TEXT PRIMARY KEY, result TEXT);

        """)

        if "coverage" not in {column["name"] for column in connection.execute("PRAGMA table_info(runs)")}:
            connection.execute("ALTER TABLE runs ADD COLUMN coverage TEXT")
        for row in connection.execute("SELECT * FROM runs WHERE state IN ('queued','running','cancelling')").fetchall():
            coverage = run_record(connection, row)["coverage"]
            coverage.update(state="failed", reason="workbench_restarted")
            connection.execute("UPDATE runs SET coverage=? WHERE id=?", (json.dumps(coverage), row["id"]))
            set_state(connection, row["id"], "failed")


def emit(connection, run, kind, data):
    connection.execute("INSERT INTO events(run,kind,data) VALUES(?,?,?)",
                       (run, kind, json.dumps(data)))


def set_state(connection, run, state):
    connection.execute("UPDATE runs SET state=? WHERE id=?", (state, run))
    emit(connection, run, "state", {"state": state})


def campaign(run, settings):
    coverage = CampaignCoverage(settings["count"])
    try:
        with db() as connection:
            connection.execute("BEGIN IMMEDIATE")
            state = connection.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone()[0]
            if state != "cancelling":
                set_state(connection, run, "running")
        deadline = time.monotonic() + 90

        def stop():
            with db() as connection:
                state = connection.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone()[0]
            if state == "cancelling":
                return "cancel_requested"
            if time.monotonic() >= deadline:
                return "campaign_time_limit_reached"
            return None

        def checkpoint(scenario, report):
            with db() as connection:
                connection.execute("UPDATE runs SET coverage=? WHERE id=?", (json.dumps(coverage.counts), run))
                if scenario is not None:
                    case = uuid4().hex
                    connection.execute("INSERT INTO cases VALUES(?,?,?,?,NULL)", (
                        case, run, json.dumps(scenario), json.dumps(report)))
                    emit(connection, run, "case", {"id": case})

        reason = stop()
        if reason == "cancel_requested":
            outcome = coverage.finish("cancelled", reason)
        else:
            outcome = run_campaign(settings["seed"], settings["count"], settings["inject"], settings["families"],
                                   coverage, checkpoint, stop)
    except Exception:
        # Recover the last committed checkpoint so a failed case write cannot inflate coverage.
        with db() as connection:
            stored = connection.execute("SELECT coverage FROM runs WHERE id=?", (run,)).fetchone()[0]
        if stored:
            coverage.counts = json.loads(stored)
        outcome = coverage.finish("failed", "campaign_execution_error")
    with db() as connection:
        connection.execute("UPDATE runs SET coverage=? WHERE id=?", (json.dumps(outcome), run))
        set_state(connection, run, outcome["state"])


def run_record(connection, row):
    run = decoded(row)
    if run["coverage"] is None:
        reports = [json.loads(item["report"]) for item in connection.execute(
            "SELECT report FROM cases WHERE run=?", (run["id"],))]
        evaluated = sum(counts_as_evaluated(report) for report in reports)
        requested = run["settings"]["count"]
        state = run["state"]
        if state == "completed" and evaluated < requested:
            state = "partially_completed"
        run["coverage"] = dict(requested=requested, generated=None, distinct_valid=None,
                               duplicates=None, rejected=None, attempted=len(reports), evaluated=evaluated,
                               evaluation_errors=len(reports)-evaluated, skipped=None, attempt_limit=None,
                               state=state, reason="legacy_accounting_unavailable")
    return run


def decoded(row):
    result = dict(row)
    for key in ("settings", "scenario", "report", "reduction", "coverage"):
        if result.get(key) is not None:
            result[key] = json.loads(result[key])
    return result


def case_evidence(record):
    reduction = record["reduction"]
    if reduction and reduction["status"] == "VERIFIED":
        artifact = bundle(reduction["scenario"], reduction["result"])
        artifact["original_scenario"] = record["scenario"]
        artifact["original_report"] = record["report"]
    else:
        artifact = bundle(record["scenario"], record["report"])
    if reduction:
        artifact["reduction_status"] = reduction["status"]
        artifact["reduction_history"] = reduction["history"]
    if record["scenario"]["family"] == "sandbox-regression":
        artifact.update(contract="PROVISIONED_SANDBOX", contract_basis="sandbox_smoke.py checkout segment",
                        expected_result=checkout_expectation(record["scenario"]["traits"]))
    return artifact


class Handler(BaseHTTPRequestHandler):
    def send_data(self, value, status=200, filename=None):
        body = canonical(value)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def safe_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self.safe_host():
            return self.send_data({"error": "Open the loopback URL shown in the terminal."}, 403)
        path = self.path.split("?", 1)[0]
        if path in ("/fonts/instrumentserif.ttf", "/fonts/instrumentsans.ttf"):
            body = (ROOT / "web" / path[1:]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "font/ttf")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/", "/app.js", "/style.css"):
            file = path.lstrip("/") or "index.html"
            body = (ROOT / "web" / file).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", {"/": "text/html", "/app.js": "text/javascript",
                                             "/style.css": "text/css"}[path] + "; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/health":
            try:
                return self.send_data({"versions": versions(), "mode": "offline synthetic",
                                       "families": FAMILIES, "default_families": DEFAULT_FAMILIES,
                                       "sandbox_port": int(os.environ.get("HYDRA_FLAGSMITH_PORT", "8000")),
                                       "sandbox_configured": SANDBOX_KEY.is_file()})
            except OSError:
                return self.send_data({"error": "Install the pinned Node SDK with npm ci."}, 503)
        if path == "/api/recorded-reduction":
            try:
                report = json.loads((ROOT / "audit/historical-discovery/campaign.json").read_bytes())
                fixture = json.loads((ROOT / "fixtures/node-generated-273.json").read_bytes())
                reduction = report["reduction"]
                if not reduction["verified"] or reduction["fixture"] != fixture:
                    raise ValueError("Saved reduction differs from the bundled witness")
                return self.send_data(report)
            except (OSError, KeyError, TypeError, ValueError):
                return self.send_data({"error": "Saved reduction unavailable. Rerun the investigation to collect evidence."}, 503)
        if path == "/api/recorded-upgrade":
            try:
                saved = json.loads((ROOT / "audit/upgrade-evidence/affected-to-fixed.json").read_bytes())
                fixture = json.loads((ROOT / "fixtures/node-upgrade-273.json").read_bytes())
                if saved["scenario_hash"] != digest(fixture["scenario"]):
                    raise ValueError("Saved run refers to a different fixture")
                return self.send_data(saved)
            except (OSError, KeyError, ValueError):
                return self.send_data({"error": "Saved comparison unavailable. Run the selected releases to collect evidence."}, 503)
        if path == "/api/discovery-inputs":
            from discovery import historical_cases
            return self.send_data([item["provenance"] for item in historical_cases(7)])
        if path == "/api/runs":
            with db() as connection:
                rows = connection.execute("SELECT * FROM runs ORDER BY rowid DESC LIMIT 30").fetchall()
                runs = [run_record(connection, row) for row in rows]
            return self.send_data(runs)
        match = re.fullmatch(r"/api/(runs|cases)/([a-f0-9]{32})(/events|/evidence|/spec|/fixture)?", path)
        if not match:
            return self.send_data({"error": "Unknown route"}, 404)
        entity, key, action = match.groups()
        with db() as connection:
            connection.execute("BEGIN")
            if entity == "runs":
                row = connection.execute("SELECT * FROM runs WHERE id=?", (key,)).fetchone()
                entries = (connection.execute("SELECT * FROM cases WHERE run=? ORDER BY rowid", (key,)).fetchall()
                           if action is None else [])
            else:
                row = connection.execute("SELECT * FROM cases WHERE id=?", (key,)).fetchone()
            if row is None:
                return self.send_data({"error": "Record not found"}, 404)
            result = run_record(connection, row) if entity == "runs" else decoded(row)
        if entity == "cases" and action is None:
            with db() as connection:
                previous = connection.execute("SELECT result FROM replays WHERE case_id=?", (key,)).fetchone()
            result["last_replay"] = json.loads(previous["result"]) if previous else None
        if entity == "runs" and action == "/events":
            return self.events(key)
        if entity == "runs" and action is None:
            cases = [decoded(entry) for entry in entries]
            return self.send_data({**result, "cases": cases, "semantic_coverage": summarize(cases)})
        if entity == "cases" and action in ("/evidence", "/spec", "/fixture"):
            artifact = case_evidence(result)
            if action == "/spec":
                return self.send_data(spec_proposal(artifact))
            if action == "/fixture":
                return self.send_data({k: v for k, v in artifact.items()
                                       if k not in {"original_scenario", "original_report", "reduction_history"}})
            return self.send_data(artifact, filename=f"hydra-{key}.json")
        return self.send_data(result)

    def events(self, run):
        try:
            cursor = int(self.headers.get("Last-Event-ID", "0"))
        except ValueError:
            cursor = 0
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        for _ in range(20):
            with db() as connection:
                rows = connection.execute("SELECT * FROM events WHERE run=? AND id>? ORDER BY id",
                                          (run, cursor)).fetchall()
                state = connection.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone()[0]
            try:
                for row in rows:
                    cursor = row["id"]
                    self.wfile.write(f"id: {cursor}\ndata: {row['data']}\n\n".encode())
                self.wfile.write(b": heartbeat\n\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            if state not in ACTIVE:
                return
            time.sleep(0.5)

    def do_POST(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if not self.safe_host() or self.headers.get("Origin", origin) != origin:
            return self.send_data({"error": "Only local requests are accepted."}, 403)
        if self.path == "/api/runs":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048:
                    raise ValueError()
                settings = json.loads(self.rfile.read(length))
                seed, count, inject, families = (settings[key] for key in ("seed", "count", "inject", "families"))
                if (type(seed) is not int or abs(seed) > 2**31 or type(count) is not int
                        or not 1 <= count <= 30 or type(inject) is not bool
                        or not isinstance(families, list) or not families
                        or any(family not in FAMILIES for family in families)):
                    raise ValueError()
            except (ValueError, TypeError, KeyError):
                return self.send_data({"error": "Choose a seed, 1–30 cases, and a generator family."}, 400)
            run = uuid4().hex
            with db() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if connection.execute(
                    "SELECT COUNT(*) FROM runs WHERE state IN ('queued','running','cancelling')"
                ).fetchone()[0] >= 2:
                    return self.send_data({"error": "Two campaigns are already active."}, 409)
                coverage = CampaignCoverage(count).counts
                coverage["state"] = "queued"
                connection.execute("INSERT INTO runs(id,state,settings,coverage) VALUES(?,?,?,?)",
                                   (run, "queued", json.dumps(settings), json.dumps(coverage)))
                emit(connection, run, "state", {"state": "queued"})
            POOL.submit(campaign, run, settings)
            return self.send_data({"id": run}, 202)
        if self.path in ("/api/upgrade-node", "/api/discover-node"):
            if self.path == "/api/upgrade-node":
                from discovery import compare_export
                from upgrade import EXAMPLE, PACKAGES
                options = {"curated": EXAMPLE, "generated": ROOT / "fixtures/node-generated-273.json"}
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 <= length <= 1024:
                        raise ValueError()
                    selection = json.loads(self.rfile.read(length)) if length else {}
                    fixture_id = selection.get("fixture", "curated")
                    before = selection.get("baseline", "8.1.0")
                    after = selection.get("candidate", "8.1.1")
                    if before not in PACKAGES or after not in PACKAGES:
                        raise ValueError()
                    if fixture_id == "captured":
                        case_id = selection.get("case_id", "")
                        if not re.fullmatch(r"[a-f0-9]{32}", case_id):
                            raise ValueError()
                        with db() as connection:
                            row = connection.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
                        if row is None:
                            return self.send_data({"error": "Captured case unavailable. Open a case from its ledger."}, 404)
                        record = decoded(row)
                        if record["scenario"]["family"] != "sandbox-regression":
                            return self.send_data({"error": "Choose a captured checkout case from its ledger."}, 422)
                        specimen = case_evidence(record)
                    elif fixture_id in options:
                        specimen = json.loads(options[fixture_id].read_bytes())
                    else:
                        raise ValueError()
                except (ValueError, TypeError, AttributeError):
                    return self.send_data({"error": "Choose a bundled fixture and supported Node SDK versions."}, 400)
            if not UPGRADE_LOCK.acquire(blocking=False):
                return self.send_data({"error": "An upgrade investigation is already running."}, 409)
            try:
                if self.path == "/api/discover-node":
                    from discovery import discover
                    report = discover(seed=7)
                    code = 0 if report["reduction"] and report["reduction"]["verified"] else 2
                else:
                    report, code = compare_export(specimen, before, after)
            finally:
                UPGRADE_LOCK.release()
            return self.send_data({"report": report, "exit_code": code})
        replay_snapshot = re.fullmatch(r"/api/sandbox/variants/([a-f0-9]{64})/(replay|campaign)", self.path)
        if self.path == "/api/sandbox/variants" or replay_snapshot:
            global SANDBOX_SNAPSHOT
            if replay_snapshot:
                with SANDBOX_SNAPSHOT_LOCK:
                    frozen = SANDBOX_SNAPSHOT
                if not frozen or frozen["snapshot"] != replay_snapshot[1]:
                    return self.send_data({"error": "Frozen snapshot unavailable. Capture the sandbox again."}, 404)
                if replay_snapshot[2] == "campaign":
                    if not SANDBOX_CAMPAIGN_LOCK.acquire(blocking=False):
                        return self.send_data({"error": "A sandbox campaign is already running."}, 409)
                    try:
                        run = record_sandbox_campaign(frozen)
                    except ValueError as error:
                        return self.send_data({"error": str(error)}, 422)
                    finally:
                        SANDBOX_CAMPAIGN_LOCK.release()
                    return self.send_data({"id": run}, 201)
                source = "private frozen Flagsmith snapshot"
                scenario, snapshot = frozen["scenario"], frozen["snapshot"]
            else:
                try:
                    scenario = capture(SANDBOX_URL, "checkout", "synthetic-reviewer",
                                       server_key=SANDBOX_KEY.read_text(encoding="utf-8").strip(),
                                       compose_sandbox=True)
                except (OSError, KeyError, ValueError):
                    return self.send_data({"error": "Local Flagsmith capture failed. Check the sandbox and its key."}, 503)
                snapshot = digest(scenario["document"])
                source = "live local Flagsmith environment document"
                with SANDBOX_SNAPSHOT_LOCK:
                    SANDBOX_SNAPSHOT = {"scenario": scenario, "snapshot": snapshot}
            samples = sandbox_variants(scenario)
            evaluated = sum(counts_as_evaluated(row["report"]) for row in samples)
            return self.send_data({"snapshot": snapshot, "source": source, "complete": evaluated == len(samples),
                                   "evaluated": evaluated, "requested": len(samples), "evaluations": samples, "mode": "offline"})
        if self.path == "/api/sandbox/evaluate":
            try:
                scenario = capture(SANDBOX_URL, "checkout", "synthetic-reviewer",
                                   server_key=SANDBOX_KEY.read_text(encoding="utf-8").strip(),
                                   compose_sandbox=True)
                default = evaluate(scenario)
                scenario["traits"] = {"plan": "reviewer"}
                matched = evaluate(scenario)
            except (OSError, KeyError, ValueError):
                return self.send_data({"error": "Local Flagsmith capture failed. Check the sandbox and its key."}, 503)
            return self.send_data({"default": default, "matched": matched})
        if self.path == "/api/reviewed-fixture/replay":
            fixture = json.loads((ROOT / "fixtures" / "segment-match.json").read_text())
            report, code = replay(fixture, ci=True)
            return self.send_data({"report": report, "exit_code": code})
        match = re.fullmatch(r"/api/(runs|cases)/([a-f0-9]{32})/(cancel|replay|minimize)", self.path)
        if not match:
            return self.send_data({"error": "Unknown route"}, 404)
        entity, key, action = match.groups()
        with db() as connection:
            if entity == "runs" and action == "cancel":
                connection.execute("BEGIN IMMEDIATE")
                row = connection.execute("SELECT state FROM runs WHERE id=?", (key,)).fetchone()
                if row is None:
                    return self.send_data({"error": "Campaign not found."}, 404)
                if row["state"] in ("queued", "running"):
                    set_state(connection, key, "cancelling")
                return self.send_data({"accepted": True})
            row = connection.execute("SELECT * FROM cases WHERE id=?", (key,)).fetchone()
        if row is None or entity != "cases" or action == "cancel":
            return self.send_data({"error": "Case action not found."}, 404)
        record = decoded(row)
        if action == "replay":
            result, _ = replay(case_evidence(record) if record["scenario"]["family"] == "sandbox-regression"
                               else bundle(record["scenario"], record["report"]))
            with db() as connection:
                connection.execute("INSERT OR REPLACE INTO replays VALUES(?,?)", (key, json.dumps(result)))
        else:
            result = minimize(record["scenario"], record["report"])
            with db() as connection:
                connection.execute("UPDATE cases SET reduction=? WHERE id=?", (json.dumps(result), key))
        return self.send_data(result)


def serve():
    initialize()
    port = int(os.environ.get("HYDRA_PORT", "8765"))
    bind = os.environ.get("HYDRA_BIND", "127.0.0.1")
    with ThreadingHTTPServer((bind, port), Handler) as server:
        print(f"HYDRA workbench at http://127.0.0.1:{port}", flush=True)
        server.serve_forever()
