"""Read-only browser test for live Lean and reference-to-design calculations."""

import os, shutil, json
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--disable-webgl"]
    )
    page = browser.new_page(viewport={"width": 390, "height": 840}, color_scheme="dark")
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    page.set_default_timeout(10000)
    lean = page.locator(".lean-check")
    expect(lean).to_contain_text("3 checks agree", timeout=12000)
    lean.locator("summary").click()
    expect(lean).to_contain_text("92/5")
    page.get_by_label("Temperature change").fill("-40")
    expect(lean).to_contain_text("-92/5")

    def mismatch(route):
        response = route.fetch()
        data = response.json()
        data["checks"][0].update(agrees=False, reference=1)
        data["status"] = "mismatch"
        route.fulfill(response=response, json=data)

    page.route("**/api/verify", mismatch, times=1)
    page.get_by_label("Temperature change").fill("35")
    expect(lean).to_contain_text("calculation mismatch")
    expect(lean.locator("[role=alert]")).to_contain_text("Review")
    page.route("**/api/verify", lambda route: route.fulfill(status=503), times=1)
    page.get_by_label("Temperature change").fill("39")
    expect(lean).to_contain_text("unavailable")
    expect(lean).not_to_contain_text("Mismatch")
    page.get_by_label("Temperature change").fill("40")
    expect(lean).to_contain_text("3 checks agree")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Material library")
    click("Browse chemical references")
    box = page.get_by_label("Search references")
    box.fill("PEEK")
    dialog = page.locator("dialog")
    expect(dialog).to_contain_text("C19H12O3")
    click("Chemicals 74174")
    box.fill("7732-18-5")
    expect(dialog).to_contain_text("18.01528")
    click("Mixtures 90")
    box.fill("Air")
    expect(dialog).to_contain_text("75.570% mass")
    click("Polymers 107")
    box.fill("PTFE")
    expect(dialog).to_contain_text("C2F4")
    page.get_by_role("button", name="Use identity").first.click()
    page.get_by_label("Measured density").fill("2.2")
    page.get_by_label("Density source").fill("Synthetic example")
    page.get_by_label("Use ideal").check()
    click("Add reference stock")
    expect(lean).to_contain_text("2 checks agree")
    expect(page.locator(".results")).to_contain_text("Incomplete")
    with page.expect_download() as d:
        click("Export JSON")
    result = json.loads(d.value.path().read_text())
    assert result["design"]["stocks"][-1]["name"] == "PTFE"
    assert abs(result["result"]["rows"][-1]["atomic_pct"]["F"] - 200 / 3) < 1e-9
    assert page.evaluate("document.body.scrollWidth") <= 390
    browser.close()
    print(
        "Lean recalculation, polymer composition, chemicals and mixture percentages passed"
    )
