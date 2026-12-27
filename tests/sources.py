"""Property review, opt-in AI context, mixed units and bench replay on mobile."""
from pathlib import Path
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

    examples = Path(__file__).resolve().parents[1] / "docs/examples"

    def load(kind, name):
        click("Exchange")
        dialog.get_by_label("Import format").select_option(kind)
        dialog.get_by_label("Exchange data").fill((examples / name).read_text())
        click("Preview import")
        click("Apply to draft")

    expect(panel).to_contain_text("13.74")
    load("evidence", "property-evidence.json")
    expect(panel).to_contain_text("Review density sources")
    click("Exchange")
    dialog.get_by_text("Compare sources").click()
    expect(dialog).to_contain_text("intervals do not overlap")
    reason = dialog.get_by_label("Reason for selecting record 2")
    reason.fill("Example")
    click("Preview record 2")
    expect(dialog.get_by_text("Apply to draft")).to_be_visible()
    reason.fill("Latest synthetic trial")
    expect(dialog.get_by_text("Apply to draft")).to_have_count(0)
    click("Preview record 2")
    click("Apply to draft")
    expect(panel).to_contain_text("14.25")
    expect(panel).not_to_contain_text("Review density sources")
    click("Exchange")
    assert len(json.loads(download("Export property evidence"))["readings"]) == 2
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
            dialog.get_by_label("Compare property sources with AI").check()
        dialog.get_by_label("Provider API key").fill("simulated-key")
        click("Send to OpenAI")
        expect(dialog).to_contain_text("Review " + str(index))
    assert "evidence" not in sent[0] and "Synthetic mill" not in str(sent[0])
    assert sent[1]["evidence"]["comparison"][0]["resolved"]
    dialog.get_by_label("Import format").select_option("materials")
    page.route("https://raw.githubusercontent.com/**", lambda route: route.fulfill(
        headers={"Access-Control-Allow-Origin":"*"}, json={"elements":[]}))
    click("Fetch element")
    expect(dialog).to_contain_text("checksum mismatch")
    dialog.get_by_title("Close").click()
    load("series", "temperature-series.csv")
    expect(panel).to_contain_text("8.0")

    page.reload()
    page.get_by_text("Glass library").click()
    page.get_by_label("Search glass").fill("bk7")
    page.get_by_role("checkbox").check()
    page.get_by_label("Add N-BK7").click()
    expect(page.locator(".spectrum")).to_contain_text("681.43")
    click("Camera and bench")
    click("Add plate")
    dialog.locator("[name=glass0]").select_option("N-BK7")
    dialog.get_by_label("Record bench readings").check()
    dialog.locator("[name=target]").select_option("focus_d_um")
    for name, value in dict(t0="2", u0=".02", instrument="Simulated", calibration="Synthetic",
                            scale="1", zero="1", cal_u=".2", readings="1363,1364,1365").items():
        dialog.locator(f"[name={name}]").fill(value)
    click("Preview analysis")
    expect(dialog).to_contain_text("Corrected mean 1363")
    assert dialog.evaluate("d => d.scrollWidth <= d.clientWidth + 1")
    click("Apply analysis to draft")
    expect(panel).to_contain_text("Bench · compared")
    page.get_by_label("Thickness").fill("3")
    expect(panel).to_contain_text("Bench · stale")
    expect(panel).not_to_contain_text("Corrected mean")
    for name in ("camera-stack.json", "spacer-bench.json"):
        load("project", name)
        expect(panel).to_contain_text("Bench · compared")
    assert not errors, errors
    browser.close()
    print("Source selection, opt-in AI, checksums, series and bench replay passed")
