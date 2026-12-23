"""Exercise the measured-curve workflow without saving to shared storage."""

import json
import math
import os
import shutil
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--disable-webgl"]
    )
    p = browser.new_page(viewport={"width": 1280, "height": 940}, color_scheme="dark")
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(8500)
    p.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))

    def click(name):
        p.get_by_role("button", name=name, exact=True).click()

    def report():
        with p.expect_download() as event:
            click("Export JSON")
        return json.loads(event.value.path().read_text())

    panel = p.locator(".curve-panel")
    click("Add material")
    p.locator('[name="name"]').fill("Synthetic curve")
    p.locator('[name="density"]').fill("2.7")
    p.locator('[name="price"]').fill("10")
    p.get_by_label("Use temperature curve").check()
    p.locator("textarea").fill("20,10\n20,12")
    expect(p.locator("dialog")).to_contain_text("increasing temperatures")
    p.locator("textarea").fill("")
    click("Load example curve")
    click("Add to comparison")
    expect(panel).to_contain_text("Mean CTE · 15")
    expect(panel).to_contain_text("32000 J/kg")
    p.get_by_label("Thermal plot property").select_option("heat_capacity_j_kgk")
    expect(panel.locator("svg")).to_have_attribute(
        "aria-label", "Specific heat · J/(kg·K) versus temperature"
    )
    result = report()
    row = result["result"]["rows"][-1]
    assert row["movement_um"] == 12 and math.isclose(
        row["movement_u_um"], math.sqrt(132) * 0.02
    )
    p.get_by_label("Temperature change").fill("101")
    expect(panel).to_contain_text("Outside measured range")
    assert report()["result"]["rows"][-1]["movement_um"] is None
    p.get_by_label("Temperature change").fill("40")
    p.get_by_title("Inspect Synthetic curve").click()
    click("Edit material")
    assert "120,12" in p.locator("textarea").input_value()
    p.locator("textarea").fill("20,200\n60,-200")
    click("Update material")
    expect(panel).to_contain_text("40 µm at 40 °C")
    expect(p.locator(".results")).to_contain_text("Drift too high")
    for width in (320, 390, 768, 1280):
        p.set_viewport_size({"width": width, "height": 850})
        assert p.evaluate("document.body.scrollWidth") <= width
    click("Developer")
    click("Parameter sweep")
    click("Run sweep")
    p.get_by_label("Plot metric").select_option("peak_um")
    with p.expect_download() as event:
        click("Export CSV")
    assert "peak_um" in event.value.path().read_text().splitlines()[0]
    assert not errors, errors
    browser.close()
    print("Curve editor, plot, limits, export, mobile and sweep passed")
