"""Read scalar temperature probes locally, independently of a verified capture."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil

from playwright.sync_api import expect, sync_playwright


examples = Path(__file__).resolve().parents[1] / "docs/examples"
url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")
source = (examples / "openfoam/T").read_bytes()
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 1152, "height": 900})
    page.set_default_timeout(10000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append((r.url, r.post_data or "")))
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")
    panel = page.locator(".probe-study")
    pick = panel.get_by_label("OpenFOAM T file")
    value = panel.locator(".trace-inspector strong")
    dialog = page.locator("dialog")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def download(label):
        with page.expect_download() as event:
            click(label)
        return event.value.path().read_bytes()

    def supply(data, name="T"):
        pick.set_input_files({"name": name, "mimeType": "text/plain", "buffer": data})

    def open_project(data):
        dialog.get_by_label("Open a project or existing JSON").set_input_files({
            "name": "sample.mechspc", "mimeType": "application/json", "buffer": data,
        })

    def sizes():
        for width in (320, 390, 720, 780, 820, 1120, 1440):
            page.set_viewport_size(dict(width=width, height=900))
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), width
            assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width

    def preview():
        panel.get_by_label("Producer and version").fill("OpenFOAM Foundation 13")
        panel.get_by_label("Case region").fill("housing")
        panel.get_by_label("Simulation time unit").select_option("s")
        panel.get_by_label("Coordinate unit").select_option("m")
        panel.get_by_label("Temperature unit").select_option("K")
        click("Preview temperatures")

    click("Instruments")
    panel.locator("summary").click()
    supply(b"\xff")
    expect(panel.get_by_role("alert")).to_contain_text("UTF-8")
    supply(b"x" * 2_000_001)
    expect(panel.get_by_role("alert")).to_contain_text("exceeds 2 MB")
    # Preserve an initial byte order mark, CRLF and trailing spaces exactly.
    original = b"\xef\xbb\xbf" + source.replace(b"\n", b"  \r\n")
    supply(original)
    expect(panel).to_contain_text("2 probe locations")
    sizes()
    preview()
    expect(value).to_have_text("293.15 K at 0 s")
    expect(panel.get_by_role("img")).to_have_attribute("data-samples", "6")
    assert panel.locator("svg").evaluate("el => getComputedStyle(el).transform") == "none"
    click("Maximum")
    expect(value).to_have_text("304.35 K at 0.75 s")
    panel.get_by_label("Simulation sample").press("ArrowLeft")
    expect(value).to_have_text("299.25 K at 0.5 s")
    supply(source, "p")
    expect(panel.get_by_role("alert")).to_contain_text("Pressure and vector")
    expect(value).to_have_text("299.25 K at 0.5 s")
    assert download("Export original T") == original
    click("Use dark theme")
    sizes()
    panel.get_by_label("Probe location").select_option("1")
    expect(value).to_have_text("294.25 K at 0 s")
    click("Attach probes to project")

    # The other source has two hardware channels and its own time base.
    page.get_by_label("Replay capture").set_input_files(examples / "clock-study.json")
    expect(page.locator(".instrument-summary")).to_contain_text("381 µs bound")
    expect(page.locator(".clock-row")).to_have_count(2)
    click("Check timing with Lean")
    expect(page.locator(".lean-check")).to_contain_text("6 checks agree")
    verification = json.loads(download("Download verification"))
    assert verification["input"]["bound_us"] == 381
    panel.get_by_label("Probe location").select_option("0")
    expect(panel).to_contain_text("Preview changes are not attached")
    assert json.loads(download("Download verification")) == verification
    click("Restore attached probes")
    expect(value).to_have_text("294.25 K at 0 s")
    panel.get_by_label("Probe location").select_option("0")
    click("Attach capture to project")
    click("Project files")
    saved = download("Download .mechspc")
    project = json.loads(saved)
    payload = project["payload"]
    assert set(payload) == {"design", "capture", "probes"}
    assert project["format"] == "mechspc.project/3"
    assert payload["probes"]["probe"] == 1
    assert payload["probes"]["source"].encode() == original
    assert payload["probes"]["sha256"] == sha256(original).hexdigest()
    assert payload["capture"]["recording"] == json.loads((examples / "clock-study.json").read_bytes())
    dialog.get_by_label("Include attached OpenFOAM source").uncheck()
    previous = download("Download .mechspc")
    assert json.loads(previous)["format"] == "mechspc.project/2" and b"probes" not in previous
    # Even a freshly recomputed project checksum must not conceal changed file bytes.
    edited = saved.replace(b"293.15", b"390.15")
    body = edited.split(b'"payload":', 1)[1][:-1]
    open_project(edited.replace(project["sha256"].encode(), sha256(body).hexdigest().encode(), 1))
    expect(dialog.get_by_role("alert")).to_contain_text("Probe source checksum mismatch")
    expect(dialog.get_by_text("Apply to workspace")).to_have_count(0)
    open_project(saved)
    expect(dialog).to_contain_text("project and probe checksums verified")
    expect(dialog).to_contain_text("housing · T (K) · probe 1")
    click("Apply to workspace")
    expect(value).to_have_text("294.25 K at 0 s")
    assert download("Export original T") == original
    expect(page.locator(".instrument-summary")).to_contain_text("381 µs bound")
    pick.set_input_files(examples / "openfoam/omitted/T")
    expect(panel).to_contain_text("Unavailable probes · 1")
    preview()
    expect(panel.get_by_label("Probe location").locator("option").nth(1)).to_have_js_property("disabled", True)
    panel.get_by_label("Probe location").select_option("2")
    expect(value).to_have_text("294.25 K at 0 s")
    click("Update project probes")
    expect(panel).to_contain_text("Project attachment · housing · probe 2")
    supply(b"# Probe 0 (0 0 0)\n# Time 0\n0 300\n1 -1e300\n2 305\n0 310\n")
    expect(panel).to_contain_text("2 segments")
    preview()
    expect(panel.locator(".trace-gaps")).to_have_count(1)
    assert panel.locator(".trace-line").get_attribute("d").count("M") == 2
    panel.get_by_label("Time segment").select_option("1")
    expect(value).to_have_text("310 K at 0 s")
    click("Simulate motor")
    expect(pick).to_be_disabled()
    click("Stop")
    expect(pick).to_be_enabled()
    click("Detach probes")
    click("Project files")
    expect(dialog.get_by_label("Include attached OpenFOAM source")).to_have_count(0)
    open_project(saved)
    click("Apply to workspace")
    expect(value).to_have_text("294.25 K at 0 s")
    click("Project files")
    open_project(previous)
    click("Apply to workspace")
    click("Project files")
    expect(dialog.get_by_label("Include attached OpenFOAM source")).to_have_count(0)
    assert any(path.endswith("/api/verify-timing") for path, _ in requests)
    assert all("# Probe" not in body and "OpenFOAM Foundation" not in body for _, body in requests)
    assert not errors, errors
    browser.close()
    print("OpenFOAM probes, timing isolation, simulation segments and portable project round trips passed")
