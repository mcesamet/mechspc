"""Verify opt-in thermal values alongside immutable optical catalog data."""

import json
import os
from pathlib import Path
import shutil

from playwright.sync_api import expect, sync_playwright

source = Path(__file__).resolve().parents[1] / "docs/examples/synthetic-window.mechspc"
original = json.loads(source.read_bytes())["payload"]["design"]["stocks"][0]

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 860})
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    expect(page.locator(".results")).to_contain_text("13.74")
    dialog = page.locator("dialog")
    audit = page.locator(".lean-check")

    def click(text):
        page.get_by_role("button", name=text, exact=True).click()

    def inspect():
        page.get_by_title("Inspect N-BK7").click()
        dialog.get_by_text("Supplemental thermal data for N-BK7").click()
        assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth + 1")

    click("Project files")
    dialog.get_by_label("Open a project or existing JSON").set_input_files(source)
    click("Apply to workspace")
    expect(audit).to_contain_text("8 checks agree")
    audit.locator("summary").click()
    first = audit.locator("code[title]").first.get_attribute("title")
    assert first and len(first) == 64
    expect(page.locator(".results")).to_contain_text("supplemental example")
    inspect()
    expect(dialog).to_contain_text("Synthetic values only")
    expect(dialog.get_by_label("Thermal data source type")).to_have_value("example")
    dialog.get_by_label("Add thermal properties").uncheck()
    click("Apply thermal data")
    expect(audit).to_contain_text("7 checks agree · partial")
    expect(audit).to_contain_text("diffusivity_m2_s")
    expect(audit).to_contain_text("Approval requires")
    inspect()
    dialog.get_by_label("Add thermal properties").check()
    dialog.get_by_label("Conductivity (W/m·K)").fill("1")
    dialog.get_by_label("Specific heat (J/kg·K)").fill("800")
    dialog.get_by_label("Reference temperature").fill("20")
    cite = dialog.get_by_label("Thermal source")
    cite.fill("  ")
    kind = dialog.get_by_label("Thermal data source type")
    assert not kind.evaluate("field => field.validity.valid")
    assert not cite.evaluate("field => field.validity.valid")
    kind.select_option("example")
    cite.fill("Second synthetic test reference")
    click("Apply thermal data")
    expect(audit).to_contain_text("8 checks agree")
    expect(audit.locator("code[title]").first).not_to_have_attribute("title", first)
    click("Project files")
    with page.expect_download() as event:
        click("Download .mechspc")
    saved = json.loads(event.value.path().read_bytes())["payload"]["design"]["stocks"][0]
    assert saved == dict(original, thermal=dict(original["thermal"], reference="Second synthetic test reference"))
    assert not errors, errors
    browser.close()
    print("Changing the thermal citation resets review without altering the glass catalog.")
