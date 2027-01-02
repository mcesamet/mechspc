"""Trace the same ray in each engine without inferring glass from a vendor name."""
import math

import numpy as np
from optiland.materials.ideal import IdealMaterial
from optiland.optic import Optic
from optiland.rays.real_rays import RealRays
from rayoptics.elem.surface import Surface
from rayoptics.parax.firstorder import paraxial_trace
from rayoptics.raytr.raytrace import trace_raw
from rayoptics.seq.gap import Gap


def rows(table, key, sign, air):
    yield -table["launch_z_mm"], 1.0
    for face in table["surfaces"]:
        yield (face["distance_mm"] + sign * face["tolerance_mm"], 1.0 if air else face["n_after"][key])
    yield 0.0, 1.0


def rayoptics(planes, wavelength_nm, slope, marginal):
    def path():
        for i, (step, index) in enumerate(planes):
            mode = "dummy" if i in (0, len(planes)-1) else "transmit"
            transform = np.eye(3), np.array([0., 0., step])
            yield Surface(interact_mode=mode), Gap(step), transform, index, 1

    paraxial, _ = paraxial_trace(path(), 0, [1., slope], [1., 0.])
    direction = np.array([0., marginal, 1.]) / math.hypot(1, marginal)
    ray, _, _ = trace_raw(path(), np.array([0., 1., 0.]), direction, wavelength_nm)
    return dict(paraxial=[(float(h), float(u)) for h, u, *_ in paraxial],
                marginal=[(float(point[1]), float(d[1] / d[2])) for point, d, *_ in ray])


def optiland(planes, wavelength_nm, slope, marginal):
    optic = Optic()
    wavelength_um = wavelength_nm / 1000
    for i, (step, index) in enumerate(planes):
        optic.surfaces.add(index=i, thickness=step, material=IdealMaterial(n=index), is_stop=i == 1)
    optic.wavelengths.add(value=wavelength_um, is_primary=True)
    # Optiland z is relative to the first optical face. RayOptics starts at the object.
    start = -planes[0][0]
    heights, slopes = optic.paraxial.trace_generic(1., slope, start, wavelength_um)
    axial = 1 / math.hypot(1, marginal)
    ray = RealRays(0., 1., start, 0., marginal * axial, axial, 1., wavelength_um)
    actual = []
    for surface in optic.surfaces:
        ray = surface.trace(ray)
        actual.append((float(ray.y[0]), float(ray.M[0] / ray.N[0])))
    return dict(paraxial=[(float(y), float(u)) for y, u in zip(heights[:, 0], slopes[:, 0], strict=True)],
                marginal=actual)
