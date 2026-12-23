"""Developer workflow smoke test. Leaves the revision database untouched."""

import json
import os
import shutil
from playwright.sync_api import sync_playwright, expect

url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--enable-unsafe-swiftshader"]
    )
    page = browser.new_page(color_scheme="dark")
    page.set_default_timeout(12000)
    failures = []
    page.on("pageerror", lambda e: failures.append(str(e)))
    page.goto(url)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.get_by_title("Use light theme").click()
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.get_by_title("Use dark theme").click()
    page.emulate_media(color_scheme="light")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    click("Developer")
    expect(page.locator(".audit").first).to_contain_text("+6.6")
    with page.expect_download() as event:
        click("Report")
    report = json.loads(event.value.path().read_text())
    assert report["result"]["rows"][1]["margins"][1] == -31
    assert report["result"]["equation_register"]["fields"]["mass_g"]["id"] == "physics.mass"
    click("Equations")
    page.get_by_label("Search equations").fill("doppler_hz")
    expect(page.locator(".equations details")).to_have_count(1)
    page.locator(".equations summary").click()
    expect(page.locator(".equations details")).to_contain_text("Physics.recession")
    page.get_by_label("Search equations").fill("sensible_j_kg")
    page.locator(".equations summary").click()
    expect(page.locator(".equations details")).to_contain_text("thermal.csv column 16")
    click("Parameter sweep")
    click("Run sweep")
    expect(page.locator(".plot")).to_contain_text("21 of 33")
    with page.expect_download() as event:
        click("Export CSV")
    lines = event.value.path().read_text().splitlines()
    assert len(lines) == 34 and lines[0].startswith("delta_k,")
    page.get_by_label("Selected sample").fill("32")
    click("Apply sample")
    expect(page.get_by_label("Temperature change")).to_have_value("80")
    click("Developer")
    click("API console")
    editor = page.get_by_label("Request JSON")
    editor.fill("{")
    click("Validate & run")
    expect(page.locator(".console").get_by_role("alert")).to_contain_text("SyntaxError")
    expect(page.get_by_role("button", name="Apply to workbench")).to_be_disabled()
    editor.fill(
        json.dumps(
            {
                "inner_mm": 32,
                **{k: v for k, v in report["design"].items() if k != "inner_mm"},
            }
        )
    )
    click("Validate & run")
    expect(page.locator(".console").get_by_role("alert")).to_contain_text(
        "Inner diameter"
    )
    editor.fill(json.dumps(report))
    click("Validate & run")
    expect(page.get_by_role("button", name="Apply to workbench")).to_be_enabled()
    click("Research")
    expect(page.locator(".methods article")).to_have_count(15)
    page.get_by_label("Search research").fill("CALPHAD")
    expect(page.locator(".methods article")).to_have_count(1)
    page.get_by_label("Integration effort").select_option("Low")
    expect(page.locator(".research")).to_contain_text("No matching methods")
    click("API console")
    click("Apply to workbench")
    expect(page.get_by_label("Temperature change")).to_have_value("40")
    page.set_viewport_size(dict(width=375, height=850))
    for name in (
        "Developer",
        "Parameter sweep",
        "API console",
        "Research",
        "Workbench",
    ):
        click(name)
        assert page.evaluate("document.body.scrollWidth") <= 375, name
    assert not failures, failures
    browser.close()
    print(
        "Themes, margins, sweeps, exports, console validation, draft replay, research and mobile layout passed"
    )
