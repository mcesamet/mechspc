"""Check both first-order and finite-angle rays, surface by surface."""
from hashlib import sha256
from importlib.metadata import version
from math import isfinite

from . import engines
from .transfer import LINES, encoded, require


LIMIT_UM = 1e-7
HEIGHT_MM = 2e-10
SLOPE = 2e-12


def compare(table, expected):
    measurements = []
    peak_y = peak_u = peak_focus = 0.
    slopes = dict(paraxial=-0.01, marginal=-1 / (2 * table["f_number"]))
    for (key, wavelength, _), ref in zip(LINES, expected["lines"], strict=True):
        require(wavelength == ref["wavelength_nm"], "Spectral line mismatch")
        for sign in (0, -1, 1):
            shifts = {"rayoptics": {}, "optiland": {}}
            for air in (True, False):
                planes = list(engines.rows(table, key, sign, air))
                args = planes, wavelength, slopes["paraxial"], slopes["marginal"]
                traces = dict(rayoptics=engines.rayoptics(*args), optiland=engines.optiland(*args))
                for mode, initial in slopes.items():
                    paths = [engine[mode] for engine in traces.values()]
                    require(all(len(t) == len(planes) for t in paths), "Incomplete trace")
                    for (h1, u1), (h2, u2) in zip(*paths, strict=True):
                        require(all(map(isfinite, (h1, u1, h2, u2))), "Nonfinite ray")
                        peak_y = max(peak_y, abs(h1 - h2))
                        peak_u = max(peak_u, abs(u1 - u2))
                    for name, trace in traces.items():
                        y, u = trace[mode][-1]
                        require(abs(u - initial) <= SLOPE, "Direction changed across a parallel stack")
                        # Positive displacement is downstream. Difference two intercepts at the same plane.
                        field = mode + "_um"
                        if air:
                            shifts[name][field] = 1000 * y / u
                        else:
                            shifts[name][field] -= 1000 * y / u
            reference = dict(paraxial_um=ref["paraxial_um"] + sign * ref["tolerance_um"])
            if sign == 0:
                reference["marginal_um"] = ref["marginal_um"]
            for field, value in reference.items():
                for result in shifts.values():
                    peak_focus = max(peak_focus, abs(result[field] - value))
            for field in ("paraxial_um", "marginal_um"):
                peak_focus = max(peak_focus, abs(shifts["rayoptics"][field] - shifts["optiland"][field]))
            measurements.append(dict(line=key, wavelength_nm=wavelength, thickness_offset=sign,
                                     workbench=reference, **shifts))
    require(peak_y <= HEIGHT_MM and peak_u <= SLOPE and peak_focus <= LIMIT_UM,
            "Trace or focus displacement exceeds the comparison limit")
    return dict(format="mechspc.plate-comparison/1", table_sha256=sha256(encoded(table)).hexdigest(),
                project_sha256=table["source_sha256"], versions={n: version(n) for n in ("rayoptics", "optiland")},
                rows=measurements, max_abs_focus_um=peak_focus, max_abs_height_mm=peak_y, max_abs_slope=peak_u,
                limits=dict(focus_um=LIMIT_UM, height_mm=HEIGHT_MM, slope=SLOPE), physical_validation=False)
