"""Compare the mobile waveform inspector with npTDMS's exported reference table."""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

examples = Path(__file__).resolve().parents[1] / "docs/examples"
fixture = examples / "drive.tdms"
with (examples / "drive.reference.csv").open(encoding="utf-8", newline="") as file:
    reference = list(csv.DictReader(file))

with sync_playwright() as pw, TemporaryDirectory() as scratch:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH") or shutil.which("chromium"),
                                 args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    expect(page.locator(".results")).to_contain_text("13.74")
    page.get_by_role("button", name="Instruments", exact=True).click()
    panel = page.locator(".tdms-study")
    panel.locator("summary").click()
    source = panel.locator('input[type=file]')
    source.set_input_files(fixture)
    expect(panel).to_contain_text("2 segments · 3 channels · 16 samples")
    expect(panel).to_contain_text("6 samples · 2 missing intervals")
    expect(panel).to_contain_text("2026-12-01T12:00:00.125000Z")
    assert panel.locator(".trace-line").get_attribute("d").count("M") == 2
    expect(panel.locator(".trace-gaps")).to_have_count(1)
    slider = panel.get_by_role("slider")
    slider.press("End")
    expect(panel).to_contain_text("291.75 K · segment 2")
    expect(panel).to_contain_text("2026-12-01T12:00:00.132000Z")
    channels = panel.get_by_role("combobox")
    channels.select_option(label="/'Jacket''s A'/'Temperature' · °C")
    expect(panel).to_contain_text("32.5 °C · segment 1")
    expect(panel).to_contain_text("4 samples · 0 missing intervals")
    expect(panel.locator(".trace-gaps")).to_have_count(0)
    channels.select_option(label="/'Drive'/'Speed' · rpm")
    expect(panel).to_contain_text("1400 rpm")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    with page.expect_download() as save:
        panel.get_by_text("Download all waveforms").click()
    destination = Path(scratch) / "waveforms.json"
    save.value.save_as(destination)
    data = json.loads(destination.read_bytes())
    assert data["source_sha256"] == sha256(fixture.read_bytes()).hexdigest()
    assert data["format"] == "mechspc.tdms/1"
    rows = []
    for segment in range(data["segments"]):
        for c in data["channels"]:
            b = c["segments"][segment]
            for i, value in enumerate(b["values"]):
                rows.append((segment + 1, c["group"], c["name"], c["unit"], b["start_us"] + i * c["interval_us"],
                             c["interval_us"], 0 if i else b["gap_before"], value))
    assert rows == [(int(r["segment"]), r["group"], r["channel"], r["unit"], int(r["utc_us"]),
                     int(r["interval_us"]), int(r["gap_before"]), float(r["value"])) for r in reference]
    source.set_input_files(dict(name="short.tdms", mimeType="application/octet-stream", buffer=fixture.read_bytes()[:-1]))
    expect(panel.get_by_role("alert")).to_contain_text("Truncated")
    expect(panel.get_by_text("Download all waveforms")).to_have_count(0)
    source.set_input_files(fixture)
    panel.get_by_text("Close waveforms").click()
    expect(panel.get_by_role("img")).to_have_count(0)
    assert not errors, errors
    browser.close()
