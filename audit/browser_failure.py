"""Verify a real worker-launch failure and capture its workbench state."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

base = "http://127.0.0.1:8774"
with tempfile.TemporaryDirectory(prefix="hydra-audit-") as directory:
    env = {**os.environ, "HYDRA_DB": str(Path(directory) / "workbench.sqlite"),
           "HYDRA_PORT": "8774", "PATH": str(Path(os.environ["SystemRoot"]) / "System32")}
    app = subprocess.Popen([sys.executable, "hydra.py", "serve"], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            if app.poll() is not None:
                raise RuntimeError("Isolated workbench startup failed")
            try:
                with urlopen(base + "/api/health", timeout=1):
                    break
            except OSError:
                time.sleep(.3)
        else:
            raise RuntimeError("Isolated workbench did not become ready")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(base)
            expect(page.get_by_role("heading", name="Execution ledger")).to_be_visible()
            expect(page.get_by_text("Start a campaign to compare Python and Node.", exact=False)).to_be_visible()
            page.keyboard.press("Tab")
            expect(page.get_by_role("link", name="HYDRA", exact=True)).to_be_focused()
            page.screenshot(path="audit/screenshots/empty-1440.png")
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
            page.screenshot(path="audit/screenshots/empty-390.png")
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_label("Cases").fill("1")
            page.get_by_role("button", name="Start campaign").click()
            expect(page.get_by_role("cell", name="INFRA_ERROR", exact=True)).to_be_visible()
            page.get_by_label("Classification filter").select_option(label="Errors")
            expect(page.get_by_role("cell", name="INFRA_ERROR", exact=True)).to_be_visible()
            page.screenshot(path="audit/screenshots/error-1440.png")
            browser.close()
    finally:
        app.terminate()
        app.wait(timeout=10)
print("Actual missing Node executable classified INFRA_ERROR in the browser.")
