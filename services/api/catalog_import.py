"""Bounded CSV previews. Never write to revision storage."""

import csv
import io
from pydantic import ConfigDict, Field, ValidationError
from materials import Label, Record
from science import Stock
from procurement import Pack


class ImportRequest(Record):
    model_config = ConfigDict(str_strip_whitespace=False)
    text: str = Field(min_length=1, max_length=100000)
    existing: list[Label] = Field(default_factory=list, max_length=30)


LINK = {"identity_kind", "identity_key", "identity_formula"}
REQUIRED = {"name", "density_g_cm3", "source"}
NUMBERS = {"density_g_cm3", "cte_um_mk", "price_usd", "min_c", "max_c", "end_cte"}
IDENTITY = {
    "grade",
    "condition",
    "reference",
    "supplier",
    "lot",
    "quote_date",
    "quote_valid_until",
}


def preview(request: ImportRequest):
    reader = csv.reader(
        io.StringIO(request.text.lstrip("\ufeff"), newline=""), strict=True
    )
    errors, items = [], []
    seen = {key.strip().casefold() for key in request.existing}
    try:
        header = [cell.strip() for cell in next(reader, [])]
        if len(header) != len(set(header)) or not REQUIRED.issubset(header):
            raise ValueError(
                "Provide unique columns including name, density_g_cm3 and source"
            )
        unknown = set(header) - REQUIRED - NUMBERS - IDENTITY - Pack.model_fields.keys() - LINK
        if unknown:
            raise ValueError(f"Unknown columns: {', '.join(sorted(unknown))}")
        for cells in reader:
            if not cells:
                continue
            if len(items) + len(errors) >= 30:
                raise ValueError("Import at most 30 records at a time")
            try:
                row = dict(zip(header, (x.strip() for x in cells), strict=True))
                if not row["source"]:
                    raise ValueError("Provide a source")
                if row["name"].casefold() in seen:
                    raise ValueError("Duplicate material name")
                props = {k: float(row[k]) if row.get(k) else None for k in NUMBERS}
                identity = {k: row[k] for k in IDENTITY if row.get(k)}
                pack = {
                    key: (int(row[key]) if key == "minimum_packs" else float(row[key]))
                    for key in Pack.model_fields if row.get(key)
                }
                link = {key.removeprefix("identity_"): row[key] for key in LINK if row.get(key)}
                stock = Stock(
                    identity=link or None,
                    pack=pack or None,
                    name=row["name"],
                    source=row["source"],
                    provenance=identity or None,
                    **props,
                )
                seen.add(stock.name.casefold())
                items.append(stock)
            except ValidationError as exc:
                issue = exc.errors()[0]
                errors.append(
                    f"Line {reader.line_num} · {'.'.join(map(str, issue['loc']))} {issue['msg']}"
                )
            except ValueError as exc:
                errors.append(f"Line {reader.line_num} · {exc}")
    except (csv.Error, ValueError) as exc:
        errors.append(f"Line {reader.line_num} · {exc}")
    if not items and not errors:
        errors.append("Include at least one data row")
    if len(items) + len(request.existing) > 30:
        errors.append("Comparison would exceed 30 materials")
    return {"items": items, "errors": errors}
