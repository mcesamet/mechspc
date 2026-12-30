"""Inspect limited metadata in a local, unpacked OpenFOAM case without a solver."""

import argparse
import json
import math
from pathlib import Path
import re
import stat


TIME = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
NAME = re.compile(r"[a-zA-Z_][\w.:-]{0,79}", re.ASCII)
MOTION = {"dynamicMeshDict", "pointDisplacement", "cellDisplacement", "meshPhi",
          "pointMotionU", "cellMotionU", "meshVelocity", "meshDisplacement"}
FIELD_TYPES = {"volScalarField", "volVectorField", "pointScalarField", "pointVectorField"}


def direct(path):
    if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
        raise ValueError("Links are unsupported in an OpenFOAM case")
    return path


def entries(folder):
    children = []
    for path in direct(folder).iterdir():
        if len(children) >= 512:
            raise ValueError("More than 512 entries in a case directory")
        children.append(direct(path))
    return sorted(children)


def header(path):
    if not stat.S_ISREG(direct(path).stat().st_mode):
        raise ValueError("Expected a regular OpenFOAM file")
    with path.open("rb") as stream:
        prefix = stream.read(32768)
    # Limit processing to literal header information. Never resolve a
    # #include, variable, executable dictionary or shared library.
    text = prefix.decode("ascii", errors="replace")
    text = re.sub(r"/\*.*?\*/|//[^\r\n]*", " ", text, flags=re.S)
    block = re.match(r"\s*FoamFile\s*\{([^{}]*)\}", text)
    if not block:
        raise ValueError("Missing literal FoamFile header for " + path.name)
    content = block[1]
    values = {}
    for key in ("format", "class", "object"):
        found = re.findall(r"(?:^|;)\s*" + key + r"\s+([a-zA-Z_][\w.:-]*)\s*(?=;)", content)
        if len(found) != 1:
            raise ValueError("Missing or ambiguous " + key + " in " + path.name)
        values[key] = found[0]
    if values["format"] not in ("ascii", "binary") or values["object"] != path.name:
        raise ValueError("Unexpected object name or file format in " + path.name)
    return values["class"], content, text[block.end():].lstrip()


def mesh_metadata(folder):
    result = {}
    for name in ("points", "faces", "owner", "neighbour", "boundary"):
        _, info, data = header(folder / name)
        count = re.match(r"(\d{1,10})\s*\(", data)
        if not count:
            raise ValueError("Expected a literal mesh list count in " + name)
        result[name] = int(count[1])
        if name == "owner":
            cells = re.search(r"\bnCells:\s*(\d{1,10})\b", info)
            result["cells"] = int(cells[1]) if cells else None
    if (not result["points"] or not result["faces"] or result["cells"] == 0 or
            result["owner"] != result["faces"] or result["neighbour"] > result["faces"]):
        raise ValueError("Inconsistent mesh counts")
    return result


def inspect_case(root, region="region0"):
    if not NAME.fullmatch(region):
        raise ValueError("Expected a simple OpenFOAM region name")
    root = direct(root)
    system = direct(root / "system")
    constant = direct(root / "constant")
    part = "" if region == "region0" else region
    materials = direct(constant / part)
    for location in {constant, materials}:
        if any(p.stem in MOTION or p.name in MOTION for p in entries(location)):
            raise ValueError("Potential moving mesh in constant")
    control, _, _ = header(system / "controlDict")
    if control != "dictionary":
        raise ValueError("Expected a controlDict dictionary")
    mesh = mesh_metadata(direct(materials / "polyMesh"))
    times = {}
    fields = 0
    for entry in entries(root):
        stamp = entry.name
        if not TIME.fullmatch(stamp) or not entry.is_dir():
            continue
        if len(stamp) > 64 or abs(float(stamp)) > 1e12 or len(times) >= 128:
            raise ValueError("Invalid time or more than 128 time directories")
        folder = direct(entry / part)
        if not folder.exists():
            continue
        current = {}
        for path in entries(folder):
            if path.name == "polyMesh" or path.stem in MOTION or path.name in MOTION:
                raise ValueError("Time-dependent mesh or motion field detected")
            if path.suffix == ".gz":
                raise ValueError("Unpack compressed fields first")
            if not NAME.fullmatch(path.name) or path.is_dir():
                continue
            fields += 1
            if fields > 512:
                raise ValueError("More than 512 field headers")
            kind, _, data = header(path)
            if kind not in FIELD_TYPES:
                continue
            dims = re.match(r"dimensions\s*\[([^\]]{1,180})\]\s*;", data)
            tokens = dims[1].split() if dims else []
            if len(tokens) != 7 or any(not TIME.fullmatch(x) or not math.isfinite(float(x)) for x in tokens):
                raise ValueError("Expected seven literal dimensions in " + path.name)
            current[path.name] = {"class": kind, "dimensions": [float(x) for x in tokens]}
        times[stamp] = current
    if not any(times.values()):
        raise ValueError("No supported scalar or vector fields")
    return {
        "format": "mechspc.case-metadata/1", "region": region, "control": control, "mesh": mesh,
        "times": dict(sorted(times.items(), key=lambda item: float(item[0]))),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--region", default="region0")
    args = parser.parse_args()
    try:
        print(json.dumps(inspect_case(args.case, args.region), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
