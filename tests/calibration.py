"""Frozen reference review, portable project and document recheck using synthetic files."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

examples = Path(__file__).resolve().parents[1] / "docs/examples"
url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH") or shutil.which("chromium"),
                                 args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(12000)
    errors, posts = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: posts.append(r.post_data or "") if r.method == "POST" else None)
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def download(label):
        with page.expect_download() as event:
            click(label)
        return event.value.path().read_bytes()

    click("Instruments")
    page.get_by_label("Replay capture").set_input_files(examples / "calibration-capture.json")
    expect(page.locator(".source-status")).to_contain_text("Replay complete")
    click("Attach capture to project")
    panel = page.locator(".calibration")
    panel.locator("summary").first.click()
    panel.get_by_label("Calibration reference (JSON)").set_input_files(examples / "calibration-reference.json")
    expect(panel).to_contain_text("unverified-document")
    attach = panel.get_by_role("button", name="Attach calibration reference")
    expect(attach).to_be_disabled()
    doc = panel.get_by_label("Original calibration document")
    doc.set_input_files(examples / "calibration-reference.json")
    expect(panel).to_contain_text("document-mismatch")
    doc.set_input_files(examples / "synthetic-document.txt")
    expect(panel).to_contain_text("3 of 4 readings evaluated")
    expect(panel).to_contain_text("299.75 K")
    panel.get_by_role("slider").press("End")
    expect(panel).to_contain_text("out-of-range")
    expect(panel).to_contain_text("Withheld")
    panel.locator("summary").last.click()
    for width in (320, 390, 720, 1200):
        page.set_viewport_size(dict(width=width, height=900))
        assert panel.evaluate("p => p.scrollWidth <= p.clientWidth + 1"), width
    attach.click()
    review_bytes = download("Download calibration review")
    report = json.loads(review_bytes)
    assert report["rows"][0]["result"]["combined_u"] == 0.5
    assert "result" not in report["rows"][-1]
    click("Project files")
    saved = download("Download .mechspc")
    project = json.loads(saved)
    assert project["format"] == "mechspc.project/5"
    assert project["payload"]["capture"]["recording"] == json.loads((examples / "calibration-capture.json").read_text())
    assert project["payload"]["calibration"]["source"] == (examples / "calibration-reference.json").read_text()
    assert b"SYNTHETIC TEST BYTES" not in saved
    with TemporaryDirectory() as folder:
        project_path = Path(folder) / "study.mechspc"
        review_path = Path(folder) / "review.json"
        project_path.write_bytes(saved)
        review_path.write_bytes(review_bytes)
        verified = subprocess.check_output([
            "node", "tools/check_project.mjs", project_path, "--review", review_path,
            "--certificate", examples / "synthetic-document.txt",
        ], cwd=examples.parents[1])
        assert json.loads(verified)["calibration_review_matches"]
    page.get_by_label("Include calibration reference").uncheck()
    assert json.loads(download("Download .mechspc"))["format"] == "mechspc.project/2"
    page.get_by_label("Open a project or existing JSON").set_input_files(
        {"name": "review.mechspc", "mimeType": "application/json", "buffer": saved})
    expect(page.locator(".project-preview")).to_contain_text("Version 5")
    click("Apply to workspace")
    panel.locator("summary").first.click()
    expect(panel).to_contain_text("unverified-document")
    doc.set_input_files(examples / "synthetic-document.txt")
    expect(panel).to_contain_text("3 of 4 readings evaluated")
    assert report == json.loads(download("Download calibration review"))
    panel.get_by_label("Calibration reference (JSON)").set_input_files(examples / "calibration-curve.json")
    expect(panel).to_contain_text("Linear segments")
    expect(panel).to_contain_text("unverified-document")
    doc.set_input_files(examples / "synthetic-document.txt")
    expect(panel).to_contain_text("2 of 4 readings evaluated")
    expect(panel).to_contain_text("slope 1.0125")
    panel.get_by_role("slider").press("ArrowRight")
    expect(panel).to_contain_text("ambiguous-segment")
    curve = json.loads(download("Download calibration review"))
    assert curve["solver"] == "curve-1" and curve["rows"][0]["result"]["corrected"] == 299.75
    click("Replace capture and clear calibration")
    expect(panel).to_contain_text("no reference")
    assert not errors, errors
    assert not any("SYNTHETIC-001" in p or "SYNTHETIC TEST BYTES" in p for p in posts)
    browser.close()
