"""Verify the reported 30-case shortfall through the browser and campaign API."""
from pathlib import Path
import re

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8765"
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="msedge")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(URL)
    page.get_by_label("Seed").fill("7")
    page.get_by_label("Cases").fill("30")
    page.get_by_label("Generator family").select_option("segment-precedence")
    page.get_by_role("button", name="Start campaign").click()
    expect(page).to_have_url(re.compile(r"#run/[a-f0-9]{32}$"))
    summary = page.get_by_role("status").filter(has_text="generator exhausted · 12 / 30 evaluated")
    expect(summary).to_contain_text("Generator exhausted all distinct scenarios", timeout=45000)
    record = page.request.get(URL + "/api/" + page.url.split("#")[1].replace("run/", "runs/", 1)).json()
    coverage = record["coverage"]
    assert record["state"] == "generator_exhausted"
    assert coverage["reason"] == "finite_scenario_space_exhausted"
    assert (coverage["requested"], coverage["distinct_valid"], coverage["evaluated"]) == (30, 12, 12)
    assert coverage["generated"] == 12 + coverage["duplicates"]
    assert coverage["rejected"] == 0
    assert all(entry["report"]["verdict"] == "PASS" for entry in record["cases"])
    page.get_by_text("Campaign history", exact=True).click()
    expect(page.get_by_role("link").filter(has_text=re.compile(r"Seed 7 · generator exhausted · 12 / 30 evaluated")).first).to_be_visible()
    page.screenshot(path=Path("audit/screenshots/coverage-exhausted-1440.png"))
    print(coverage, flush=True)
    browser.close()
