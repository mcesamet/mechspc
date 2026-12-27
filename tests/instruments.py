"""Instrument display and read-only serial lifecycle with synthetic inputs."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=shutil.which("chromium"), args=["--disable-webgl"]
    )
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""Object.defineProperty(navigator,'serial',{value:{requestPort:async()=>({
      open: async()=>{}, close:async()=>{window.closedPort=true},
      readable:new ReadableStream({start(c){
        c.enqueue(new TextEncoder().encode('{"v":1,"device":"fixture","channel":"current","unit":"A","value":3,"seq":1,"t_us":1,"clock":"adc"}\\n'+
        '{"v":1,"device":"fixture","channel":"torque","unit":"Nm","value":0.2,"seq":1,"t_us":1,"clock":"adc"}\\n'));
      }})
    })}});""")
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    expect(page.locator(".results")).to_contain_text("13.74")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Instruments")
    panel = page.locator(".instruments")
    summary = page.locator(".instrument-summary")
    click("Simulate motor")
    expect(summary).to_contain_text("Within tolerance")
    expect(page.locator(".instrument-grid section")).to_have_count(5)
    click("Stop")
    expect(summary).to_contain_text("frozen")
    with page.expect_download() as event:
        click("Export capture")
    doc = json.loads(event.value.path().read_text())
    assert doc["origin"] == "simulated" and len(doc["packets"]) >= 5
    example = Path(__file__).resolve().parents[1] / "docs/examples/instruments.json"
    page.get_by_label("Replay capture").set_input_files(example)
    expect(panel.get_by_role("status")).to_have_text("Replay complete")
    expect(summary).to_contain_text("Outside tolerance · 2480 µs bound")
    expect(summary).to_contain_text("1 sequence gap")
    page.get_by_label("Alignment tolerance").select_option("10000")
    expect(summary).to_contain_text("Within tolerance")
    with page.expect_download() as event:
        click("Export capture")
    assert json.loads(event.value.path().read_text()) == json.loads(example.read_text())
    for width in (360, 390, 660, 1055, 1280):
        page.set_viewport_size(dict(width=width, height=870))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (
            width
        )
    # Feed the Python translator's real output back to the browser.
    root = example.parents[2]
    with tempfile.TemporaryDirectory() as folder:
        mixed = Path(folder) / "industrial.json"
        subprocess.run([
            sys.executable, "-m", "tools.industrial", "docs/examples/industrial.json",
            "--events", "docs/examples/industrial.ndjson", "--output", mixed,
        ], cwd=root, check=True, timeout=10)
        page.get_by_label("Replay capture").set_input_files(mixed)
        expect(summary).to_contain_text("Replay · Gateway input")
        expect(panel.get_by_role("status")).to_have_text("Replay complete")
        expect(summary).to_contain_text("18 packets · 0 invalid · 0 late or duplicate · 2 sequence gaps")
        expect(summary).to_contain_text("Clock alignment unknown")
        expect(page.locator(".instrument-grid section")).to_have_count(6)
        expect(panel).to_contain_text("Position · Encoder")
        expect(panel).to_contain_text("270 deg")
        packets = json.loads(mixed.read_bytes())["packets"]

    # Only the OS file picker is simulated. Exercise growing Blob snapshots.
    page.evaluate("""packets => {
      const header = JSON.stringify({format: "mechspc.stream/1", run: "f".repeat(32), expected_channels: 6}) + "\\n";
      window.current = header + packets.slice(0, 6).map(p => JSON.stringify(p) + "\\n").join("");
      window.nextPart = packets.slice(6).map(p => JSON.stringify(p) + "\\n").join("");
      Object.defineProperty(window, "showOpenFilePicker", {
        configurable: true,
        value: async () => [{getFile: async () => new Blob([window.current])}]
      });
    }""", packets)
    click("Follow gateway")
    expect(panel.get_by_role("status")).to_have_text("Receiving")
    expect(summary).to_contain_text("6 packets")
    expect(summary).to_contain_text("Stale channel")
    expect(page.locator(".instrument-value").first).to_have_text("Stale")
    page.evaluate("window.current += window.nextPart")
    expect(summary).to_contain_text("18 packets")
    page.evaluate("""window.current += JSON.stringify({end:"duration", packets:18}) + "\\n" """)
    expect(panel.get_by_role("status")).to_have_text("Gateway complete")
    with page.expect_download() as event:
        click("Export capture")
    followed = json.loads(event.value.path().read_bytes())
    assert followed["packets"] == packets and followed["expected_channels"] == 6
    page.evaluate("""window.current = window.current.split("\\n").slice(0, 3).join("\\n") + "\\n" """)
    click("Follow gateway")
    expect(panel.get_by_role("status")).to_have_text("Receiving")
    click("Stop")
    expect(panel.get_by_role("status")).to_have_text("Stopped")
    expect(summary).to_contain_text("Incomplete channel set · 2 of 6")
    with page.expect_download() as event:
        click("Export capture")
    with tempfile.TemporaryDirectory() as folder:
        partial = Path(folder) / "partial.json"
        event.value.save_as(partial)
        page.get_by_label("Replay capture").set_input_files(partial)
        expect(panel.get_by_role("status")).to_have_text("Replay complete")
        expect(summary).to_contain_text("Incomplete channel set · 2 of 6")
    page.evaluate("delete window.showOpenFilePicker")
    # Leave the previous session intact if a user cannot open a new one.
    page.evaluate("Object.defineProperty(window, 'showOpenFilePicker', {value: undefined})")
    click("Follow gateway")
    expect(panel.get_by_role("status")).to_contain_text("File access unavailable")
    expect(summary).to_contain_text("2 packets")
    click("Connect serial")
    expect(summary).to_contain_text("Clock alignment unknown")
    expect(summary).to_contain_text("Stale channel")
    expect(page.locator(".instrument-value").first).to_have_text("Stale")
    click("Workbench")
    page.wait_for_function("window.closedPort === true")
    assert not errors, errors
    browser.close()
    print("Industrial translation, live file snapshots, simulation, replay, timing and serial cleanup passed")
