"""Instrument display and read-only serial lifecycle with synthetic inputs."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright


def check_trace_windows(page, click, panel, summary):
    epoch = 1_800_000_000_000_000

    def packet(channel, i, value, event="edge-1"):
        reading = dict(
            v=1, device="Bench", channel=channel, unit="V", value=value,
            seq=i + int(i >= 22), t_us=i * 1000, clock="adc",
            sync=dict(method="trigger", reference="rig", event=event, anchor_us=0,
                      utc_us=epoch, rate_ppb=0, residual_ppb=0, uncertainty_us=2,
                      valid_for_us=3_000_000),
        )
        return dict(raw=json.dumps(reading), elapsed_ms=0, received_us=epoch + 2_500_000)

    def load(data):
        page.get_by_label("Replay capture").set_input_files({
            "name": "traces.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()
        })
        expect(panel.get_by_role("status")).to_have_text("Replay complete")

    # A slow instrument stops, a fast one spikes before the first refresh,
    # a sequence is skipped and a delayed duplicate carries an extreme value.
    packets = [packet("Monitor", 0, 3)]
    packets.extend(packet("Fast", i, 400 if i == 35 else 20) for i in range(2400))
    packets.append(packet("Fast", 89, -800))
    packets.append(dict(raw="bad line", elapsed_ms=0, received_us=epoch + 2_500_000))
    data = dict(format="mechspc.capture/1", origin="serial", packets=packets)
    load(data)
    expect(summary).to_contain_text("2403 packets · 1 invalid · 1 late or duplicate · 1 sequence gap")
    expect(summary).to_contain_text("Shared corrected time axis · 2.399 s")
    fast = panel.locator(".instrument-grid section").last
    slow = panel.locator(".instrument-grid section").first
    plot = fast.locator(".instrument-trace svg")
    expect(plot).to_have_attribute("data-samples", "2400")
    assert 1 < int(plot.get_attribute("data-vertices")) <= 384
    expect(fast.locator("figcaption")).to_contain_text("20 to 400 V")
    expect(fast.locator(".trace-gaps")).to_have_count(1)
    assert fast.locator(".trace-line").get_attribute("d").count("M") == 2
    expect(fast.locator(".channel-loss")).to_contain_text("1 gap · 1 late or duplicate")
    expect(slow.locator("svg circle")).to_be_visible()
    fast.get_by_role("button", name="Inspect samples").click()
    inspector = fast.locator(".trace-inspector")
    expect(inspector).to_contain_text("#2400 · 20 V")
    inspector.get_by_role("button", name="Maximum").click()
    expect(inspector).to_contain_text("#36 · 400 V")
    expect(inspector).to_contain_text("1800000000035000 ± 2 µs UTC")
    inspector.get_by_role("slider").press("ArrowLeft")
    expect(inspector).to_contain_text("#35 · 20 V")
    expect(fast.locator(".instrument-value")).to_have_text("20 V")
    window = page.get_by_label("Plot window")
    window.select_option("1000000")
    expect(inspector).to_have_count(0)
    expect(slow).to_contain_text("No samples in this window")
    expect(plot).to_have_attribute("data-samples", "1001")
    expect(fast.locator(".trace-gaps")).to_have_count(0)
    expect(fast.locator("figcaption")).not_to_contain_text("400")
    expect(summary).to_contain_text("Outside tolerance · 2399004 µs bound")
    with page.expect_download() as event:
        click("Export capture")
    assert json.loads(event.value.path().read_bytes()) == data
    for value in ("5000000", "30000000", "0"):
        window.select_option(value)
        expect(plot).to_have_attribute("data-samples", "2400")
        expect(slow.locator("svg circle")).to_be_visible()
    load({**data, "packets": [packet("Monitor", 0, 4), packet("Fast", 1, 5, "other")]})
    expect(summary).to_contain_text("Independent source time axes · Trigger event mismatch")
    expect(summary).not_to_contain_text("Shared corrected time axis")
    expect(panel.get_by_role("button", name="Check timing with Lean")).to_have_count(0)
    expect(panel.locator(".instrument-trace circle")).to_have_count(2)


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
    check_trace_windows(page, click, panel, summary)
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
