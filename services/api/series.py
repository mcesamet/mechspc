"""Delimited temperature series, one specimen and source per file."""
import csv
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import StringIO

from evidence import UNITS

HEADER = ("stock,source,revision,license,method,conditions,correlation,temperature,temperature_unit,"
          "cte,cte_u,cte_unit,conductivity,conductivity_u,conductivity_unit,specific_heat,specific_heat_u,specific_heat_unit")
SCALES = {
    "cte": UNITS["cte"],
    "conductivity": {"W/m/K": "1", "W/cm/K": "100"},
    "specific_heat": {"J/kg/K": "1", "J/g/K": "1000", "kJ/kg/K": "1000"},
}
TARGET = {"cte": "cte_um_mk", "conductivity": "conductivity_w_mk", "specific_heat": "heat_capacity_j_kgk"}


def point(row):
    t = Decimal(row["temperature"])
    t = t - {"K": Decimal("273.15"), "degC": 0}[row["temperature_unit"]]
    result = dict(temperature_c=float(t))
    for key, target in TARGET.items():
        u = row[key+"_u"]
        unit = row[key+"_unit"]
        if key != "cte" and not (row[key] or u or unit):
            continue
        scale = Decimal(SCALES[key][unit])
        result[target] = float(Decimal(row[key]) * scale)
        if u:
            result["heat_capacity_u" if key == "specific_heat" else key+"_u"] = float(Decimal(u)*scale)
    return result


def series(base, text, warnings):
    stock = base["stocks"][base["selected"]]
    if stock["optics"] or stock["thermal"] or stock["curve"] or stock["min_c"] is not None:
        raise ValueError("Use a separate stock to preserve existing thermal data, bounds or curves")
    rows = csv.reader(StringIO(text), strict=True)
    header = HEADER.split(",")
    points = []
    try:
        if next(rows, []) != header:
            raise ValueError("Use the documented temperature series header")
        for cells in rows:
            row = dict(zip(header, (v.strip() for v in cells), strict=True))
            key = tuple(row[k] for k in header[:7])
            if not all(key) or key[0] != stock["name"] or points and key != identity:
                raise ValueError("Use one matching stock and one complete source record")
            identity = key
            points.append(point(row))
            if len(points) > 100:
                raise ValueError("At most 100 points per series")
    except (csv.Error, InvalidOperation, KeyError):
        raise ValueError("Check CSV quoting, numeric values and temperature series units") from None
    if len(points) < 2:
        raise ValueError("Supply at least two points")
    ref = " · ".join(identity[1:6])
    stock.update(curve=dict(reference=ref, correlation=identity[6], points=points), cte_um_mk=None)
    if stock["provenance"]:
        stock["provenance"]["expansion"] = None
    base["last_lab_import"] = f"Series · {ref} · SHA256 {sha256(text.encode()).hexdigest()}"
    warnings.append("The series replaces scalar expansion and its citation. Verify source rights and the measured range.")
    return base
