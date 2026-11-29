"""Capture checkout, persist a portable campaign, download its case and replay in CI."""
import json
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

base = os.environ.get("HYDRA_TEST_URL", "http://127.0.0.1:8765").rstrip("/")
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.environ.get("HYDRA_BROWSER_CHANNEL", "msedge"))
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(base)
    page.get_by_text("Self-hosted Flagsmith · sandbox configured", exact=True).click()
    with page.expect_response(lambda r: r.url.endswith("/api/sandbox/variants")) as capture:
        page.get_by_role("button", name="Evaluate captured trait variants").click()
    live = capture.value.json()
    assert live["evaluated"] == live["requested"] == 4
    with page.expect_response(lambda r: r.url.endswith("/campaign"), timeout=60000) as created:
        page.get_by_role("button", name="Run portable checkout campaign").click()
    expect(page).to_have_url(base + "/#run/" + created.value.json()["id"], timeout=60000)
    expect(page.get_by_role("status").filter(has_text="Captured checkout · completed · 4 / 4")).to_be_visible()
    page.screenshot(path=out / "captured-ledger.png")
    page.get_by_role("link", name="2", exact=True).click()
    expect(page.get_by_text("Portable checkout configuration verified against live snapshot", exact=False)).to_be_visible()
    page.get_by_role("button", name="Replay", exact=True).click()
    expect(page.get_by_text("signature reproduced", exact=False)).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("link", name="Export evidence").click()
    artifact = out / "captured-checkout.json"
    download.value.save_as(artifact)
    page.get_by_text("Inspect SDK-spec candidate", exact=True).click()
    with page.expect_download() as feature:
        page.get_by_role("button", name="Download proposed Gherkin").click()
    feature.value.save_as(out / "checkout.feature")
    assert 'equals "reviewer"' in (out / "checkout.feature").read_text(encoding="utf-8")
    page.screenshot(path=out / "captured-case.png")
    page.get_by_role("link", name="Compare Node releases").click()
    expect(page.get_by_label("Configuration fixture")).to_have_value("captured")
    expect(page.get_by_text("Saved investigation", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Compare selected releases").click()
    expect(page.get_by_text("UNCHANGED · exit 0", exact=True)).to_be_visible(timeout=35000)
    expect(page.get_by_text('Both Node releases returned "review"', exact=False)).to_be_visible()
    page.get_by_text("Inspect comparison evidence", exact=True).click()
    provenance = page.get_by_role("table", name="Checkout document provenance")
    expect(provenance).to_contain_text(live["snapshot"])
    with page.expect_download() as comparison:
        page.get_by_role("button", name="Download comparison JSON").click()
    comparison.value.save_as(out / "checkout-upgrade.json")
    page.get_by_text("Inspect comparison evidence", exact=True).click()
    page.evaluate("scrollTo(0,0)")
    page.screenshot(path=out / "checkout-upgrade.png")
    browser.close()

fixture = json.loads(artifact.read_bytes())
assert fixture["scenario"]["live_snapshot"] == live["snapshot"]
assert fixture["manifest"]["snapshot"] != live["snapshot"]
assert fixture["expected_result"]["value"] == "review"
assert fixture["scenario"]["document"]["api_key"] == "hydra_fixture"
for sdk in ("python", "node"):
    assert fixture["report"]["observation"][sdk] == live["evaluations"][1]["report"]["observation"][sdk]
result = subprocess.run([sys.executable, "hydra.py", "replay", str(artifact), "--ci"],
                        capture_output=True, check=True)
report = json.loads(result.stdout)
assert report["reproduced"] and report["contract_verdict"] == "PASS"
print("Live capture -> four persisted cases -> browser evidence -> independent CI replay PASS (exit 0)")
upgrade = subprocess.run([sys.executable, "hydra.py", "upgrade-node", str(artifact),
                          "--baseline", "8.1.1", "--candidate", "current"], capture_output=True, check=True)
comparison = json.loads(upgrade.stdout)
assert comparison == json.loads((out / "checkout-upgrade.json").read_bytes())
assert comparison["baseline_contract"] == comparison["candidate_contract"] == "PASS"
assert comparison["snapshot"] == fixture["manifest"]["snapshot"]
print("Downloaded checkout case -> two Node releases -> browser and CLI reports identical (exit 0)")
