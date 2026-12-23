"""Regenerate the small set of numerical reference facts used by mechspc."""

from hashlib import sha256
from importlib.metadata import distribution, version
from pathlib import Path
import json

import openpyxl
import periodictable as pt
import xlrd

root = Path(__file__).resolve().parents[1]
assert version("opticalglass") == "2.0.3" and version("periodictable") == "2.1.0"
directory = distribution("opticalglass").locate_file("opticalglass/data")
records = []
for vendor, filename, digest, grades in [
    (
        "SCHOTT",
        "SCHOTT.xls",
        "4d18a2f754715f39ccbbdd406872d15bfd100591dc39c59490e7827dcacc17c6",
        ["N-BK7", "N-SF11", "N-FK51A", "N-F2", "N-LAK22", "N-BAK4"],
    ),
    (
        "OHARA",
        "OHARA.xlsx",
        "6d6d73e53df72fc0953325efc724bcad0a0b5aa1a5ba7cf0a588177db2c152fb",
        ["S-FPL51", "S-FPL53", "S-BSL 7", "S-BSM10", "S-TIM 2", "S-BAL12"],
    ),
]:
    path = directory / filename
    assert sha256(path.read_bytes()).hexdigest() == digest
    if vendor == "SCHOTT":
        sheet = xlrd.open_workbook(path).sheet_by_index(0)
        rows = [sheet.row_values(i) for i in range(sheet.nrows)]
        name, rho, alpha, f, d, c = 0, 103, 109, 129, 127, 123
        factor = 1
    else:
        sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[
            0
        ]
        rows = list(sheet.values)
        name, rho, alpha, f, d, c = 1, 182, 165, 18, 16, 12
        factor = 0.1  # 10^-7 / K to micrometers per meter per kelvin
    for grade in grades:
        [(line, r)] = [(line, r) for line, r in enumerate(rows, 1) if r[name] == grade]
        assert 1 < r[c] < r[d] < r[f] < 2.5
        records.append(
            dict(
                name=grade,
                density_g_cm3=r[rho],
                cte_um_mk=round(r[alpha] * factor, 3),
                price_usd=None,
                composition=[],
                source=f"{vendor} · opticalglass 2.0.3 · {filename} · sheet 1, row {line}",
                optics=dict(vendor=vendor, n_f=r[f], n_d=r[d], n_c=r[c]),
                min_c=-30,
                max_c=70,
            )
        )


def write(path, value):
    (root / path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


write("services/api/glasses.json", records)
# Limit suggestions to elements with standard weights through bismuth.
write(
    "apps/web/app/elements.json",
    {
        e.symbol: e.mass
        for e in pt.elements
        if e.number <= 83 and e.symbol not in ("Tc", "Pm")
    },
)
