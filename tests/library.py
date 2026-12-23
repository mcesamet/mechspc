"""Use a disposable stack. This writes two versions of an illustrative alloy."""

import json
import os
import shutil
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
name = f"Demo alloy {uuid4().hex[:8]}"
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--disable-webgl"]
    )
    p = browser.new_page(viewport={"width": 1280, "height": 920})
    p.set_default_timeout(9500)
    errors = []
    p.on("pageerror", lambda error: errors.append(str(error)))
    p.goto(url)
    dialog = p.locator("dialog")
    status = p.get_by_role("status")

    def click(label):
        p.get_by_role("button", name=label, exact=True).click()

    def export():
        with p.expect_download() as download:
            click("Export JSON")
        design = json.loads(download.value.path().read_text())["design"]
        return design["stocks"][design["selected"]]

    def search():
        click("Material library")
        p.get_by_label("Search saved materials").fill(name + " sample mill")

    click("Import CSV")
    click("Load example CSV")
    csv = p.get_by_label("CSV data")
    csv.fill(csv.input_value().replace("Demo alloy", name))
    click("Preview rows")
    click("Import 2 materials")
    expect(p.locator(".results")).to_contain_text(name)
    click("Material library")
    click("Save to library")
    expect(status).to_contain_text("Saved to library · " + name + " v1")
    first = export()
    assert first["library_origin"]["version"] == 1
    p.get_by_title("Inspect " + name).click()
    click("Edit material")
    dialog.locator('[name="price"]').fill("19")
    click("Update material")
    expect(p.locator(".results")).to_contain_text("Purchase date required")
    p.get_by_text("Design limits & costs").click()
    p.get_by_label("Purchase date").fill("2025-01-01")
    expect(p.locator(".results")).to_contain_text("$43.00")
    click("Material library")
    click("Save to library")
    expect(dialog).to_contain_text("Latest library version")
    click("Save as v2")
    expect(status).to_contain_text("Saved to library · " + name + " v2")
    p.reload()
    p.set_viewport_size({"width": 375, "height": 812})
    p.emulate_media(color_scheme="dark")
    search()
    expect(dialog.locator(".stock-result")).to_have_count(1)
    p.get_by_label("Max stock price").fill("15")
    expect(dialog).to_contain_text("No matching materials")
    p.get_by_label("Max stock price").fill("19")
    expect(dialog.locator(".stock-result")).to_have_count(1)
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth")
    click("Add to design")
    expect(status).to_contain_text("Loaded " + name + " v2")
    assert export()["price_usd"] == 19
    search()
    click("Versions")
    rows = dialog.locator(".stock-result")
    expect(rows).to_have_count(2)
    expect(rows.nth(1)).to_contain_text("v1")
    rows.nth(1).get_by_text("Replace in draft").click()
    click("Confirm replacement")
    expect(status).to_contain_text("Loaded " + name + " v1")
    assert export() == first
    assert not errors, errors
    browser.close()
    print(
        "Library persistence, conflict, filtering, version restore and mobile checks passed"
    )
