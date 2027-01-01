"""Local folder inventory and signed comparison. Never run imported cases."""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

examples = Path(__file__).resolve().parents[1] / "docs/examples/result-folders"
with sync_playwright() as pw, TemporaryDirectory() as scratch:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH") or shutil.which("chromium"),
                                 args=["--disable-webgl"])
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("WORKBENCH_URL", "http://127.0.0.1:3000"))
    expect(page.locator(".results")).to_contain_text("13.74")
    page.get_by_role("button", name="Instruments", exact=True).click()
    panel = page.locator(".result-folder")
    panel.locator("summary").click()
    upload = panel.get_by_label("Result folder")
    download = panel.get_by_role("button", name="Download result inventory")

    def select_folder(folder):
        # Some Linux Chrome builds never signal directory selection through
        # CDP. Exercise the real input change handler with the same FileList.
        if os.getenv("MECHSPC_NATIVE_PICKER") == "1":
            upload.set_input_files(folder)
            return
        files = [(f.relative_to(folder.parent).as_posix(), list(f.read_bytes()))
                 for f in sorted(folder.rglob("*")) if f.is_file()]
        upload.evaluate("""(input, files) => {
            if (!input.webkitdirectory) throw Error("Directory selector missing");
            const transfer = new DataTransfer();
            for (const [path, bytes] of files) {
                const file = new File([new Uint8Array(bytes)], path.split("/").pop());
                Object.defineProperty(file, "webkitRelativePath", {value: path});
                transfer.items.add(file);
            }
            input.files = transfer.files;
            input.dispatchEvent(new Event("change", {bubbles: true}));
        }""", files)

    def report():
        with page.expect_download() as event:
            download.click()
        return json.loads(event.value.path().read_bytes())

    def width():
        for w in [320, 390, 720, 1200]:
            page.set_viewport_size(dict(width=w, height=900))
            assert panel.evaluate("p => p.scrollWidth <= p.clientWidth + 1"), w

    select_folder(examples / "structural")
    expect(panel).to_contain_text("parts/bracket.vtu")
    panel.get_by_label("Upstream run").fill("Synthetic fixture 1")
    panel.get_by_label("Local point").fill("1")
    panel.get_by_label("Axis").select_option("1")
    panel.get_by_label("Coordinate unit").select_option("m")
    panel.get_by_label("Displacement unit").select_option("mm")
    panel.get_by_label("Time unit").select_option("s")
    panel.get_by_label("Upstream displacement").fill("-0.125")
    panel.get_by_role("checkbox").check()
    panel.get_by_role("button", name="Compare displacement").click()
    expect(panel).to_contain_text("file minus upstream")
    result = report()
    assert len(result["parts"]) == 2
    assert result["parts"][1]["chain"][-1] == {"index": 5, "name": "Support"}
    comparison = result["comparison"]
    assert comparison["component"] == "Y" and comparison["observed"] == -0.125
    assert comparison["difference"] == 0 and comparison["xyz"] == [1, 0, 0]
    assert comparison["time"] == 0.5 and comparison["sha256"] == result["parts"][0]["sha256"]
    width()
    panel.get_by_label("Upstream displacement").fill("0.125")
    expect(panel.locator("pre")).to_have_count(0)
    panel.get_by_role("button", name="Compare displacement").click()
    assert report()["comparison"]["difference"] == -0.25
    panel.get_by_label("Result block").select_option("1")
    expect(panel).to_contain_text("parts/support.vtu")
    assert "comparison" not in report()

    select_folder(examples / "fluid")
    expect(panel).to_contain_text("2.5 m²/s²")
    panel.get_by_label("Simulation time folder").select_option("1")
    expect(panel).to_contain_text("(-1, 0.25, 0)")
    width()
    fluid = report()
    assert len(fluid["ignored"]) == 6 and len(fluid["sources"]) == 5
    assert fluid["samples"][1]["pressure"] == -0.125
    assert fluid["samples"][1]["velocity"] == [-1, 0.25, 0]
    assert fluid["samples"][1]["time"] == "0.5"

    def reject(folder, reason):
        select_folder(folder)
        expect(panel.get_by_role("alert")).to_contain_text(reason)
        expect(download).to_have_count(0)

    tree = shutil.copytree(examples / "structural", Path(scratch) / "tree")
    manifest = tree / "synthetic.vtm"
    source = manifest.read_text()
    for bad in ("../outside.vtu", "/outside.vtu", "file:///x.vtu", "a%2fb.vtu", "C:/x.vtu", "a\\b.vtu"):
        manifest.write_text(source.replace("parts/bracket.vtu", bad))
        reject(tree, "Unsafe")
    for old, new, reason in [
        ("parts/support.vtu", "parts/missing.vtu", "Missing"),
        ('index="5"', 'index="2"', "duplicate index"),
        ("<VTKFile", "<!DOCTYPE bad><VTKFile", "Unsupported multiblock XML"),
        ("parts/support.vtu", "parts/bracket.vtu", "distinct"),
    ]:
        manifest.write_text(source.replace(old, new))
        reject(tree, reason)

    case = shutil.copytree(examples / "fluid", Path(scratch) / "case")
    field = case / "0/p"
    original = field.read_text()
    field.write_text(original + '#include "outside"')
    reject(case, "directives")
    field.write_text(original.replace("0 2 -2", "1 -1 -2"))
    reject(case, "convention changed")
    (case / "0.5/p").write_text(field.read_text())
    select_folder(case)
    expect(panel).to_contain_text("2.5 Pa")
    motion = case / "constant/dynamicMeshDict"
    motion.touch()
    reject(case, "moving mesh")
    motion.unlink()
    (case / "constant/polyMesh/faces").unlink()
    reject(case, "Missing case component")
    assert not errors, errors
    browser.close()
