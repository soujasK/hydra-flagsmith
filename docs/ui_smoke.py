"""Exercise the live workbench in a real Chromium browser."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

base = os.environ.get("HYDRA_TEST_URL", "http://127.0.0.1:8765")
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=base)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base)
    expect(page.get_by_role("heading", name="Experiment Bench")).to_be_visible()
    page.screenshot(path=out / "initial-1440.png")
    if page.get_by_text("Self-hosted Flagsmith · sandbox configured", exact=True).count():
        page.get_by_text("Self-hosted Flagsmith · sandbox configured", exact=True).click()
        page.get_by_role("button", name="Evaluate the live sandbox snapshot").click()
        expect(page.get_by_text("Matching reviewer trait", exact=False)).to_contain_text('Node "review"', timeout=30000)
        page.screenshot(path=out / "connected-1440.png")
        page.get_by_text("Self-hosted Flagsmith · sandbox configured", exact=True).click()
    page.get_by_role("button", name="Replay reviewed fixture").click()
    expect(page.get_by_text("Matching-segment fixture · PASS · exit 0")).to_be_visible(timeout=40000)
    page.get_by_label("Cases").fill("6")
    page.get_by_role("button", name="Start campaign").click()
    expect(page).to_have_url(re.compile(r"#run/[a-f0-9]{32}$"))
    expect(page.get_by_role("status").filter(has_text="running")).to_be_visible()
    page.screenshot(path=out / "running-1440.png")
    expect(page.get_by_text("no disagreements observed")).to_be_visible(timeout=40000)
    page.screenshot(path=out / "agreement-1440.png")
    page.get_by_label("Seed").fill("17")
    page.get_by_label("Cases").fill("1")
    page.get_by_text("Diagnostics", exact=True).click()
    page.get_by_label("Inject a controlled fault").check()
    page.get_by_role("button", name="Start campaign").click()
    expect(page).to_have_url(re.compile(r"#run/[a-f0-9]{32}$"))
    expect(page.get_by_role("status").filter(has_text="completed · 1 / 1 evaluated")).to_be_visible(timeout=40000)
    expect(page.get_by_role("button", name="Cancel campaign")).to_be_hidden()
    page.screenshot(path=out / "bench-1440.png")
    page.get_by_role("link", name="1", exact=True).click()
    expect(page.get_by_role("heading", name="Case Record")).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="Enabled · differs")).to_be_visible()
    page.screenshot(path=out / "case-1440.png")
    for width, height in ((1366, 768), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        page.screenshot(path=out / f"case-{width}.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("button", name="Replay", exact=True).click()
    expect(page.get_by_text("signature reproduced")).to_be_visible(timeout=40000)
    page.reload()
    expect(page.get_by_text("Last replay · INJECTED_FAULT · signature reproduced")).to_be_visible()
    page.get_by_role("button", name="Minimize").click()
    expect(page.get_by_role("heading", name="Reduction Record")).to_be_visible(timeout=60000)
    expect(page.get_by_role("heading", name="VERIFIED")).to_be_visible()
    expect(page.get_by_text("Retained", exact=False).first).to_be_visible()
    expect(page.get_by_text("Rejected", exact=False).first).to_be_visible()
    page.get_by_text("Retained", exact=False).first.click()
    expect(page.get_by_text("Original failure signature preserved", exact=True)).to_be_visible()
    page.screenshot(path=out / "reduction-diff-1440.png")
    page.get_by_text("Retained", exact=False).first.click()
    page.get_by_text("Inspect replay fixture", exact=True).click()
    expect(page.get_by_text('"fixture_schema": 1', exact=False)).to_be_visible()
    page.get_by_text("Inspect replay fixture", exact=True).click()
    page.get_by_text("Inspect SDK-spec candidate", exact=True).click()
    expect(page.get_by_text("GENERATED_UNVERIFIED", exact=False)).to_be_visible()
    page.screenshot(path=out / "spec-candidate-1440.png")
    page.get_by_text("Inspect SDK-spec candidate", exact=True).click()
    page.get_by_role("button", name="Copy replay command").click()
    expect(page.get_by_text("Replay command copied.", exact=False)).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()").startswith("python hydra.py replay hydra-")
    page.get_by_text("Replay and CI", exact=True).click()
    page.screenshot(path=out / "export-1440.png")
    with page.expect_download() as download:
        page.get_by_role("link", name="Export evidence").click()
    fixture = out / "browser-export.json"
    download.value.save_as(fixture)
    exported = json.loads(fixture.read_bytes())
    assert exported["manifest"]["snapshot"] == exported["report"]["observation"]["python_snapshot"]
    assert all(step["change"]["path"] for step in exported["reduction_history"])
    assert any(step["accepted"] for step in exported["reduction_history"])
    assert any(not step["accepted"] for step in exported["reduction_history"])
    assert exported["original_report"]["observation"]["node_before_injection"] == exported["original_report"]["observation"]["python"]
    result = subprocess.run([sys.executable, "hydra.py", "replay", str(fixture)],
                            capture_output=True, check=True)
    assert json.loads(result.stdout)["reproduced"]
    for width in (1366, 390):
        page.set_viewport_size({"width": width, "height": 844 if width == 390 else 768})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        page.screenshot(path=out / f"reduction-{width}.png")
    assert not errors, errors
    browser.close()
print("Browser campaign, replay, reduction, download, and fresh CLI replay passed")
