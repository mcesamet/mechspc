"""Write an original synthetic test mesh with VTK. Temperatures are prescribed."""
from math import sin, cos, exp, pi
import sys
from vtkmodules.vtkCommonCore import vtkPoints, vtkDoubleArray, vtkFloatArray
from vtkmodules.vtkCommonDataModel import vtkUnstructuredGrid, VTK_HEXAHEDRON
from vtkmodules.vtkIOXML import vtkXMLUnstructuredGridWriter


def build():
    grid = vtkUnstructuredGrid()
    points = vtkPoints()
    points.SetDataTypeToDouble()
    grid.SetPoints(points)
    n = 48
    zsteps = 8
    indexes = {}
    temperature = vtkFloatArray()
    temperature.SetName("T")
    radius = vtkDoubleArray()
    radius.SetName("Radius")
    velocity = vtkDoubleArray()
    velocity.SetName("U")
    velocity.SetNumberOfComponents(3)
    stamp = vtkDoubleArray()
    stamp.SetName("TimeValue")
    stamp.InsertNextValue(0.75)

    def vertex(step, layer, height):
        key = (step % n, layer, height)
        if key not in indexes:
            a = (step % n) * 2 * pi / n
            r = (17, 22, 26)[layer]
            indexes[key] = points.InsertNextPoint(r * cos(a), r * sin(a), height * 4.0)
            radius.InsertNextValue(r)
        return indexes[key]

    for k in range(zsteps):
        for i in range(n):
            for j in range(2):
                if j and (i % 4 or k in (0, zsteps - 1)):
                    continue
                ids = [vertex(i + s, j + t, k + h) for h in (0, 1)
                       for s, t in ((0, 0), (0, 1), (1, 1), (1, 0))]
                grid.InsertNextCell(VTK_HEXAHEDRON, 8, ids)
                theta = (i + 0.5) * 2 * pi / n
                temperature.InsertNextValue(319 + 12 * cos(theta + 1.3) - 13 * j +
                                            18 * exp(-0.3 * (k - 3.5) ** 2))
                velocity.InsertNextTuple3(-2 * sin(theta), 2 * cos(theta), 0.1 * k)

    grid.GetPointData().SetScalars(radius)
    grid.GetCellData().SetScalars(temperature)
    grid.GetCellData().SetVectors(velocity)
    grid.GetFieldData().AddArray(stamp)
    writer = vtkXMLUnstructuredGridWriter()
    writer.SetInputData(grid)
    writer.WriteToOutputStringOn()
    writer.SetDataModeToAscii()
    if writer.Write() != 1:
        raise RuntimeError("VTK writer failed")
    return writer.GetOutputString().encode('ascii')


if __name__ == "__main__":
    sys.stdout.buffer.write(build())
