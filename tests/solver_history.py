"""Check the local history panel against Python's CSV reader and the original bytes."""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

examples = Path(__file__).resolve().parents[1] / "docs/examples"
with sync_playwright() as pw, TemporaryDirectory() as scratch:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH") or shutil.which("chromium"),
                                 args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    expect(page.locator(".results")).to_contain_text("13.74")
    page.get_by_role("button", name="Instruments", exact=True).click()
    panel = page.locator(".solver-history")
    panel.locator("summary").click()
    source = panel.locator('input[type=file]')
    history = examples / "su2-history.csv"
    source.set_input_files(history)
    expect(panel.get_by_role("img")).to_have_attribute("data-samples", "78")
    with page.expect_download() as save:
        panel.get_by_text("Download mapped history").click()
    save.value.save_as(Path(scratch) / "report.json")
    data = json.loads((Path(scratch) / "report.json").read_bytes())
    assert data["source_sha256"] == sha256(history.read_bytes()).hexdigest()
    with history.open(newline="") as f:
        reader = csv.reader(f, skipinitialspace=True)
        next(reader)
        reference = [(int(r[2]), float(r[3])) for r in reader]
    assert reference == [(r["position"], r["value"]) for r in data["rows"]]
    panel.get_by_label("Horizontal axis").select_option("Time_Iter")
    expect(panel.get_by_role("alert")).to_contain_text("repeats")
    expect(panel.get_by_text("Download mapped history")).to_have_count(0)
    source.set_input_files(examples / "probe-history.csv")
    expect(panel).to_contain_text("4 values · 1 missing")
    expect(panel).to_contain_text("300 K")
    panel.get_by_role("slider").press("End")
    expect(panel).to_contain_text("302 K")
    expect(panel.locator(".trace-gaps")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    panel.get_by_text("Close history").click()
    expect(panel.get_by_role("img")).to_have_count(0)
    assert not errors, errors
    browser.close()
