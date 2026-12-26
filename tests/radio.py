"""Numerical and interaction checks for the Rust radio service via Next.js."""

import json
import math
import os
import shutil
from playwright.sync_api import sync_playwright, expect

url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--enable-unsafe-swiftshader"]
    )
    page = browser.new_page(
        viewport={"width": 1390, "height": 970}, color_scheme="dark"
    )
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")

    def open_radio():
        page.get_by_role("button", name="Radio & power").click()
        expect(page.locator(".rf-summary")).to_be_visible()

    def report():
        with page.expect_download() as event:
            page.get_by_text("Export link").click()
        return json.loads(event.value.path().read_text())

    open_radio()
    lean = page.locator(".rf .lean-check")
    expect(lean).to_contain_text("15 checks agree")
    lean.locator("summary").click()
    expect(lean).to_contain_text("Absolute error")
    expect(lean).to_contain_text("current_a")
    lean.get_by_text("Save radio check").click()
    with page.expect_download() as saved:
        lean.get_by_text("Download verification").click()
    snapshot = json.loads(saved.value.path().read_text())
    assert snapshot["verification"]["status"] == "agree"
    assert len(snapshot["errors"]) == 15 and snapshot["experimental_validation"] == "unverified"
    assert snapshot["input"]["budget"]["current_a"] == .75
    page.reload()
    open_radio()
    expect(lean).to_contain_text("15 checks agree")
    lean.locator("summary").click()
    expect(lean).to_contain_text(snapshot["created"])
    page.route("**/api/verify-radio", lambda r: r.fulfill(status=409, json={}))
    page.get_by_label("Slant range", exact=True).fill("1201")
    expect(lean).to_contain_text("revision conflict")
    expect(lean).not_to_contain_text("15 checks agree")
    page.unroute("**/api/verify-radio")
    page.get_by_label("Slant range", exact=True).fill("1200")
    expect(lean).to_contain_text("15 checks agree")
    lean.locator("summary").click()
    first = report()
    b = first["budget"]
    assert first["solver"] == "free-space-3"
    assert len(first["curve"]) == 61
    assert math.isclose(b["energy_wh"], 0.8)
    assert math.isclose(b["wavelength_m"], 299792458 / 2.2e9)
    assert math.isclose(
        b["received_dbm"],
        10 * math.log10(2000)
        + 25
        - 20 * math.log10(4 * math.pi * 1200000 / b["wavelength_m"]),
    )
    assert b["doppler_hz"] < 0
    print("RF reference", b, flush=True)
    if os.getenv("SCREENSHOT"):
        page.screenshot(path=os.environ["SCREENSHOT"], full_page=True)
    page.get_by_text("Wave physics", exact=True).click()
    page.get_by_label("Sample phase index").fill("1.5")
    assert math.isclose(report()["budget"]["medium_wavelength_m"], b["wavelength_m"] / 1.5)
    page.get_by_label("Slant range", exact=True).fill("0.001")
    expect(page.locator(".rf-summary")).to_contain_text("Inside far-field")
    page.get_by_label("Slant range", exact=True).fill("2400")
    second = report()
    assert math.isclose(
        b["margin_db"] - second["budget"]["margin_db"], 20 * math.log10(2)
    )
    page.get_by_label("Pulse roll-off").fill("0.5")
    page.get_by_label("Bit rate").fill("400")
    expect(page.locator(".rf-summary")).to_contain_text("Insufficient bandwidth")
    page.get_by_label("Slant range", exact=True).fill("1000000000")
    for issue in ("Insufficient bandwidth", "Above capacity", "Margin deficit"):
        expect(page.locator(".rf-summary")).to_contain_text(issue)
    page.get_by_label("Slant range", exact=True).fill("2400")
    page.get_by_label("Channel width").fill("600")
    assert report()["budget"]["bandwidth_ok"]
    page.get_by_text("Electronics", exact=True).click()
    page.get_by_label("PA efficiency").fill("0")
    expect(page.locator(".rf [role=alert]")).to_contain_text("PA efficiency")
    expect(page.get_by_text("Export link")).to_be_disabled()
    page.get_by_label("PA efficiency").fill("50")
    page.get_by_label("Resistive load").fill("100")
    changed = report()
    assert math.isclose(changed["budget"]["vswr"], 2.0)
    assert changed["budget"]["bus_w"] == 5.0
    page.reload()
    open_radio()
    expect(page.get_by_label("Slant range", exact=True)).to_have_value("2400")
    page.get_by_text("Reset link").click()
    expect(page.get_by_label("Slant range", exact=True)).to_have_value("1200")
    for width in (320, 375, 768, 1051, 1280):
        page.set_viewport_size({"width": width, "height": 850})
        assert page.evaluate("document.body.scrollWidth") <= width, width
    for changes in [
        dict(tx_w=1e5, overhead_w=1e-15, efficiency_pct=100, duration_min=0),
        dict(tx_w=1e-6, efficiency_pct=math.nextafter(100, 0), overhead_w=0),
        dict(range_km=1e9, frequency_mhz=1e5, radial_kms=-100, voltage_v=.01,
             efficiency_pct=.01, load_ohm=.01, line_ohm=1e6, duration_min=1440),
    ]:
        variant = {**first["scenario"], **changes}
        actual = page.request.post(url + "/api/radio", data=variant).json()
        evidence = page.request.post(url + "/api/verify-radio", data=actual).json()
        assert evidence["status"] == "agree", evidence
    for field, value in [("tx_w", 0), ("noise_k", -1), ("phase_index", 0), ("aperture_m", -1), ("channel_khz", 0), ("rolloff", 2), ("unknown", 0)]:
        bad = {**first["scenario"], field: value}
        assert page.request.post(url + "/api/radio", data=bad).status == 422
    assert not errors, errors
    browser.close()
    print("RF, DC, invalid inputs, mobile and browser persistence passed")
