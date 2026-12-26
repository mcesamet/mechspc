"""Exercise import, evidence and stale decisions against the running web stack."""

import os
import shutil
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--disable-webgl"]
    )
    p = browser.new_page(color_scheme="dark", viewport={"width": 390, "height": 844})
    p.set_default_timeout(6500)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    analysis = p.locator(".results")
    dialog = p.locator("dialog")
    expect(analysis).to_contain_text("13.74")

    def click(text):
        p.get_by_text(text, exact=True).click()

    def field(name, val):
        dialog.locator(f'[name="{name}"]').fill(val)

    def inspect():
        p.get_by_title("Inspect Demo alloy").click()

    click("Import CSV")
    click("Load example CSV")
    csv = p.get_by_label("CSV data")
    original = csv.input_value()
    csv.fill(original + original.splitlines()[1])
    click("Preview rows")
    expect(dialog).to_contain_text("Duplicate material")
    expect(dialog.get_by_role("button", name="Import 2 materials")).to_be_disabled()
    csv.fill(original)
    click("Preview rows")
    click("Import 2 materials")
    expect(analysis).to_contain_text("Demo alloy")
    inspect()
    click("Edit material")
    p.get_by_label("Use composition ranges").check()
    field("component", "Mg")
    field("low", "1")
    field("high", "2")
    field("balance", "Al")
    expect(dialog).to_contain_text("Al 98–99%")
    p.get_by_label("Add thermal properties").check()
    field("conductivity", "135")
    field("cp", "1000")
    field("thermal_c", "20")
    field("thermal_ref", "Demo record")
    click("Add process step")
    for name, value in dict(operation="Age", performed="2024-01-01", facility="Mill",
                            process_record="Furnace 1", treatment_c="160", treatment_min="120").items():
        field(name, value)
    click("Add certificate")
    for name, value in dict(cert_number="Cert-01", issuer="Lab", issued="2024-01-02",
                            cert_lot="A1", cert_reference="Lab p. 1", cert_digest="a"*64).items():
        field(name, value)
    dialog.locator('[name="cert_property"]').select_option("density")
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth")
    click("Update material")
    expect(analysis).to_contain_text("Thermal diffusivity")
    p.get_by_text("Design limits & costs").click()
    expect(analysis).to_contain_text("Purchase date required")
    purchase = p.get_by_label("Purchase date")
    for day, issue in [
        ("2024-12-31", "Quote not yet valid"),
        ("2025-02-01", "Quote expired"),
        ("2025-01-31", "Within limits"),
    ]:
        purchase.fill(day)
        expect(analysis).to_contain_text(issue)
    expect(analysis).to_contain_text("$36.00")
    p.get_by_label("Require accepted source review").check()
    expect(analysis).to_contain_text("Source review (unreviewed)")
    inspect()
    expect(dialog).to_contain_text("Al (balance) · 98–99%")
    expect(dialog).to_contain_text("160 °C for 120 min")
    expect(dialog).to_contain_text("certificate referenced")
    expect(dialog).to_contain_text("Cert-01")
    p.get_by_text("Source review · unreviewed").click()
    field("author", "Builder")
    field("reviewer", "Builder")
    field("notes", "Example verification")
    dialog.locator("select").select_option("accepted")
    click("Record review")
    expect(dialog).to_contain_text("Reviewer must differ")
    field("reviewer", "ReviewerB")
    token = os.getenv("TEST_REVIEW_TOKEN")
    if token:
        p.get_by_label("Reviewer token").fill(token)
    click("Record review")
    expect(analysis).to_contain_text("Within limits")
    inspect()
    p.get_by_text("Source review · accepted").click()
    if token:
        expect(dialog).to_contain_text("Authenticated reviewer")
        p.get_by_label("Reviewer token").fill(token)
        click("Load authenticated history")
        expect(dialog).to_contain_text("decisions for these exact stock values")
        expect(p.get_by_label("Reviewer token")).to_have_value("")
        assert token not in p.evaluate("JSON.stringify(localStorage)")
    else:
        expect(dialog).to_contain_text("Self-reported reviewer")
    click("Edit material")
    expect(dialog.locator('[name="cert_number"]')).to_have_value("Cert-01")
    expect(dialog.locator('[name="treatment_c"]')).to_have_value("160")
    expect(dialog.locator('[name="quote_valid_until"]')).to_have_value("2025-01-31")
    field("quote_valid_until", "2025-01-30")
    click("Update material")
    expect(analysis).to_contain_text("Source review (stale)")
    expect(analysis).to_contain_text("Quote expired")
    assert p.evaluate("document.body.scrollWidth") <= 390
    assert not errors, errors
    browser.close()
    print("CSV preview, intervals, thermal properties, review and stale edits passed")
