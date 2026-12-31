"""Independent checks for the two bundled result folders only. Optional VTK 9.3.1."""
from hashlib import sha256
import json
from pathlib import Path

from openfoam_case import inspect_case


ROOT = Path(__file__).resolve().parents[1] / "docs/examples/result-folders"


def check():
    from vtkmodules.vtkCommonCore import vtkVersion
    from vtkmodules.vtkCommonDataModel import vtkCompositeDataSet
    from vtkmodules.vtkIOXML import vtkXMLMultiBlockDataReader

    fluid = inspect_case(ROOT / "fluid")
    assert fluid["mesh"] == dict(points=4, faces=4, owner=4, cells=1, neighbour=0, boundary=1)
    assert list(fluid["times"]) == ["0", "0.5"]
    for row in fluid["times"].values():
        assert row["U"]["dimensions"] == [0, 1, -1, 0, 0, 0, 0]
        assert row["p"]["dimensions"] == [0, 2, -2, 0, 0, 0, 0]

    # Native readers can resolve filenames. Restrict this optional test to
    # our exact manifest, independent of all user-provided files.
    manifest = ROOT / "structural/synthetic.vtm"
    if sha256(manifest.read_bytes()).hexdigest() != "ba8ec6d6ebe21f50f3bc33e7b3520bed3bc3e17abed1d8a52daf99d10e82e546":
        raise ValueError("Use the original bundled synthetic manifest")
    reader = vtkXMLMultiBlockDataReader()
    reader.SetFileName(str(manifest))
    reader.Update()
    root = reader.GetOutput()
    key = vtkCompositeDataSet.NAME()
    assert root.GetNumberOfBlocks() == 1 and root.GetMetaData(0).Get(key) == "Synthetic assembly"
    group = root.GetBlock(0)
    parts = []
    for index, name, x, y in [(2, "Bracket", 1, -0.125), (5, "Support", 2, 0)]:
        grid = group.GetBlock(index)
        assert group.GetMetaData(index).Get(key) == name
        assert grid.GetNumberOfCells() == 1 and grid.GetNumberOfPoints() == 4
        xyz = grid.GetPoint(1)
        time = grid.GetFieldData().GetArray("TimeValue").GetTuple1(0)
        vector = grid.GetPointData().GetArray("Displacement").GetTuple(1)
        assert xyz == (x, 0, 0) and time == 0.5 and vector == (0, y, 0)
        parts.append(dict(index=index, name=name, point=1, xyz=xyz, time=time, displacement=vector))
    return dict(vtk=vtkVersion.GetVTKVersion(), parts=parts, fluid=fluid)


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
