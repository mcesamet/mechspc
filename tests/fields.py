"""Check a real OpenCFD ASCII grid, its local export and portable link."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright


examples = Path(__file__).resolve().parents[1] / "docs/examples"
original = (examples / "openfoam/housing.vtu").read_bytes()
url = os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000")


def snapshot(raw):
    grid = ElementTree.fromstring(raw).find("UnstructuredGrid")
    piece = grid.find("Piece")
    assert piece.attrib == {"NumberOfPoints": "12", "NumberOfCells": "2"}
    arrays = {}
    for group in [grid.find("FieldData"), *piece]:
        for a in group:
            k = (group.tag, a.attrib["Name"])
            assert k not in arrays and a.attrib["format"] == "ascii"
            dtype = a.attrib["type"]
            values = [float(x) for x in a.text.split()]
            packed = struct.pack("<" + str(len(values)) + {"Int32": "i", "UInt8": "B", "Float32": "f"}[dtype],
                                 *(values if dtype == "Float32" else map(int, values)))
            arrays[k] = (dtype, a.get("NumberOfComponents", "1"), packed)
    return arrays


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"), args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 1280, "height": 940})
    errors, untrusted = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: untrusted.append(r.url) if "grid.invalid" in r.url or
            any(v in (r.post_data or "") for v in ("<VTKFile", "NumberOfPoints", "OpenCFD v2312")) else None)
    page.set_default_timeout(10000)
    page.goto(url)
    expect(page.locator(".results")).to_contain_text("13.74")
    dialog = page.locator("dialog")
    grid = page.locator(".field-study")
    pick = grid.get_by_label("VTK grid")
    field = grid.get_by_label("Field array")
    reading = grid.locator(".trace-inspector")
    chart = grid.get_by_role("img")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def download(label):
        with page.expect_download() as event:
            click(label)
        return event.value.path().read_bytes()

    def supply(data, name="internal.vtu"):
        pick.set_input_files({"name": name, "mimeType": "application/xml", "buffer": data})

    def sizes():
        for w in (320, 390, 720, 780, 820, 1080, 1280):
            page.set_viewport_size({"width": w, "height": 900})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), w
            assert grid.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), w

    click("Project files")
    dialog.get_by_label("Open a project").set_input_files(examples / "probe-and-timing.mechspc")
    click("Apply to workspace")
    expect(page.locator(".instrument-summary")).to_contain_text("381 µs bound")
    grid.locator("summary").click()
    supply(original)
    expect(grid).to_contain_text("12 points · 2 cells · 4 arrays")
    expect(grid).to_contain_text("region0 · Time 0.75")
    expect(reading).to_contain_text("Cell 0 · 304.35")
    expect(field.locator("option")).to_have_count(4)
    # Pick a visible sample, then check the independent numeric selector.
    box = chart.bounding_box()
    chart.click(position={"x": box["width"] * 0.74, "y": box["height"] * 0.54})
    expect(reading).to_contain_text("Cell 1 · 300.65")
    expect(grid.get_by_label("Field tuple")).to_have_value("1")
    click("Field maximum")
    expect(reading).to_contain_text("Cell 0 · 304.35")
    before = chart.evaluate("el => el.toDataURL()")
    click("Rotate right")
    page.wait_for_function("s => document.querySelector('.grid-preview canvas').toDataURL() !== s", arg=before)
    click("Field minimum")
    expect(reading).to_contain_text("Cell 1 · 300.65")
    field.select_option("1")
    expect(reading).to_contain_text("XYZ vector · (1, -2, 3)")
    grid.get_by_label("Vector component").select_option("0")
    click("Field minimum")
    expect(reading).to_contain_text("Cell 1 · -4")
    expect(reading).to_contain_text("(-4, 5, 6)")
    field.select_option("2")
    grid.get_by_label("Field tuple").press("ArrowRight")
    expect(reading).to_contain_text("Point 1 · 302.5")
    expect(reading).to_contain_text("XYZ position · (0.01, 0, 0)")
    sizes()
    assert download("Export original grid") == original
    transferred = download("Export for ParaView")
    assert snapshot(transferred) == snapshot(original)
    assert b"region='region0'" in transferred
    supply(transferred)
    expect(grid).to_contain_text(hashlib.sha256(transferred).hexdigest()[:12])
    supply(original)
    expect(grid).to_contain_text(hashlib.sha256(original).hexdigest()[:12])

    # Unsupported data must leave the valid grid unchanged.
    for bad, message in [
        (original.replace(b"8 16", b"9 16"), "connectivity"),
        (original.replace(b"1 7 10", b"12 7 10"), "point index"),
        (original.replace(b"12 12", b"42 42"), "cell type"),
        (original.replace(b"300.65", b"NaN"), "number"),
        (original.replace(b"304.35", b"1e-90"), "number"),
        (original.replace(b"U'", b"T'"), "Duplicate"),
        (original.replace(b"Name='U'", b"Name='pointMotionU'"), "moving mesh"),
        (original.replace(b"format='ascii'", b"format='binary'"), "inline ASCII"),
        (original.replace(b"NumberOfCells='2'", b"NumberOfCells='10001'"), "count"),
        (original.replace(b"</Piece>", b"</Piece><Piece/>"), "Expected one Piece"),
        (original.replace(b"1 -2 3 -4", b"1 2 3", 1), "number of values"),
        (b'<!DOCTYPE x SYSTEM "https://grid.invalid/external">' + original, "declaration"),
        (b'<?xml-stylesheet href="https://grid.invalid/x"?>' + original, "declaration"),
        (b"x" * 8000001, "up to 8 MB"),
    ]:
        supply(bad)
        expect(grid.get_by_role("alert")).to_contain_text(message)
        expect(reading).to_contain_text("Cell 0 · 304.35")
    supply(original)
    expect(grid.get_by_role("alert")).to_have_count(0)
    click("Link grid to project")
    grid.get_by_label("Grid producer").fill("OpenCFD v2312")
    grid.get_by_label("Grid coordinate unit").select_option("m")
    grid.get_by_label("Grid time unit").select_option("s")
    grid.get_by_label("Unit of cell T").fill("K")
    sizes()
    grid.get_by_role("checkbox").check()
    click("Save grid link")
    expect(grid).to_contain_text("Original grid matched")
    expect(reading).to_contain_text("304.35 K")
    click("Project files")
    saved = download("Download .mechspc")
    doc = json.loads(saved)
    assert doc["format"] == "mechspc.project/4"
    assert set(doc["payload"]) == {"grid", "design", "probes", "capture"}
    assert doc["payload"]["grid"]["sha256"] == hashlib.sha256(original).hexdigest()
    assert b"<VTKFile" not in saved and b"internal.vtu" not in saved
    dialog.get_by_label("Include VTK link").uncheck()
    assert json.loads(download("Download .mechspc"))["format"] == "mechspc.project/3"
    dialog.get_by_label("Open a project").set_input_files({
        "name": "study.mechspc", "mimeType": "application/json", "buffer": saved,
    })
    expect(dialog).to_contain_text("separate file required")
    click("Apply to workspace")
    expect(grid).to_contain_text("file needed")
    expect(chart).to_have_count(0)
    supply(original.replace(b"304.35", b"305.35"))
    expect(grid.get_by_role("alert")).to_contain_text("checksum mismatch")
    expect(chart).to_have_count(0)
    supply(original, "moved-and-renamed.vtu")
    expect(reading).to_contain_text("304.35 K")
    expect(page.locator(".instrument-summary")).to_contain_text("381 µs bound")
    click("Use dark theme")
    sizes()
    click("Detach grid link")
    click("Project files")
    expect(dialog.get_by_label("Include VTK link")).to_have_count(0)
    assert not errors and not untrusted, (errors, untrusted)
    browser.close()
    print("VTK mesh, field association, vector orientation, export and checked link recovery passed")
