"""Exercise local archive recovery, project scope and exact downloadable evidence."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

examples = Path(__file__).resolve().parents[1] / "docs/examples"
url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")

with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    root = Path(folder)
    run = root / "test.mechspc-run"
    original = (examples / "industrial.ndjson").read_bytes().splitlines(keepends=True)
    subprocess.run([sys.executable, "-m", "tools.industrial", examples / "industrial.json",
                    "--events", examples / "industrial.ndjson", "--archive", run], check=True)
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844}, color_scheme="dark")
    page.set_default_timeout(10000)
    errors, posts = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def download(label):
        with page.expect_download() as result:
            click(label)
        return result.value.path().read_bytes()

    click("Instruments")
    panel = page.locator(".run-study")
    panel.locator("summary").click()
    choose = panel.get_by_label("Local run archive")
    inspect = panel.get_by_role("button", name="Inspect window")
    choose.set_input_files(run)
    expect(panel).to_contain_text("12 frames · 18 packets")
    expect(panel).to_contain_text("Index checked")
    click("Verify all blocks")
    expect(panel).to_contain_text("All complete blocks verified")
    panel.get_by_label("Start (ms)").fill("200")
    panel.get_by_label("End (ms, exclusive)").fill("400")
    posts.clear()
    inspect.click()
    expect(panel).to_contain_text("4 frames · 6 packets")
    for width in (320, 390, 720, 1024, 1290):
        page.set_viewport_size({"width": width, "height": 960})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
    capture = download("Download window")
    source = download("Export source events")
    receipt = json.loads(download("Download receipt"))
    assert source == b"".join(original[4:8])
    assert receipt["events_sha256"] == sha256(source).hexdigest()
    assert receipt["capture_sha256"] == sha256(capture).hexdigest()
    assert receipt["origin_ms"] == 201 and receipt["packets"] == 6
    assert [p["elapsed_ms"] for p in json.loads(capture)["packets"]] == [0, 0, 1, 1, 2, 3]
    click("Replay window")
    expect(page.locator(".instruments [role=status]")).to_have_text("Replay complete")
    assert download("Export capture") == capture
    click("Open frozen window")
    expect(page.locator(".instruments [role=status]")).to_have_text("Archive window · frozen")
    assert download("Export capture") == capture
    click("Attach capture to project")
    panel.get_by_label("End (ms, exclusive)").fill("202")
    expect(panel.get_by_role("button", name="Replay window")).to_have_count(0)
    inspect.click()
    click("Open frozen window")
    expect(page.locator(".instrument-summary")).to_contain_text("Incomplete channel set · 2 of 6")
    expect(page.locator(".instruments")).to_contain_text("Project attachment · 6 packets")
    assert not posts, posts

    def load(data):
        choose.set_input_files({"name": run.name, "mimeType": "application/octet-stream", "buffer": data})

    data = run.read_bytes()
    load(data[:data.rindex(b'[{"end"') + 9])
    expect(panel).to_contain_text("Excluded tail of 9 bytes")
    expect(inspect).to_be_disabled()
    panel.get_by_label("Recover complete blocks only").check()
    inspect.click()
    recovered = json.loads(download("Download receipt"))
    assert recovered["end"] == "interrupted" and recovered["ignored_bytes"] == 9
    load(data.replace(b"2150", b"2160", 1))
    expect(panel).to_contain_text("End of input")
    click("Verify all blocks")
    expect(panel.get_by_role("alert")).to_contain_text("Checksum mismatch")
    expect(panel.get_by_role("button", name="Open frozen window")).to_have_count(0)
    click("Close archive")
    expect(choose).to_have_value("")
    expect(inspect).to_have_count(0)
    load(b"invalid")
    expect(panel.get_by_role("alert")).to_contain_text("Invalid archive index")
    expect(panel.get_by_role("button", name="Verify all blocks")).to_have_count(0)
    click("Workbench")
    click("Project files")
    project = download("Download .mechspc")
    assert json.loads(project)["payload"]["capture"]["recording"] == json.loads(capture)
    assert b"registers" not in project and receipt["run"].encode() not in project
    assert not errors, errors
    browser.close()
    print("Archive verification, replay, byte-exact downloads, recovery and project isolation passed")
