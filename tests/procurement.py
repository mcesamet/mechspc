"""Supplier comparison, project handoff and opt-in model context on a narrow display."""
import csv
import io
import json
import os
import shutil

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    dialog = page.locator("dialog")
    panel = page.locator(".results")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def download(label):
        with page.expect_download() as event:
            click(label)
        return event.value.path().read_text()

    expect(panel).to_contain_text("13.74")
    click("Import CSV")
    click("Load supplier example")
    click("Preview rows")
    click("Import 2 materials")
    click("Procurement")
    dialog.get_by_label("Batch quantity").fill("7")
    dialog.get_by_label("Total trim").fill("100")
    click("Preview order")
    expect(dialog.get_by_role("alert")).to_contain_text("usable length")
    dialog.get_by_label("Total trim").fill("4")
    click("Preview order")
    expect(dialog).to_contain_text("Mill A · $85.00")
    expect(dialog).to_contain_text("Mill B · $78.00")
    expect(dialog).to_contain_text("15 mm lost")
    expect(dialog).to_contain_text("45 mm left")
    expect(dialog).to_contain_text("Pack terms required")
    assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
    dialog.get_by_label("Shipping per order").fill("6")
    expect(dialog.get_by_text("Apply order to draft")).to_have_count(0)
    click("Preview order")
    expect(dialog).to_contain_text("Mill A · $86.00")
    click("Apply order to draft")
    expect(panel).to_contain_text("$86")
    expect(panel).to_contain_text("Batch cost")
    click("Save revision")
    expect(page.get_by_role("status")).to_have_text("Revision saved")
    click("Exchange")
    design = json.loads(download("Download project"))["design"]
    assert design["quantity"] == 7 and design["stocks"][design["selected"]]["pack"]["shipping_usd"] == 6
    dialog.get_by_text("AI assistance · BYOK").click()
    sent = []

    def capture(route):
        if route.request.method == "POST":
            sent.append(json.loads(route.request.post_data_json["messages"][-1]["content"]))
        route.fulfill(headers={"Access-Control-Allow-Origin":"*", "Access-Control-Allow-Headers":"*"},
                      json={"choices":[{"message":{"content":"Review "+str(len(sent))}}]})

    page.route("https://api.openai.com/**", capture)
    dialog.get_by_label("Model ID").fill("test")
    for index in (1, 2):
        if index == 2:
            dialog.get_by_label("Include selected pack").check()
        dialog.get_by_label("Provider API key").fill("simulated-key")
        click("Send to OpenAI")
        expect(dialog).to_contain_text("Review " + str(index))
    assert "order" not in sent[0] and sent[1]["order"]["cost_usd"] == 86
    assert "Mill A" not in str(sent) and "simulated-key" not in str(sent)
    dialog.get_by_title("Close").click()
    click("Developer")
    click("Parameter sweep")
    click("Run sweep")
    expect(page.locator(".plot")).to_be_visible()
    rows = list(csv.DictReader(io.StringIO(download("Export CSV"))))
    assert all(r["quantity"] == "7" and r["purchased_packs"] == "3"
               and r["cut_loss_mm"] == "15" and r["cost_usd"] == "86" for r in rows) and rows
    assert not errors, errors
    browser.close()
    print("Supplier comparison, batch draft, save, BYOK privacy and sweep export passed")
