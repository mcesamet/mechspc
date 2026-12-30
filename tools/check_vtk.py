"""Compare two trusted, single-piece ASCII grids in VTK or ParaView.

Only use this optional local tool with grids you trust. It loads the native
reader in the current Python environment. It never invokes OpenFOAM.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct


def digest(value):
    text = json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)
    return sha256(text.encode()).hexdigest()


def inspect(path, use_paraview):
    if path.suffix.lower() != ".vtu" or not path.is_file() or path.stat().st_size > 8_000_000:
        raise ValueError("Select a .vtu file up to 8 MB")
    text = path.read_text(encoding="utf-8-sig")
    if re.search(r"<![^-]|<AppendedData|&", text) or text.count("<Piece ") != 1:
        raise ValueError("Unsupported grid. Use one ASCII piece.")
    regions = re.findall(r"""<!--[^<>]*\bregion=['"]([\w.-]+)['"]""", text)
    if use_paraview:
        from paraview import servermanager
        from paraview.simple import Delete, XMLUnstructuredGridReader

        reader = XMLUnstructuredGridReader(FileName=[str(path.resolve())])
        try:
            reader.UpdatePipeline()
            grid = servermanager.Fetch(reader)
        finally:
            Delete(reader)
    else:
        from vtkmodules.vtkIOXML import vtkXMLUnstructuredGridReader

        reader = vtkXMLUnstructuredGridReader()
        reader.SetFileName(str(path.resolve()))
        reader.Update()
        grid = reader.GetOutput()
    if not grid or not grid.IsA("vtkUnstructuredGrid") or not grid.GetNumberOfCells():
        raise ValueError("Unable to read the grid")

    def arrays(data):
        out = {}
        for i in range(data.GetNumberOfArrays()):
            a = data.GetArray(i)
            if a is None or a.GetName() in out:
                raise ValueError("Missing or duplicate numeric array")
            out[a.GetName()] = {
                "type": a.GetDataTypeAsString(),
                "components": a.GetNumberOfComponents(),
                "tuples": [a.GetTuple(j) for j in range(a.GetNumberOfTuples())],
            }
        return out

    topology = []
    for i in range(grid.GetNumberOfCells()):
        cell = grid.GetCell(i)
        topology.append((cell.GetCellType(), [cell.GetPointId(k) for k in range(cell.GetNumberOfPoints())]))
    result = {
        "region": regions,
        "bounds": grid.GetBounds(),
        "coordinates": grid.GetPoints().GetData().GetDataTypeAsString(),
        "points": [grid.GetPoint(i) for i in range(grid.GetNumberOfPoints())],
        "cells": topology,
        "metadata": arrays(grid.GetFieldData()),
    }
    for key, data in [("point", grid.GetPointData()), ("cell", grid.GetCellData())]:
        result[key] = arrays(data)
        result[key + "_active"] = [a.GetName() if a is not None else None
                                   for a in (data.GetScalars(), data.GetVectors())]
    return result


def match_case(grid, root, region):
    from openfoam_case import inspect_case

    case = inspect_case(root, region)
    mesh = case["mesh"]
    if grid["region"] != [region] or mesh["points"] != len(grid["points"]) or mesh["cells"] != len(grid["cells"]):
        raise ValueError("Case region or mesh counts do not match")
    time = grid["metadata"].get("TimeValue")
    if not time or len(time["tuples"]) != 1 or time["components"] != 1:
        raise ValueError("Expected one simulation time")

    def same_stamp(name):
        value = float(name)
        if time["type"] == "float":
            value, = struct.unpack("f", struct.pack("f", value))
        return value == time["tuples"][0][0]

    stamps = [stamp for stamp in case["times"] if same_stamp(stamp)]
    if len(stamps) != 1:
        raise ValueError("Time is missing or ambiguous in the case")
    fields = case["times"][stamps[0]]
    checked = {}
    for group in ("cell", "point"):
        for name, a in grid[group].items():
            info = fields.get(name)
            if not info or a["components"] != (3 if "Vector" in info["class"] else 1):
                raise ValueError("Unexpected field name or shape in the grid")
            if group == "cell" and not info["class"].startswith("vol"):
                raise ValueError("Point field assigned to cells")
            # Point data derived by the exporter can share the cell field name.
            checked[group + " " + name] = info
    return {"region": region, "stamp": stamps[0], "field_headers": checked}


def compare(source, exported, use_paraview, case, region):
    before = inspect(source, use_paraview)
    after = inspect(exported, use_paraview)
    changed = [k for k in before if digest(before[k]) != digest(after[k])]
    if changed:
        raise ValueError("Round trip changed " + ", ".join(changed))
    from vtkmodules.vtkCommonCore import vtkVersion

    report = {
        "vtk": vtkVersion.GetVTKVersion(),
        "numeric_snapshot_sha256": digest(before),
        "points": len(before["points"]), "cells": len(before["cells"]),
        "region_comment": before["region"], "bounds": before["bounds"],
        "time": before["metadata"].get("TimeValue", {}).get("tuples"),
        "component_ranges": {},
    }
    if case is not None:
        report["case_metadata"] = match_case(before, case, region)
    if use_paraview:
        import paraview

        report["paraview"] = paraview.__version__
    for group in ("point", "cell"):
        for name, array in before[group].items():
            report["component_ranges"][group + " " + name] = [
                [min(column), max(column)] for column in zip(*array["tuples"])
            ]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("exported", type=Path)
    parser.add_argument("--paraview", action="store_true", help="Run in pvpython and fetch the ParaView pipeline output")
    parser.add_argument("--case", type=Path, help="Also compare a local OpenFOAM case header inventory")
    parser.add_argument("--region", default="region0")
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.source, args.exported, args.paraview, args.case, args.region), indent=2))
    except (OSError, ValueError, ImportError) as error:
        parser.error(str(error))
