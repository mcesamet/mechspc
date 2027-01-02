"""Scope and one-request consent. Both provider endpoints are intercepted locally."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil

from playwright.sync_api import expect, sync_playwright

samples = Path(__file__).resolve().parents[1] / "docs/examples"
url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH") or shutil.which("chromium"),
                                 args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(12000)
    errors, sent = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def provider(route):
        request = route.request
        sent.append(request)
        reply = json.dumps(dict(quantity="temperature" if len(sent) < 3 else "voltage", checks=["unit", "clock"]))
        data = dict(model="mock-3")
        if "api.openai.com" in request.url:
            data.update(choices=[dict(message=dict(content=reply))])
        else:
            data.update(content=[dict(text=reply)])
        route.fulfill(json=data, headers={"Access-Control-Allow-Origin": "*"})

    page.route("https://api.openai.com/**", provider)
    page.route("https://api.anthropic.com/**", provider)
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def download(label):
        with page.expect_download() as event:
            click(label)
        return event.value.path().read_bytes()

    click("Instruments")
    page.get_by_label("Replay capture").set_input_files(samples / "calibration-capture.json")
    expect(page.locator(".source-status")).to_contain_text("Replay complete")
    click("Attach capture to project")
    panel = page.locator(".sharing-options")
    panel.locator("summary").first.click()
    summary = dict(format="mechspc.channel-summary/1", origin="simulated", unit="K", accepted=4,
                   sequence_gaps=0, late=0, unknown_utc=0, missing_u=0)
    raw = download("Download 15-minute MCP grant")
    grant = json.loads(raw)
    assert grant["summary"] == summary and grant["expires_s"] == grant["issued_s"] + 900
    expect(panel).to_contain_text(sha256(raw).hexdigest())
    panel.locator("summary").last.click()
    consent = panel.get_by_label("Allow this single summary request")
    key = panel.get_by_label("Summary API key")
    model = panel.get_by_label("Summary model ID")
    button = panel.get_by_role("button", name="Request mapping suggestion")
    expect(consent).to_be_disabled()
    for idx, name in enumerate(("OpenAI", "Anthropic", "Anthropic")):
        panel.get_by_label("Summary provider").select_option(name)
        model.fill("test-1")
        consent.check()
        key.fill("mock-private-key")
        model.fill("test-2")
        expect(consent).not_to_be_checked()
        expect(key).to_have_value("")
        expect(button).to_be_disabled()
        consent.check()
        key.fill("mock-private-key")
        body = panel.locator("details pre").first.text_content()
        assert len(sent) == idx
        button.click()
        if idx == 2:
            expect(panel.get_by_role("alert")).to_contain_text("did not match")
            expect(panel.get_by_role("status")).to_have_count(0)
            break
        expect(panel.get_by_role("status")).to_contain_text("no mapping applied")
        expect(button).to_be_disabled()
        expect(key).to_have_value("")
        assert len(sent) == idx + 1 and sent[-1].post_data == body
        assert "referer" not in sent[-1].headers and "cookie" not in sent[-1].headers
        assert json.loads(json.loads(body)["messages"][-1]["content"]) == summary
        data = download("Download suggestion record")
        result = json.loads(data)
        assert result["summary"] == summary and result["proposal"]["quantity"] == "temperature"
        assert result["request_sha256"] == sha256(body.encode()).hexdigest()
        assert result["returned_model"] == "mock-3" and result["requested_model"] == "test-2"
        assert not result["applied"] and result["provider"] == name
        for token in ("synthetic-bench", "jacket", "SYNTHETIC-001", "mock-private-key", "18000000000"):
            assert token not in body and token not in data.decode()
        for width in (320, 390, 720, 1200):
            page.set_viewport_size(dict(width=width, height=900))
            assert panel.evaluate("p => p.scrollWidth <= p.clientWidth + 1"), width
        click("Clear suggestion")
    assert len(sent) == 3 and not errors, errors
    consent.check()
    key.fill("mock-private-key")
    panel.locator("summary").last.click()
    expect(key).to_have_value("")
    expect(consent).not_to_be_checked()
    click("Project files")
    data = download("Download .mechspc")
    assert all(k not in data for k in (b"mock-private-key", b"channel-proposal", b"channel-grant", b"mock-3"))
    browser.close()
    print("Scoped summary, provider consent, rejection and retention checks passed")
