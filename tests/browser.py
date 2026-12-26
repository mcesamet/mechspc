"""Run against a local test stack. Adds one example revision."""

import json
import os
import shutil
from playwright.sync_api import sync_playwright, expect

url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
with sync_playwright() as pw:
    for graphics in (True, False):
        browser = pw.chromium.launch(
            executable_path=shutil.which("chromium"),
            args=["--enable-unsafe-swiftshader" if graphics else "--disable-webgl"],
        )
        p = browser.new_page()
        p.set_default_timeout(8000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(url)
        panel = p.locator(".results")
        expect(panel).to_contain_text("13.74")
        if not graphics:
            expect(p.locator(".section")).to_be_visible()
            assert not errors, errors
            browser.close()
            print("Graphics fallback passed")
            continue
        expect(p.locator("canvas")).to_be_visible()
        p.get_by_title("Zoom in").click()
        p.get_by_title("Reset orientation").click()
        p.get_by_text("Save revision").click()
        expect(p.get_by_role("status")).to_have_text("Revision saved")
        p.get_by_label("Temperature change").fill("60")
        expect(panel).to_contain_text("27.6")
        p.get_by_label("Inner diameter").fill("32")
        expect(panel).to_contain_text("less than")
        expect(p.get_by_text("Save revision")).to_be_disabled()
        def archived_snapshots(route):
            response = route.fetch()
            saved = response.json()[0]
            legacy = json.loads(json.dumps(saved))
            legacy["id"] = "legacy"
            del legacy["result"]["equation_register"]
            del legacy["verification"]
            stale = json.loads(json.dumps(saved))
            stale["id"] = "stale"
            stale["result"]["equation_register"]["revision"] = "old"
            route.fulfill(response=response, json=[saved, legacy, stale])

        p.route("**/api/revisions", archived_snapshots)
        p.get_by_text("History").click()
        expect(p.locator(".revision").first).to_contain_text("Current equation revision")
        expect(p.locator(".revision").first).to_contain_text("Saved Lean check · partial")
        expect(p.locator(".revision").nth(1)).to_contain_text("Saved Lean check · unrecorded")
        expect(p.locator(".revision").nth(1)).to_contain_text("Equation revision unknown")
        expect(p.locator(".revision").nth(2)).to_contain_text("Stale equation revision")
        p.unroute("**/api/revisions", archived_snapshots)
        p.locator(".revision button").first.click()
        expect(panel).to_contain_text("18.4")
        p.get_by_role("radio", name="Polymer").check()
        expect(panel).to_contain_text("56.0")
        p.get_by_text("Add material").click()
        p.locator('[name="name"]').fill("Binary example")
        p.locator('[name="density"]').fill("2")
        for i, name in enumerate(["X", "Y"]):
            p.get_by_text("Add element").click()
            fields = p.locator(".mix").nth(i).locator("input")
            for j, value in enumerate([name, "50", str(10 * (i + 1))]):
                fields.nth(j).fill(value)
        p.get_by_text("Add to comparison").click()
        expect(panel).to_contain_text("Incomplete")
        p.get_by_title("Inspect Binary example").click()
        expect(p.locator("dialog")).to_contain_text("66.67% atomic")
        p.get_by_text("Edit material").click()
        p.locator('[name="cte"]').fill("10")
        p.locator('[name="price"]').fill("0")
        p.get_by_label("Include a traceable stock record").check()
        for field, value in {
            "source": "Example data sheet", "grade": "Sample 42",
            "condition": "Annealed", "reference": "Rev 2, page 15",
            "supplier": "Example Metals", "lot": "M-227", "quote_date": "2024-02-29",
        }.items():
            p.locator(f'[name="{field}"]').fill(value)
        p.get_by_text("Density evidence", exact=True).click()
        for field, value in {
            "citation": "Density report p. 4", "method": "Displacement",
            "conditions": "20 C", "license": "Example use", "u": "0.01",
        }.items():
            p.locator(f'[name="density_{field}"]').fill(value)
        p.get_by_text("Update material").click()
        expect(panel).to_contain_text("0.05089 g")
        expect(panel).to_contain_text("$24.00")
        with p.expect_download() as event:
            p.get_by_text("Export JSON").click()
        data = json.loads(event.value.path().read_text())
        assert data["result"]["rows"][-1]["movement_um"] == 8
        assert data["design"]["stocks"][-1]["provenance"]["lot"] == "M-227"
        assert data["design"]["stocks"][-1]["provenance"]["density"]["method"] == "Displacement"
        p.get_by_title("Inspect Binary example").click()
        expect(p.locator("dialog")).to_contain_text("Density report p. 4")
        expect(p.locator("dialog")).to_contain_text("Rev 2, page 15")
        p.get_by_text("Edit material").click()
        expect(p.locator('[name="lot"]')).to_have_value("M-227")
        p.get_by_title("Close", exact=True).click()
        p.get_by_text("Glass library").click()
        p.get_by_label("Search glass").fill("bk7")
        p.get_by_role("checkbox").check()
        p.get_by_label("Add N-BK7").click()
        expect(p.locator(".spectrum")).to_contain_text("681.43")
        expect(panel).to_contain_text("0.568")
        p.get_by_text("Set price").click()
        p.locator('[name="quote"]').fill("17")
        p.get_by_text("Update price").click()
        expect(panel).to_contain_text("$41.00")
        p.get_by_label("Temperature change").fill("51")
        expect(panel).to_contain_text("Outside CTE range")
        p.get_by_label("Temperature change").fill("40")
        expect(panel).to_contain_text("0.568")
        p.get_by_label("Thickness").fill("3")
        p.get_by_role("button", name="Spacer", exact=True).click()
        expect(p.get_by_label("Inner diameter")).to_have_value("24")
        p.get_by_role("button", name="Window", exact=True).click()
        expect(p.get_by_label("Thickness")).to_have_value("3")
        expect(panel).to_contain_text("0.852")
        p.get_by_text("Add material").click()
        p.get_by_text("Add element").click()
        p.locator(".mix input").first.fill("Al")
        expect(p.locator(".mix input").last).to_have_value("26.9815384")
        p.get_by_title("Close", exact=True).click()
        p.set_viewport_size({"width": 390, "height": 844})
        assert p.evaluate("document.body.scrollWidth") <= 390
        assert not errors, errors
        browser.close()
        print(
            "Comparison, editing, chemistry, history, export, glass catalog, optics, thermal range and mobile width passed"
        )
