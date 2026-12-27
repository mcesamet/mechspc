"""Read-only exchange adapters shared by REST and the local MCP bridge."""

from configparser import ConfigParser, Error
import json
from hashlib import sha256
import math
from typing import Literal

from pydantic import ConfigDict, Field, ValidationError

from catalog_import import ImportRequest, preview
from materials import Record
from science import Design, Stock
from evidence import transfer
from series import series
from polymers import apply_evidence
from laboratory import apply_run, read_csv


class Exchange(Record):
    model_config = ConfigDict(str_strip_whitespace=False)
    base: Design
    format: Literal["project", "patch", "materials", "csv", "fcmat", "dxf", "lab", "lab_csv", "fenics", "polymer", "evidence", "select_source", "series"]
    text: str = Field(min_length=1, max_length=2_000_000)


def unique_keys(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Repeated JSON key")
    return data


def card_fields(text):
    """Quoted scalars in current FreeCAD cards. Never construct YAML objects."""
    if text.lstrip().startswith("["):
        parser = ConfigParser(interpolation=None, delimiters=("=",))
        parser.read_string(text)
        fields = parser["Mechanical"] if "Mechanical" in parser else parser["General"]
        return {"Name": parser["General"]["Name"], "Density": fields["Density"]}
    section = model = ""
    pairs = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") or line == "---":
            continue
        level = len(line) - len(line.lstrip())
        key, sep, raw = line.strip().partition(":")
        if (level == 4 and section == "General") or (
                level > 4 and section == "Models" and model.endswith("Arrays")):
            continue
        if not sep or level not in (0, 2, 4):
            raise ValueError("Unsupported FreeCAD card structure")
        if level == 0:
            section, model = key, ""
        elif level == 2 and section == "Models":
            model = key
        elif ((level == 2 and section == "General" and key in
               ("Name", "UUID", "Author", "License", "SourceURL")) or
              (level == 4 and section == "Models" and model in
               ("LinearElastic", "Linear Elastic", "Density", "Thermal") and key in
               ("Density", "ThermalExpansionCoefficient"))):
            value = json.loads(raw.strip())
            if not isinstance(value, str):
                raise ValueError("Expected a quoted FreeCAD field")
            pairs.append((key, value))
    return unique_keys(pairs)


def material_card(text):
    data = card_fields(text)
    density, unit = data["Density"].split()
    scale = {"kg/m^3": .001, "kg/m³": .001, "g/cm^3": 1, "g/cm³": 1,
             "kg/mm^3": 1e6}[unit]
    cte = None
    if "ThermalExpansionCoefficient" in data:
        value, basis = data["ThermalExpansionCoefficient"].split()
        cte = float(value) * {"m/m/K": 1e6, "1/K": 1e6, "µm/m/K": 1}[basis]
    source = " · ".join(["FreeCAD card", data["Name"]] +
                        [data[k] for k in ("Author", "License", "UUID", "SourceURL") if k in data])
    rho = float(density)*scale
    metadata = dict(source=source, revision=sha256(text.encode()).hexdigest(),
                    method="FreeCAD scalar", conditions="Check original card",
                    license=data.get("License", "Unspecified"))
    readings = [dict(quantity="density", value=rho, unit="g/cm3", **metadata)]
    if cte is not None:
        readings.append(dict(quantity="cte", value=cte, unit="um/m/K", **metadata))
    # Preserve grade screening for the two generic FreeCAD polymer names.
    family = {"PEEK-Generic": "PEEK", "PTFE": "PTFE"}.get(data["Name"])
    identity = dict(kind="polymer", key=family) if family else None
    return Stock(name=data["Name"], identity=identity, density_g_cm3=rho, readings=readings,
                 price_usd=None, cte_um_mk=cte, source=source)


def dxf_profile(text):
    if len(text) > 500000:
        raise ValueError("Export just the profile as a DXF up to 500,000 characters")
    lines = text.splitlines()
    groups = [(int(k), v.strip()) for k, v in zip(lines[::2], lines[1::2], strict=True)]
    if not groups or groups[-1] != (0, "EOF"):
        raise ValueError("Expected an ASCII DXF ending in EOF")
    units, = [groups[i+1] for i, pair in enumerate(groups) if pair == (9, "$INSUNITS")]
    if units[0] != 70:
        raise ValueError("Missing DXF drawing units")
    scale = {1: 25.4, 2: 304.8, 4: 1., 5: 10., 6: 1000.}[int(units[1])]
    start, = [i+2 for i, pair in enumerate(groups) if pair == (0, "SECTION")
              and groups[i+1] == (2, "ENTITIES")]
    end = groups.index((0, "ENDSEC"), start)
    circles = []
    for code, value in groups[start:end]:
        if code == 0:
            if value != "CIRCLE" or len(circles) == 2:
                raise ValueError("Only one or two CIRCLE entities are supported")
            circles.append({})
        elif code in (10, 20, 30, 40, 39, 67, 210, 220, 230):
            if code in circles[-1] or not math.isfinite(float(value)):
                raise ValueError("Invalid circle field")
            circles[-1][code] = float(value)
    diameters = []
    for c in circles:
        if (c[40] <= 0 or c.get(230, 1) != 1 or any(c.get(k, 0) for k in (39, 67, 210, 220))
                or any(c.get(k, 0) != circles[0].get(k, 0) for k in (10, 20, 30))):
            raise ValueError("Use concentric planar model-space circles")
        # Both coordinates must be present even when the origin is zero.
        _ = c[10], c[20]
        diameters.append(2*c[40]*scale)
    return dict(shape="spacer" if len(circles) == 2 else "window",
                outer_mm=max(diameters), inner_mm=min(diameters) if len(circles) == 2 else 0)


def changes(request, warnings):
    base = request.base.model_dump()
    kind = request.format
    text = request.text.removeprefix("\ufeff")
    if kind in ("evidence", "select_source"):
        return transfer(base, json.loads(text, object_pairs_hook=unique_keys), kind, warnings)
    if kind == "series":
        return series(base, text, warnings)
    if kind == "polymer":
        return apply_evidence(base, json.loads(text, object_pairs_hook=unique_keys), text, warnings)
    if kind in ("lab", "lab_csv", "fenics"):
        data = read_csv(text) if kind == "lab_csv" else json.loads(text, object_pairs_hook=unique_keys)
        return apply_run(base, data, kind, text, warnings)
    if kind == "dxf":
        warnings.append("Profile only. Check retained thickness, materials and limits. Placement is discarded.")
        return {**base, **dxf_profile(text), "source_link": None}
    if kind == "csv":
        result = preview(ImportRequest(text=text, existing=[s.name for s in request.base.stocks]))
        if result["errors"]:
            raise ValueError(result["errors"][0])
        stocks = result["items"]
    elif kind == "fcmat":
        stocks = [material_card(text)]
        warnings.append("Mapped explicit name, density, available expansion and source metadata. Check conditions. Inheritance and other properties are excluded.")
    else:
        data = json.loads(text, object_pairs_hook=unique_keys)
        if kind == "materials":
            if isinstance(data, dict):
                if data.get("format") != "mechspc.materials/1":
                    raise ValueError("Expected a materials/1 package or stock array")
                data = data["stocks"]
            if not isinstance(data, list) or not 1 <= len(data) <= 30:
                raise ValueError("Expected 1–30 stocks")
            stocks = [Stock.model_validate(s) for s in data]
        else:
            if not isinstance(data, dict):
                raise ValueError("Expected a project object")
            if kind == "patch":
                if data.get("format") != "mechspc.patch/1" or set(data) != {"format", "changes"}:
                    raise ValueError("Expected a patch/1 envelope")
                patch = data["changes"]
                if not isinstance(patch, dict) or not patch or not patch.keys() <= Design.model_fields.keys():
                    raise ValueError("Provide named design fields with explicit units")
                warnings.append("Unspecified inputs come from the current draft. Check inherited materials and limits.")
                if patch.keys() & {"outer_mm", "inner_mm", "length_mm", "shape"} and "source_link" not in patch:
                    base.pop("source_link", None)
                return {**base, **patch}
            if "format" in data and data["format"] != "mechspc.project/1":
                raise ValueError("Unsupported project version")
            warnings.append("Replaces the draft. Saved outputs and verification are ignored. Save a copy first.")
            return data.get("design", data)
    return {**base, "stocks": [*request.base.stocks, *stocks]}


def exchange_preview(request: Exchange):
    warnings = []
    try:
        design = Design.model_validate(changes(request, warnings))
    except ValidationError as exc:
        raise ValueError(exc.errors()[0]["msg"]) from None
    except (Error, KeyError, IndexError, OverflowError, RecursionError):
        raise ValueError("Incomplete record or unsupported file layout or units") from None
    if any(s.library_origin for s in design.stocks):
        warnings.append("Foreign library version IDs are detached. Save imported materials as local versions.")
        for stock in design.stocks:
            if stock not in request.base.stocks:
                stock.library_origin = None
    if any(s.review for s in design.stocks):
        warnings.append("Review claims require local checks. Verify sources before relying on imported decisions.")
    before, after = request.base.model_dump(), design.model_dump()
    return dict(design=after, warnings=warnings,
                changed=[k for k in Design.model_fields if before.get(k) != after.get(k)])
