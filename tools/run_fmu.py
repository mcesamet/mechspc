"""Explicit, offline execution of three pinned FMI 2.0 reference tests."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
from zipfile import ZipFile

from fmi_inventory import LIMIT, inspect_bytes, require
from twins.sandbox import invoke

ROOT = Path(__file__).resolve().parents[1]
PROFILES = {"Gain.fmu": "y", "Stair.fmu": "counter", "Dahlquist.fmu": "x"}


def prepare(path):
    with path.open("rb") as source:
        raw = source.read(LIMIT + 1)
    require(len(raw) <= LIMIT, "Oversized model")
    pins = json.loads((ROOT / "verification/fmi.json").read_bytes())
    digest = sha256(raw).hexdigest()
    name = next((p["file"] for p in pins if p["sha256"] == digest), None)
    require(name in PROFILES, "Archive is outside the execution allowlist")
    model = inspect_bytes(raw)
    with ZipFile(BytesIO(raw)) as archive:
        info = archive.getinfo("binaries/linux64/" + model["modelIdentifier"] + ".so")
        require(0 < info.file_size <= 8 * 1024**2, "Invalid binary size")
        binary = archive.read(info)
    return name, model, binary


def plan(name, model, samples=None, step_us=20000):
    variables = {v["name"]: v for v in model["variables"]}

    def ref(key, role, kind="Real"):
        var = variables[key]
        require(var["type"] == kind and var["causality"] == role, "Incorrect port binding")
        return var["valueReference"]

    gain = name == "Gain.fmu"
    integer = name == "Stair.fmu"
    require(samples is None or gain, "Only Gain accepts input samples")
    parameters, channel, values = [], None, []
    if gain:
        values = samples if samples is not None else [0] * 10 + [1] * 20 + [-0.5] * 20
        require(isinstance(values, list) and 1 <= len(values) <= 1000 and
                all(type(x) in (float, int) and -1e6 <= x <= 1e6 for x in values), "Invalid or missing input")
        require(type(step_us) is int and 1 <= step_us <= 100000 and step_us * len(values) <= 1000000,
                "Invalid input time grid")
        channel = ref("u", "input")
        parameters = [[ref("k", "parameter"), 2.5]]
        expected = [2.5 * x for x in [values[0], *values]]
        tolerance = 1e-10
    elif integer:
        step_us = 100000
        expected = [1 + i // 10 for i in range(36)]
        tolerance = 0
    else:
        step_us = 100000
        expected = [9**i / 10**i for i in range(21)]
        tolerance = 2e-15  # Compare the declared Euler scheme to exact rational powers.
    request = dict(guid=model["guid"], count=len(expected) - 1, step_us=step_us,
                   input=channel, output=ref(PROFILES[name], "output", "Integer" if integer else "Real"),
                   integer=integer, parameters=parameters, values=values)
    return request, expected, tolerance


def compare(result, expected, tolerance):
    require(type(result) is list and len(result) == 2, "Missing reset trace")
    for trace in result:
        require(type(trace) is list and len(trace) == len(expected) and
                all(type(x) in (int, float) and abs(x) <= 1e8 for x in trace),
                "Invalid worker trace")
    first, replay = result
    require(first == replay, "Reset replay diverged")
    error = max(abs(x - y) for x, y in zip(first, expected, strict=True))
    require(error <= tolerance, f"Reference mismatch: {error} exceeds {tolerance}")
    return error


def execute(path, samples=None, step_us=20000, *, expected_archive=None):
    name, model, binary = prepare(path)
    require(expected_archive is None or expected_archive == model["archive_sha256"], "Model revision mismatch")
    request, expected, tolerance = plan(name, model, samples, step_us)
    result = invoke(binary, request)
    error = compare(result, expected, tolerance)
    continuous = None
    if name == "Dahlquist.fmu":
        exact = [math.exp(-i / 10) for i in range(len(expected))]
        difference = max(abs(a - b) for a, b in zip(exact, result[0], strict=True))
        # -log(1-h)-h <= h²/(2(1-h)), max(t exp(-t)) = 1/e.
        bound = 1 / (18 * math.e)
        require(difference <= bound, "Euler truncation bound exceeded")
        continuous = dict(exact=exact, max_abs_error=difference, bound=bound)
    return dict(continuous=continuous, format="mechspc.fmi-run/1", profile=name, model=model["modelName"],
                archive_sha256=model["archive_sha256"], binary_sha256=sha256(binary).hexdigest(),
                xml_sha256=model["xml_sha256"], output=PROFILES[name], request=request,
                times_us=[i * request["step_us"] for i in range(len(expected))],
                observed=result[0], reference=expected, reset_equal=True,
                missing_port_units=model["missingPortUnits"], max_abs_error=error, tolerance=tolerance)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args.file), allow_nan=False))
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
