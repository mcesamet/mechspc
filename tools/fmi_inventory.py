"""Bounded FMI 2.0 Co-Simulation metadata inventory. Never unpack or load a model."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
import stat
import struct
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

LIMIT = 64 * 1024**2
XML_LIMIT = 2 * 1024**2
KINDS = {"Real", "Integer", "Boolean", "String", "Enumeration"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def description(raw):
    # Bound the central directory before ZipFile constructs Python objects.
    require(22 <= len(raw) <= LIMIT and raw.startswith(b"PK\x03\x04"), "Invalid FMU size or signature")
    sig, disk, start, count, total, size, offset, comment = struct.unpack("<4s4H2LH", raw[-22:])
    require(sig == b"PK\x05\x06" and not (disk or start or comment) and count == total
            and 0 < total <= 2048 and size <= 512*1024 and offset + size == len(raw)-22,
            "Expected a bounded single-disk ZIP without a comment")
    names = set()
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        require(len(entries) == total, "Inconsistent ZIP entry count")
        require(sum(e.file_size for e in entries) <= 512*1024**2, "Excessive expanded size")
        for entry in entries:
            name = entry.orig_filename
            key = name.removesuffix("/").casefold()
            require(name == entry.filename and 0 < len(name) <= 256 and key not in names
                    and not re.search(r"[\x00-\x1f\x7f\\:]", name)
                    and all(part and not part.endswith((" ", ".")) for part in key.split("/")),
                    "Ambiguous or unsafe member name")
            names.add(key)
            require(not entry.flag_bits & 1 and entry.compress_type in (ZIP_STORED, ZIP_DEFLATED)
                    and stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG, stat.S_IFDIR),
                    "Encrypted, linked or unsupported archive member")
        require("modelDescription.xml" in archive.namelist(), "Missing root modelDescription.xml")
        info = archive.getinfo("modelDescription.xml")
        require(0 < info.file_size <= XML_LIMIT and info.compress_size <= XML_LIMIT + 4096,
                "Excessive model description")
        with archive.open(info) as stream:
            xml = stream.read(XML_LIMIT + 1)
        require(len(xml) == info.file_size, "Truncated model description")
        return xml, total


class BoundedTree(ET.TreeBuilder):
    depth = count = 0

    def start(self, tag, attrs):
        self.depth += 1
        self.count += 1
        require(self.depth <= 32 and self.count <= 25000 and len(attrs) <= 64, "XML limits exceeded")
        return super().start(tag, attrs)

    def end(self, tag):
        self.depth -= 1
        return super().end(tag)


def label(value):
    require(value and value.strip() == value and len(value) <= 512 and value.isprintable(), "Invalid label")
    return value


def scalar(value):
    require(len(value) <= 64 and re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?", value, re.ASCII),
            "Invalid number")
    result = float(value)
    require(math.isfinite(result) and (result or not re.search("[1-9]", re.split("[Ee]", value)[0])),
            "Out-of-range number")
    return result


def uint(value):
    require(re.fullmatch("[0-9]{1,10}", value or "") and int(value) < 2**32, "Invalid unsigned integer")
    return int(value)


def one(parent, tag, required=True):
    children = parent.findall(tag)
    require(len(children) == 1 or (not required and not children), "Missing or duplicate " + tag)
    return children[0] if children else None


def metadata(xml):
    require(0 < len(xml) <= XML_LIMIT, "Excessive XML size")
    text = xml.decode("utf-8-sig")
    text = re.sub(r"^<\?xml\s+[^<>?]{1,180}\?>", "", text)
    require(not re.search(r"\x00|<![^-]|<!-(?!-)|<\?", text), "Unsupported XML declaration or directive")
    root = ET.fromstring(text, parser=ET.XMLParser(target=BoundedTree()))
    require(root.tag == "fmiModelDescription" and root.get("fmiVersion") == "2.0", "Expected FMI 2.0")
    cs = one(root, "CoSimulation")
    identifier = cs.get("modelIdentifier", "")
    require(re.fullmatch("[A-Za-z_][A-Za-z_0-9]{0,254}", identifier), "Invalid model identifier")
    capabilities = {}
    for key in ("canHandleVariableCommunicationStepSize", "canInterpolateInputs",
                "canGetAndSetFMUstate", "canSerializeFMUstate", "needsExecutionTool"):
        value = cs.get(key, "false")
        require(value in ("true", "false", "0", "1"), "Invalid declared capability")
        capabilities[key] = value in ("true", "1")
    experiment = one(root, "DefaultExperiment", False)
    defaults = {}
    if experiment is not None:
        for key in ("startTime", "stopTime", "stepSize", "tolerance"):
            if key in experiment.attrib:
                defaults[key] = scalar(experiment.get(key))
        require(defaults.get("stepSize", 1) > 0 and defaults.get("tolerance", 1) > 0 and
                ("stopTime" not in defaults or defaults["stopTime"] > defaults.get("startTime", 0)),
                "Invalid experiment interval or step")
    units, types = {}, {}
    for group in ("UnitDefinitions", "TypeDefinitions"):
        one(root, group, False)
    for unit in root.findall("UnitDefinitions/Unit"):
        name = label(unit.get("name"))
        require(name not in units, "Duplicate unit")
        base = one(unit, "BaseUnit", False)
        if base is not None:
            require(set(base.attrib) <= set("kg m s A K mol cd rad factor offset".split()), "Unknown base unit")
            for k, v in base.attrib.items():
                if k in ("factor", "offset"):
                    require(scalar(v) != 0 or k == "offset", "Zero unit factor")
                else:
                    require(re.fullmatch(r"[+-]?[0-9]{1,9}", v), "Invalid SI exponent")
        units[name] = dict(base.attrib) if base is not None else None
    for t in root.findall("TypeDefinitions/SimpleType"):
        name = label(t.get("name"))
        require(name not in types and len(t) == 1 and t[0].tag in KINDS, "Duplicate or invalid type")
        types[name] = t[0]
    variables, names, references = [], set(), set()
    container = one(root, "ModelVariables")
    require(0 < len(container) <= 4096, "Expected 1–4096 variables")
    for index, node in enumerate(container, 1):
        name = label(node.get("name"))
        ref = uint(node.get("valueReference"))
        require(node.tag == "ScalarVariable" and name not in names and len(node) == 1
                and node[0].tag in KINDS, "Duplicate name or unsupported scalar variable")
        names.add(name)
        item = node[0]
        key = ("Integer" if item.tag == "Enumeration" else item.tag, ref)
        require(key not in references, "Aliased value references are unsupported")
        references.add(key)
        declared = item.get("declaredType")
        inherited = {}
        if declared is not None:
            require(declared in types and types[declared].tag == item.tag, "Unknown or incompatible declared type")
            inherited = types[declared].attrib
        unit = item.get("unit", inherited.get("unit"))
        require(unit is None or (item.tag == "Real" and unit in units), "Unresolved unit")
        role = node.get("causality", "local")
        variability = node.get("variability", "continuous")
        require(role in ("parameter", "calculatedParameter", "input", "output", "local", "independent")
                and variability in ("constant", "fixed", "tunable", "discrete", "continuous"),
                "Unsupported variable role or variability")
        variables.append(dict(index=index, name=name, valueReference=ref, type=item.tag,
                              declaredType=declared, causality=role, variability=variability,
                              quantity=item.get("quantity", inherited.get("quantity")), unit=unit))
    outputs = one(one(root, "ModelStructure"), "Outputs", False)
    indices = []
    if outputs is not None:
        for unknown in outputs:
            require(unknown.tag == "Unknown", "Unexpected output metadata")
            indices.append(uint(unknown.get("index")))
    require(indices == [v["index"] for v in variables if v["causality"] == "output"],
            "Output indices disagree with the variable list")
    return dict(modelName=label(root.get("modelName")), guid=label(root.get("guid")),
                generationTool=root.get("generationTool"), fmiVersion="2.0", modelIdentifier=identifier,
                capabilities=capabilities, defaultExperiment=defaults, units=units, variables=variables,
                outputs=indices, missingPortUnits=[v["name"] for v in variables
                    if v["causality"] in ("input", "output") and v["type"] == "Real" and v["unit"] is None])


def inspect(path):
    require(path.is_file() and path.suffix.lower() == ".fmu", "Select one local .fmu file")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    return inspect_bytes(raw)


def inspect_bytes(raw):
    xml, count = description(raw)
    return dict(format="mechspc.fmi-inventory/1", archive_sha256=sha256(raw).hexdigest(),
                bytes=len(raw), entries=count, xml_sha256=sha256(xml).hexdigest(),
                executed=False, **metadata(xml))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(inspect(args.file), indent=2, allow_nan=False))
    except (OSError, ValueError, ET.ParseError, BadZipFile, zlib.error, NotImplementedError, EOFError) as exc:
        parser.error(str(exc))
