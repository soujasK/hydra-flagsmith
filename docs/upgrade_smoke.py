"""Browser checks for the new bounded upgrade and authentic snapshot lanes."""
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8765"
OUT = Path("audit/screenshots/upgrade")
OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.goto(URL + "/#notebook/2")
    trace = page.get_by_role("region", name="Interactive reduction trace")
    segment = trace.get_by_role("button", name="Inspect Segment, 1923 bytes")
    expect(segment).to_have_attribute("aria-pressed", "true")
    segment.focus()
    page.keyboard.press("ArrowRight")
    expect(page).to_have_url(URL + "/#notebook/3")
    expected_step = page.request.get(URL + "/api/recorded-reduction").json()["reduction"]["history"][2]
    trace.get_by_text("Inspect removed value", exact=True).click()
    assert json.loads(trace.locator("pre").inner_text()) == expected_step["removed"]
    page.reload()
    expect(trace.get_by_role("button", name="Inspect Flag, 1663 bytes")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Rerun investigation").click()
    expect(page.get_by_text("Fresh local investigation", exact=False)).to_be_visible(timeout=150000)
    with page.expect_download() as download:
        page.get_by_role("button", name="Download minimized witness").click()
    assert json.loads(Path(download.value.path()).read_bytes()) == json.loads(Path("fixtures/node-generated-273.json").read_bytes())
    page.goto(URL + "/#upgrade")
    expect(page.get_by_text("Saved investigation", exact=True)).to_be_visible()
    page.get_by_role("button", name="Attempt 2").click()
    expect(page.get_by_role("button", name="Attempt 2")).to_have_attribute("aria-pressed", "true")
    saved = page.request.get(URL + "/api/recorded-upgrade").json()
    compare = page.get_by_role("button", name="Compare selected releases")
    compare.click()
    expect(page.get_by_text("DOCUMENTED_FIX · exit 0")).to_be_visible(timeout=35000)
    expect(page.get_by_text("Fresh local comparison", exact=True)).to_be_visible()
    page.get_by_text("Inspect comparison evidence", exact=True).click()
    expect(page.get_by_role("cell", name="BIGINT_SERIALIZATION", exact=True)).to_be_visible()
    expect(page.get_by_role("cell", name='"variant_1"', exact=True)).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="Download comparison JSON").click()
    download.value.save_as(OUT / "historical-report.json")
    expect(page.get_by_text("evidence downloaded", exact=False)).to_be_visible()
    expected = json.loads((OUT / "historical-report.json").read_bytes())
    assert expected["baseline"]["snapshot"] == expected["candidate"]["snapshot"]
    assert expected == saved
    page.get_by_text("Inspect comparison evidence", exact=True).click()
    for width, height in ((1440, 900), (1366, 768), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        page.evaluate("scrollTo(0, 0)")
        page.screenshot(path=OUT / f"upgrade-{width}.png")

    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_label("Baseline SDK").select_option("8.1.1")
    expect(page.get_by_role("figure", name="Release observations")).to_have_count(0)
    page.get_by_label("Candidate SDK").select_option("current")
    compare.focus()
    compare.press("Enter")
    expect(page.get_by_text("UNCHANGED · exit 0")).to_be_visible(timeout=35000)
    expect(page.get_by_text("Both releases  /  8.1.1 + 9.5.0")).to_be_visible()
    invalid = page.request.post(URL + "/api/upgrade-node", data={"fixture": "../baseline.json"})
    assert invalid.status == 400
    page.get_by_label("Configuration fixture").select_option("generated")
    page.get_by_label("Baseline SDK").select_option("8.1.0")
    page.get_by_label("Candidate SDK").select_option("8.1.1")
    compare.click()
    expect(page.get_by_text("DOCUMENTED_FIX · exit 0")).to_be_visible(timeout=35000)
    page.get_by_text("Inspect comparison evidence", exact=True).click()
    expect(page.get_by_role("cell", name='"cohort-1"', exact=True)).to_be_visible()

    historical = page.get_by_role("region", name="Historical rediscovery")
    inputs = historical.get_by_role("region", name="Generated input index")
    expect(inputs.get_by_role("button")).to_have_count(8)
    inputs.get_by_role("button", name="Inspect generated input 08").click()
    expect(inputs.get_by_text("Awaiting SDK evaluation")).to_be_visible()
    historical.get_by_role("button", name="Generate historical variants").click()
    expect(historical.get_by_text("2 reviewed reproductions across 8 generated cases · exit 0",
                                  exact=True)).to_be_visible(timeout=150000)
    expect(historical.get_by_role("cell", name="Verified reproduction", exact=True)).to_have_count(2)
    expect(historical.get_by_role("cell", name="Both releases satisfy expectation", exact=True)).to_have_count(2)
    expect(historical.get_by_role("cell", name="No applicable expectation", exact=True)).to_have_count(4)
    unmatched_errors = historical.get_by_role("row").filter(has_text="BigInt serialization").filter(has_text="Different")
    expect(unmatched_errors).to_have_count(2)
    for row in unmatched_errors.all():
        expect(row).to_contain_text("No applicable expectation")
    expect(historical.get_by_text("those errors remain unattributed", exact=False)).to_be_visible()
    expect(historical.get_by_role("cell", name="BigInt serialization", exact=True)).to_have_count(4)
    expect(inputs.get_by_role("button", name="Inspect generated input 08")).to_have_attribute("aria-pressed", "true")
    expect(inputs.get_by_text("8.1.0 · ", exact=False)).to_be_visible()
    expect(historical.get_by_role("row").filter(has_text="canonical bytes")).to_contain_text("1389")
    trace = historical.get_by_role("region", name="Interactive reduction trace")
    trace.get_by_role("button", name="Inspect Generated input, 2413 bytes").focus()
    page.keyboard.press("Enter")
    expect(trace.get_by_text("Before reduction", exact=True)).to_be_visible()
    trace.get_by_role("button", name="Inspect Variant, 1389 bytes").click()
    expect(trace.get_by_text("Removal retained", exact=False)).to_be_visible()
    historical.get_by_text("Reduction decisions and replay evidence", exact=True).click()
    expect(historical.get_by_role("cell", name="Preserved signature", exact=True)).to_have_count(5)
    with page.expect_download() as witness:
        historical.get_by_role("button", name="Download minimized witness").click()
    payload = json.loads(Path(witness.value.path()).read_bytes())
    reference = json.loads(Path("fixtures/node-generated-273.json").read_bytes())
    assert payload == reference
    with page.expect_download() as full_evidence:
        historical.get_by_role("button", name="Download investigation evidence").click()
    evidence = json.loads(Path(full_evidence.value.path()).read_bytes())
    assert evidence["reduction"]["fixture"] == payload
    assert evidence["reduction"]["replay"]["candidate"]["output"]["value"] == "cohort-1"
    assert "hydra_fixture" == evidence["reduction"]["fixture"]["scenario"]["document"]["api_key"]
    historical.get_by_text("Reduction decisions and replay evidence", exact=True).click()
    for width, height in ((1440, 900), (1366, 768), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        historical.get_by_role("heading", name="Historical rediscovery").evaluate(
            "heading => heading.scrollIntoView({block:'start'})")
        page.screenshot(path=OUT / f"rediscovery-{width}.png")
        historical.get_by_role("heading", name="Minimized witness replayed").evaluate(
            "heading => heading.scrollIntoView({block:'start'})")
        page.screenshot(path=OUT / f"historical-reduction-{width}.png")

    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("link", name="Experiment Bench").click()
    page.get_by_role("button", name="New campaign").click()
    expect(page.get_by_label("Seed")).to_be_focused()
    page.get_by_label("Seed").fill("7")
    page.get_by_label("Cases").fill("30")
    page.get_by_label("Generator family").select_option("segment-precedence")
    with page.expect_response(lambda response: response.url.endswith("/api/runs") and
                              response.request.method == "POST") as created:
        page.get_by_role("button", name="Start campaign").click()
    expect(page).to_have_url(URL + "/#run/" + created.value.json()["id"])
    expect(page.get_by_role("status").filter(has_text="generator exhausted · 12 / 30 evaluated")).to_be_visible(timeout=100000)
    strip = page.get_by_role("img", name="12 of 30 distinct evaluations")
    expect(strip.locator(".evaluated")).to_have_count(12)
    expect(strip.locator(".pending")).to_have_count(18)
    page.get_by_text("Semantic coverage", exact=True).click()
    table = page.get_by_role("table").filter(has_text="Spec relationship")
    expect(table.get_by_role("row").filter(has_text="Multiple matching segment overrides")).to_contain_text(
        "12 evaluated", timeout=15000)
    expect(table.get_by_text("Unexplored in this run", exact=True).first).to_be_visible()
    page.get_by_text("Observed combinations", exact=True).click()
    combinations = page.get_by_role("table").filter(has_text="Override category")
    expect(combinations.get_by_role("cell", name="segment", exact=True)).to_be_visible()
    expect(combinations.get_by_role("cell", name="2 inferred matches", exact=True)).to_be_visible()
    page.screenshot(path=OUT / "semantic-1440.png")
    page.get_by_text("Semantic coverage", exact=True).click()

    page.get_by_text("Self-hosted Flagsmith · sandbox configured", exact=True).click()
    with page.expect_response(lambda response: response.url.endswith("/api/sandbox/variants")) as capture:
        page.get_by_role("button", name="Evaluate captured trait variants").click()
    fresh = capture.value.json()
    assert fresh["complete"] is True
    with page.expect_response(lambda response: response.url.endswith("/replay")) as replay:
        page.get_by_role("button", name="Replay frozen trait variants").click()
    repeated = replay.value.json()
    assert repeated["snapshot"] == fresh["snapshot"]
    assert repeated["evaluations"] == fresh["evaluations"]
    assert "private frozen" in repeated["source"]
    (OUT / "frozen-snapshot-proof.json").write_text(json.dumps(repeated, indent=2), encoding="utf-8")
    expect(page.get_by_role("row").filter(has_text="Matching plan")).to_contain_text("review")
    page.screenshot(path=OUT / "authentic-variants-1440.png")
    print("Upgrade, rediscovery, 30-case semantic coverage, frozen snapshot replay and downloads passed", flush=True)
    browser.close()
