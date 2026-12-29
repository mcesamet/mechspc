"""Portable project, diagram, clock evidence and legacy input checks with local solvers."""

import json
import os
from pathlib import Path
import shutil
from playwright.sync_api import expect, sync_playwright

examples = Path(__file__).resolve().parents[1] / "docs/examples"
url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark")
    page.set_default_timeout(12000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append((r.url, r.post_data or "")) if r.method == "POST" else None)
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")
    dialog = page.locator("dialog")
    upload = dialog.get_by_label("Open a project or existing JSON")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def sizes():
        for width in (320, 390, 475, 720, 900, 1055, 1152, 1280, 1440, 390):
            page.set_viewport_size(dict(width=width, height=844))
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), width
            if dialog.is_visible():
                assert dialog.evaluate("d=>d.scrollWidth<=d.clientWidth+1"), width

    def supply(raw):
        upload.set_input_files({"name": "edited.mechspc", "mimeType": "application/json", "buffer": raw})

    def download():
        with page.expect_download() as event:
            click("Download .mechspc")
        assert event.value.suggested_filename.endswith(".mechspc")
        return event.value.path().read_bytes()

    click("Developer")
    click("Architecture")
    expect(page.locator(".architecture-nodes button")).to_have_count(16)
    page.locator(".architecture-nodes").get_by_text("Verification API").click()
    detail = page.locator("#component-detail")
    expect(detail).to_contain_text("authenticated arithmetic")
    detail.get_by_text("From Instruments").click()
    expect(detail).to_contain_text("checksum")
    sizes()
    click("Instruments")
    page.get_by_label("Replay capture").set_input_files(examples / "clock-study.json")
    expect(page.locator(".instrument-summary")).to_contain_text("Within tolerance · 381 µs bound")
    expect(page.locator(".clock-row")).to_have_count(2)
    expect(page.locator(".clock-row").first).to_contain_text("+34 ± 34 µs")
    expect(page.locator(".clock-row").last).to_contain_text("+281 ± 100 µs")
    expect(page.locator(".instrument-grid")).to_contain_text("peak-to-peak jitter 4 µs")
    expect(page.locator(".instrument-grid")).to_contain_text("Rate correction -100 ppb")
    click("Check timing with Lean")
    lean = page.locator(".lean-check")
    expect(lean).to_contain_text("6 checks agree")
    expect(lean).to_contain_text("Lean 4.37.1")
    expect(lean).to_contain_text("Arithmetic review · Pending")
    with page.expect_download() as event:
        click("Download verification")
    checked = json.loads(event.value.path().read_bytes())
    assert checked["input"]["bound_us"] == 381
    assert checked["verification"]["status"] == "agree"
    assert checked["verification"]["relative_tolerance"] == 0
    # Inspecting an earlier observation only changes the plot. Review and
    # export must remain bound to the complete capture and its latest pair.
    page.locator(".instrument-trace").first.get_by_role("button", name="Inspect samples").click()
    page.locator(".trace-inspector").get_by_role("slider").press("Home")
    page.get_by_label("Plot window").select_option("1000000")
    expect(lean).to_contain_text("6 checks agree")
    with page.expect_download() as event:
        click("Download verification")
    assert json.loads(event.value.path().read_bytes()) == checked
    page.get_by_label("Alignment tolerance").select_option("100")
    expect(lean).to_have_count(0)
    click("Check timing with Lean")
    expect(lean).to_contain_text("6 checks agree")
    expect(lean).to_contain_text("Approval requires")
    expect(page.locator(".instrument-summary")).to_contain_text("Outside tolerance")

    # A one-frame replay starts and stops in the same render. The previous
    # download, review and evidence ID must disappear even if the bound repeats.
    single = json.loads((examples / "clock-study.json").read_bytes())
    single["packets"] = single["packets"][:2]
    reading = json.loads(single["packets"][0]["raw"])
    reading["t_us"] += 4700
    previous = checked
    for value in (2456, 2457):
        reading["value"] = value
        single["packets"][0]["raw"] = json.dumps(reading)
        page.get_by_label("Replay capture").set_input_files({
            "name": "single.json", "mimeType": "application/json", "buffer": json.dumps(single).encode()
        })
        expect(page.locator(".instrument-value").first).to_contain_text(str(value))
        expect(page.locator(".instrument-summary")).to_contain_text("4587 µs bound")
        expect(lean).to_have_count(0)
        expect(page.locator(".calculation-review")).to_have_count(0)
        click("Check timing with Lean")
        expect(lean).to_contain_text("6 checks agree")
        with page.expect_download() as event:
            click("Download verification")
        current = json.loads(event.value.path().read_bytes())
        assert current["input"]["bound_us"] == 4587
        assert current["input"]["capture_sha256"] != previous["input"]["capture_sha256"]
        assert current["verification"]["evidence_id"] != previous["verification"]["evidence_id"]
        previous = current
    page.get_by_label("Replay capture").set_input_files(examples / "clock-study.json")
    expect(page.locator(".instrument-summary")).to_contain_text("381 µs bound")
    page.get_by_label("Alignment tolerance").select_option("1000")
    click("Attach capture to project")
    click("Radio & power")
    page.locator(".mission summary").first.click()
    page.get_by_label("Open mission JSON").set_input_files(examples / "mission.json")
    click("Replace workbench and link")
    page.get_by_label("Mission name").fill("Orbital test 42")
    page.get_by_label("Slant range", exact=True).fill("1290")
    click("Workbench")
    click("Project files")
    sizes()
    dialog.get_by_label("Project file name").fill("Test/Project")
    original = download()
    project = json.loads(original)
    assert project["format"] == "mechspc.project/2" and len(project["sha256"]) == 64
    payload = project["payload"]
    assert set(payload) == {"design", "radio", "mission", "capture"}
    assert payload["mission"]["name"] == "Orbital test 42"
    assert payload["radio"]["range_km"] == 1290
    assert payload["capture"]["recording"] == json.loads((examples / "clock-study.json").read_bytes())
    assert "result" not in payload and "verification" not in payload
    assert all("Supply B" not in body and '"raw":' not in body for _, body in requests)
    assert any(path.endswith("/api/verify-timing") for path, _ in requests)
    dialog.get_by_label("Include attached capture").uncheck()
    dialog.get_by_label("Include radio").uncheck()
    assert set(json.loads(download())["payload"]) == {"design"}
    dialog.get_by_title("Close").click()
    page.get_by_label("Temperature change").fill("77")
    click("Project files")
    for raw, message in [
        (original.replace(b"Orbital test 42", b"Orbital test 43"), "checksum mismatch"),
        (original.replace(b"project/2", b"project/8"), "Unrecognized"),
        (original.replace(b'"sha256":', b'"sha256":"a","sha\\u003256":'), "Duplicate"),
        (b'{"design":{"name":"Broken"}}', "required"),
        (b'{"design":{"name":1e999}}', "Invalid project number"),
        (b" " * 8000001, "exceeds 8 MB"),
    ]:
        supply(raw)
        expect(dialog.get_by_role("alert")).to_contain_text(message)
        expect(dialog.get_by_text("Apply to workspace")).to_have_count(0)
        expect(page.get_by_label("Temperature change")).to_have_value("77")
    supply(original)
    expect(dialog).to_contain_text("Version 2 · checksum verified")
    expect(dialog).to_contain_text("2 channels · 0 invalid · 1 late")
    click("Apply to workspace")
    expect(page.get_by_label("Slant range", exact=True)).to_have_value("1290")
    page.locator(".mission summary").first.click()
    expect(page.get_by_label("Mission name")).to_have_value("Orbital test 42")
    click("Preview mission")
    expect(page.locator(".mission-results")).to_contain_text("Orbital test 42")
    click("Instruments")
    expect(page.locator(".instrument-summary")).to_contain_text("381 µs bound")
    expect(page.get_by_text("Project capture · frozen")).to_be_visible()
    click("Check timing with Lean")
    expect(lean).to_contain_text("6 checks agree")
    with page.expect_download() as event:
        click("Download verification")
    assert json.loads(event.value.path().read_bytes())["verification"] == checked["verification"]
    click("Project files")
    supply(json.dumps({"design": payload["design"]}).encode())
    expect(dialog).to_contain_text("will be cleared")
    click("Apply to workspace")
    click("Project files")
    expect(dialog.get_by_label("Include attached capture")).to_have_count(0)
    expect(dialog.get_by_label("Include radio")).to_have_count(0)
    expect(dialog.get_by_label("Include mission")).to_have_count(0)
    dialog.get_by_title("Close").click()
    click("Radio & power")
    expect(page.get_by_label("Slant range", exact=True)).to_have_value("1200")
    click("Workbench")
    click("Project files")
    for old, label in [
        (payload["design"], "Design JSON"),
        ({"format": "mechspc.project/1", "design": payload["design"]}, "Design JSON"),
        ({"design": payload["design"], "verification": {"status": "forged"}}, "Design JSON"),
        ({"scenario": payload["radio"], "budget": {"bus_w": -1}}, "Radio JSON"),
        (json.loads((examples / "mission.json").read_bytes()), "Mission JSON"),
        (payload["capture"]["recording"], "Capture · default"),
    ]:
        supply(json.dumps(old).encode())
        expect(dialog.locator(".project-preview")).to_contain_text(label)
        expect(dialog).not_to_contain_text("forged")
        click("Cancel preview")
    assert not errors, errors
    browser.close()
    print("Architecture, multi-rate timing, legacy project recovery, checksum and transfer limits passed")
