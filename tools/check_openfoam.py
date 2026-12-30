"""Compare installed OpenFOAM probe and grid writers against two-cell fixtures.

Run inside a configured Foundation 13 or OpenCFD v2312 shell. Only the
synthetic dictionaries below are run. No user-supplied case is accepted.
"""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


EXAMPLES = Path(__file__).resolve().parents[1] / "docs/examples/openfoam"
SAMPLES = [
    ("0", 293.15, 294.25),
    ("0.25", 295.4, 295.85),
    ("0.5", 299.25, 298.5),
    ("0.75", 304.35, 300.65),
    ("1", 303.75, 301.15),
    ("1.25", 302.55, 300.85),
]


def make_case(root, layout):
    def put(name, text, kind="dictionary"):
        path = root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        preamble = (
            "FoamFile\n{\n    version 2.0;\n    format ascii;\n"
            f"    class {kind};\n    object {path.name};\n}}\n"
        )
        path.write_text(preamble + text + "\n", encoding="ascii")

    (root / "constant").mkdir()
    locations = ["(0.005 0.005 0.005)", "(0.015 0.005 0.005)"]
    option = ""
    if layout:
        locations.insert(1, "(0.035 0.005 0.005)")
        option = "includeOutOfBounds " + ("true" if layout == "sentinel" else "false") + ";"
    put("system/controlDict", f"""application     postProcess;
startFrom       startTime;
startTime       0;
stopAt          endTime;
endTime         1.25;
deltaT          0.25;
writeControl    timeStep;
writeInterval   1;
writePrecision  9;
functions
{{
    housing
    {{
        type probes;
        libs ("libsampling.so");
        writeControl timeStep;
        writeInterval 1;
        fields (T);
        {option}
        probeLocations ({" ".join(locations)});
    }}
}}""")
    put("system/blockMeshDict", """scale 1;
vertices
(
    (0 0 0) (0.02 0 0) (0.02 0.01 0) (0 0.01 0)
    (0 0 0.01) (0.02 0 0.01) (0.02 0.01 0.01) (0 0.01 0.01)
);
blocks ( hex (0 1 2 3 4 5 6 7) (2 1 1) simpleGrading (1 1 1) );
edges ();
boundary
(
    wall
    {
        type wall;
        faces ((0 4 7 3) (1 2 6 5) (0 1 5 4) (3 7 6 2) (0 3 2 1) (4 5 6 7));
    }
);
mergePatchPairs ();""")
    put("system/fvSchemes", """ddtSchemes {default Euler;}
gradSchemes {default Gauss linear;}
divSchemes {default none;}
laplacianSchemes {default Gauss linear corrected;}
interpolationSchemes {default linear;}
snGradSchemes {default corrected;}""")
    put("system/fvSolution", "solvers {}")
    for time, left, right in SAMPLES:
        put(time + "/T", f"""dimensions [0 0 0 1 0 0 0];
internalField nonuniform List<scalar> 2 ({left} {right});
boundaryField {{ wall {{ type zeroGradient; }} }}""", "volScalarField")


def check(writer, layout):
    with TemporaryDirectory(prefix="mechspc-probes-") as folder:
        root = Path(folder)
        make_case(root, layout)
        for command in (["blockMesh"], [writer, "-fields", "(T)"]):
            subprocess.run(command, cwd=root, check=True, timeout=60)
        raw = (root / "postProcessing/housing/0/T").read_bytes()
    fixture = EXAMPLES / layout / "T"
    normalized = b"\n".join(line.rstrip(b" ") for line in raw.split(b"\n"))
    if normalized != fixture.read_bytes():
        raise SystemExit(f"Probe data or formatting differs from {fixture}")
    print(f"Matched {fixture.relative_to(EXAMPLES)}. Writer output SHA-256 {sha256(raw).hexdigest()}")


def check_grid():
    from openfoam_case import inspect_case

    with TemporaryDirectory(prefix="mechspc-grid-") as folder:
        root = Path(folder) / "housing"
        root.mkdir()
        make_case(root, "")
        for stamp, _, _ in SAMPLES:
            (root / stamp / "U").write_text("""FoamFile
{
    version 2.0;
    format ascii;
    class volVectorField;
    object U;
}
dimensions [0 1 -1 0 0 0 0];
internalField nonuniform List<vector> 2 ((1 -2 3) (-4 5 6));
boundaryField { wall { type zeroGradient; } }
""", encoding="ascii")
        subprocess.run(["blockMesh"], cwd=root, check=True, timeout=60)
        inventory = inspect_case(root)
        if inventory["mesh"]["cells"] != 2 or len(inventory["times"]) != 6:
            raise SystemExit("Unexpected OpenFOAM case metadata")
        subprocess.run(["foamToVTK", "-ascii", "-no-boundary", "-time", "0.75", "-fields", "(T U)"],
                       cwd=root, check=True, timeout=60)
        raw = (root / "VTK/housing_0/internal.vtu").read_bytes()
    if raw != (EXAMPLES / "housing.vtu").read_bytes():
        raise SystemExit("VTK writer output or formatting differs from housing.vtu")
    print(f"Matched housing.vtu. Writer output SHA-256 {sha256(raw).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distribution", choices=("foundation-13", "opencfd-2312"))
    parser.add_argument("--vtk", action="store_true", help="Also check the OpenCFD v2312 foamToVTK export")
    args = parser.parse_args()
    if args.distribution == "foundation-13":
        if args.vtk:
            parser.error("--vtk is tested with opencfd-2312")
        check("foamPostProcess", "")
    else:
        for mode in ("", "omitted", "sentinel"):
            check("postProcess", mode)
        if args.vtk:
            check_grid()
