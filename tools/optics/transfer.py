"""Project → ordered positive-z planes. No application server or optical package needed."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "services/api"
sys.path.insert(0, str(API))

from camera import stack
from science import CATALOG, Design


LINES = (("F", 486.13, "n_f"), ("d", 587.56, "n_d"), ("C", 656.27, "n_c"))
AIR_GAP_MM = 1.5


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Repeated field")
    return result


def read(path):
    require(path.is_file() and not path.is_symlink(), "Expected a local file")
    with path.open("rb") as f:
        raw = f.read(8000001)
    require(0 < len(raw) <= 8000000, "Expected 1 to 8,000,000 bytes")
    return raw


def project(raw):
    require(0 < len(raw) <= 8000000, "Invalid project size")
    envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    require(isinstance(envelope, dict), "Expected a project")
    if envelope.get("format") == "mechspc.project/1":
        require(envelope.keys() == {"format", "design"}, "Only a design may accompany the v1 marker")
        return Design.model_validate(envelope["design"])
    require(envelope.get("format") in [f"mechspc.project/{i}" for i in range(2, 6)], "Unsupported project")
    # Reuse the exact browser checksum rules, including JavaScript number formatting.
    with TemporaryDirectory() as folder:
        copy = Path(folder) / "input.mechspc"
        copy.write_bytes(raw)
        result = subprocess.run(["node", "--experimental-strip-types", "tools/check_project.mjs", copy],
                                cwd=ROOT, capture_output=True, timeout=30)
    require(result.returncode == 0 and json.loads(result.stdout)["payload_sha256"] == envelope.get("sha256"),
            "Invalid portable project")
    return Design.model_validate(envelope["payload"]["design"])


def transfer(raw):
    design = project(raw)
    camera, stock = design.camera, design.stocks[design.selected]
    require(camera is not None and stock.optics is not None, "Select a catalog window and camera setup")
    plates = [(stock.name, design.length_mm, camera.tolerance_mm)]
    plates.extend((p.glass, p.thickness_mm, p.tolerance_mm) for p in camera.additional)
    surfaces = []
    for i, (name, t, tolerance) in enumerate(plates, 1):
        record = CATALOG[name]
        require(0.01 <= t - tolerance and t + tolerance <= 100, "Outside the checked thickness range")
        index = {key: record["optics"][field] for key, _, field in LINES}
        surfaces.append(dict(index=len(surfaces) + 1, face="entry", plate=i, glass=name, source=record["source"],
                             n_after=index, distance_mm=t, tolerance_mm=tolerance))
        # The original design has no air-gap dimension. Use a documented coordinate convention.
        gap = AIR_GAP_MM if i < len(plates) else 1.0
        surfaces.append(dict(index=len(surfaces) + 1, face="exit", plate=i, glass=None,
                             n_after={key: 1.0 for key, _, _ in LINES}, distance_mm=gap, tolerance_mm=0.0))
    table = dict(format="mechspc.planes/1", source_sha256=sha256(raw).hexdigest(),
                 catalog_sha256=sha256((API / "glasses.json").read_bytes()).hexdigest(),
                 axis="+z", origin="first incident face", launch_z_mm=-1.0,
                 air_gap_convention_mm=AIR_GAP_MM, f_number=camera.f_number,
                 wavelengths_nm={key: nm for key, nm, _ in LINES}, surfaces=surfaces)
    return table, stack(design, stock, CATALOG)


def encoded(table):
    return (json.dumps(table, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
