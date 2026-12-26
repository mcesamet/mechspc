# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["cadquery-ocp-novtk==8.0.1.2.0"]
# ///
"""Local STEP bridge for a single axial part. No network or workbench required."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS


def require(ok):
    if not ok:
        raise ValueError("Expected one valid Z-aligned cylindrical solid or through-bored spacer")


def dimensions(data):
    outer, inner, length = (data[k] for k in ("outer_mm", "inner_mm", "length_mm"))
    require(all(type(n) in (float, int) and math.isfinite(n) and 0 <= n <= 1e6
                for n in (outer, inner, length)))
    require(outer > inner and length >= 1e-6)
    require(data.get("shape", "spacer") == ("spacer" if inner else "window"))
    return outer, inner, length


def write_step(data, path):
    outer, inner, length = dimensions(data)
    shape = BRepPrimAPI_MakeCylinder(outer/2, length).Shape()
    if inner:
        bore = BRepPrimAPI_MakeCylinder(inner/2, length).Shape()
        shape = BRepAlgoAPI_Cut(shape, bore).Shape()
    require(BRepCheck_Analyzer(shape).IsValid())
    writer = STEPControl_Writer()
    require(writer.Transfer(shape, STEPControl_AsIs) == IFSelect_RetDone)
    require(writer.Write(str(path)) == IFSelect_RetDone)


def inspect_shape(shape):
    require(shape.ShapeType() == TopAbs_SOLID)
    require(BRepCheck_Analyzer(shape).IsValid())
    solids = TopExp_Explorer(shape, TopAbs_SOLID)
    require(solids.More())
    solids.Next()
    require(not solids.More())
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    radii, levels, centers = [], [], []
    while faces.More():
        surface = BRepAdaptor_Surface(TopoDS.Face(faces.Current()))
        if surface.GetType() == GeomAbs_Cylinder:
            cylinder = surface.Cylinder()
            axis = cylinder.Axis()
            radii.append(cylinder.Radius())
            centers.append((axis.Location().X(), axis.Location().Y()))
        else:
            require(surface.GetType() == GeomAbs_Plane)
            axis = surface.Plane().Axis()
            levels.append(axis.Location().Z())
        require(math.hypot(axis.Direction().X(), axis.Direction().Y()) < 1e-10)
        faces.Next()
    require(len(levels) == 2 and len(radii) in (1,2))
    require(math.dist(centers[0], centers[-1]) < 1e-7)
    height = abs(levels[0]-levels[1])
    r, bore = max(radii), min(radii) if len(radii) == 2 else 0
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    require(math.isclose(props.Mass(), math.pi*(r-bore)*(r+bore)*height, rel_tol=1e-8))
    result = dict(shape="spacer" if bore else "window", outer_mm=2*r,
                  inner_mm=2*bore, length_mm=height)
    dimensions(result)
    return result


def read_step(path):
    reader = STEPControl_Reader()
    require(reader.ReadFile(str(path)) == IFSelect_RetDone)
    reader.SetSystemLengthUnit(1.0)  # millimeters
    require(reader.NbRootsForTransfer() == 1 and reader.TransferRoots() == 1)
    return inspect_shape(reader.OneShape())


def convert(source, destination):
    if destination.exists():
        raise ValueError("Choose a new output file")
    data = source.read_bytes()
    if source.suffix.lower() in (".stp", ".step") and destination.suffix.lower() == ".json":
        with TemporaryDirectory() as tmp:
            local = Path(tmp) / "part.step"
            local.write_bytes(data)
            patch = read_step(local)
        patch["source_link"] = dict(application="STEP", document=source.name,
                                    sha256=hashlib.sha256(data).hexdigest())
        output = json.dumps({"format":"mechspc.patch/1", "changes":patch}, indent=2).encode()
    elif source.suffix.lower() == ".json" and destination.suffix.lower() in (".step", ".stp"):
        parsed = json.loads(data)
        design = parsed.get("design", parsed)
        with TemporaryDirectory() as tmp:
            local = Path(tmp) / "part.step"
            write_step(design, local)
            check = read_step(local)
            require(all(math.isclose(x,y,rel_tol=1e-8)
                        for x,y in zip(dimensions(design), dimensions(check))))
            output = local.read_bytes()
    else:
        raise ValueError("Convert STEP to JSON or design JSON to STEP")
    with destination.open("xb") as stream:
        stream.write(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        convert(args.source, args.destination)
    except Exception as exc:
        parser.error(str(exc))
