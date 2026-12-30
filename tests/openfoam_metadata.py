"""Exercise the standalone case inventory without an OpenFOAM installation."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def inspect(folder, valid=True, region="region0"):
    script = Path(__file__).resolve().parents[1] / "tools/openfoam_case.py"
    result = subprocess.run([sys.executable, str(script), str(folder), "--region", region],
                            capture_output=True, text=True, timeout=10)
    assert (result.returncode == 0) == valid, (result.stdout, result.stderr)
    if valid:
        return json.loads(result.stdout)


def write(path, kind, body, note=""):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        "FoamFile\n{\n format ascii;\n class " + kind + ";\n object " + path.name + ";\n" + note + "\n}\n" + body
    )


with TemporaryDirectory() as tmp:
    root = Path(tmp) / "case"
    write(root / "system/controlDict", "dictionary", '#include "does-not-exist"')
    mesh = root / "constant/polyMesh"
    for file, count in [("points", 12), ("faces", 11), ("owner", 11), ("neighbour", 1), ("boundary", 1)]:
        write(mesh / file, "labelList", f"{count}\n(\n", 'note "nCells:2";' if file == "owner" else "")
    for time in ("0", "0.75", "10", "2"):
        write(root / time / "T", "volScalarField", "dimensions [0 0 0 1 0 0 0];")
        write(root / time / "U", "volVectorField", "dimensions [0 1 -1 0 0 0 0];")
    report = inspect(root)
    assert report["mesh"]["points"] == 12 and report["mesh"]["cells"] == 2
    assert list(report["times"]) == ["0", "0.75", "2", "10"]
    assert report["times"]["0.75"]["U"]["dimensions"] == [0, 1, -1, 0, 0, 0, 0]
    inspect(root, False, "../other")
    for name in ("constant/dynamicMeshDict", "0.75/polyMesh", "2/pointMotionU", "0/T.gz"):
        marker = root / name
        marker.touch()
        inspect(root, False)
        marker.unlink()
    link = root / "0.75/remote"
    link.symlink_to(root / "0/T")
    inspect(root, False)
    link.unlink()
    write(root / "0/T", "volScalarField", 'dimensions #calc "ignored";')
    inspect(root, False)
    write(root / "0/T", "volScalarField", "dimensions [0 0 0 1 0 0 0];")
    region = root / "constant/housing"
    region.mkdir()
    mesh.rename(region / "polyMesh")
    write(root / "0/housing/T", "volScalarField", "dimensions [0 0 0 1 0 0 0];")
    assert inspect(root, region="housing")["region"] == "housing"
    write(region / "polyMesh/owner", "labelList", "8\n(\n")
    inspect(root, False, "housing")
print("OpenFOAM mesh headers, dimensions, regions, motion, links and counts passed")
