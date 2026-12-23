"""Validate the SI expressions against exact vectors and pin their evidence."""

import ast
import csv
import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "services/api/equations.json"
SOURCES = (
    "crates/core/src/lib.rs", "crates/core/src/radio.rs", "crates/native/src/lib.rs",
    "crates/radio/src/main.rs", "services/api/science.py", "services/api/equations.py",
    "verification/Physics.lean", "verification/Vectors.lean", "lean-toolchain",
    "crates/core/tests/physics.csv", "crates/core/tests/physics.rs",
)
# Exponents in kg, m, s, K.
DIM = {
    "1": (0, 0, 0, 0), "Hz": (0, 0, -1, 0), "s": (0, 0, 1, 0),
    "m": (0, 1, 0, 0), "m/s": (0, 1, -1, 0), "m³": (0, 3, 0, 0),
    "kg": (1, 0, 0, 0), "kg/m³": (1, -3, 0, 0), "W": (1, 2, -3, 0),
    "K": (0, 0, 0, 1), "1/K": (0, 0, 0, -1), "J": (1, 2, -2, 0),
    "J s": (1, 2, -1, 0), "J/K": (1, 2, -2, -1),
}


def calculate(node, values):
    """Interpret only rational arithmetic. Never execute register code."""
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return Fraction(node.value), DIM["1"]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        x, d = calculate(node.operand, values)
        return -x, d
    if isinstance(node, ast.BinOp):
        x, a = calculate(node.left, values)
        y, b = calculate(node.right, values)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            if a != b:
                raise ValueError("incompatible dimensions")
            return (x + y if isinstance(node.op, ast.Add) else x - y), a
        if isinstance(node.op, ast.Mult):
            return x * y, tuple(i + j for i, j in zip(a, b))
        if isinstance(node.op, ast.Div):
            return x / y, tuple(i - j for i, j in zip(a, b))
    raise ValueError(ast.dump(node))


def validate(data):
    items = data["equations"]
    proof = (ROOT / "verification/Physics.lean").read_text()
    assert len(items) == len({e["id"] for e in items}) == 14
    assert len({e["output"]["field"] for e in items}) == len(items)
    assert sorted(e["fixture_column"] for e in items) == list(range(15, 29))
    with (ROOT / "crates/core/tests/physics.csv").open() as f:
        rows = [list(map(Fraction, r)) for r in csv.reader(f)]
    assert len(rows) >= 4
    for e in items:
        assert e["version"] > 0 and e["latex"] and e["assumptions"]
        assert e["reference"] in ("docs/RADIO.md", "docs/GLASS.md", "docs/CAMERA.md")
        assert (ROOT / e["reference"]).is_file()
        for kind, key in (("def", "definition"), ("theorem", "theorem")):
            assert re.search(rf"^{kind} {re.escape(e[key])}\b", proof, re.M), e["id"]
        path, symbol = e["implementation"].split("#")
        assert path in SOURCES and f"fn {symbol}(" in (ROOT / path).read_text()
        tree = ast.parse(e["expression_si"], mode="eval").body
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        assert names - data["constants"].keys() == set(e["inputs"])
        output = e["output"]
        for row in rows:
            raw = dict(zip("f r v n D a T B R P eta A t dT".split(), row[:14], strict=True))
            raw.update(V=1250, rho=Fraction("2.7"), L=20, alpha=23, z=2)
            values = {k: (Fraction(v), DIM[u]) for k, (v, u) in data["constants"].items()}
            for name in e["inputs"]:
                var = data["variables"][name]
                values[name] = raw[name] * Fraction(var["to_si"]), DIM[var["si"]]
            expected = row[e["fixture_column"] - 1] * Fraction(output["to_si"])
            assert calculate(tree, values) == (expected, DIM[output["si"]]), e["id"]


def revision(data):
    digest = hashlib.sha256(json.dumps(dict(data, revision=""), sort_keys=True).encode())
    for path in SOURCES:
        digest.update(path.encode())
        digest.update(hashlib.sha256((ROOT / path).read_bytes()).digest())
    return digest.hexdigest()


if __name__ == "__main__":
    register = json.loads(REGISTER.read_text())
    validate(register)
    current = revision(register)
    if sys.argv[1:] == ["--refresh"]:
        register["revision"] = current
        REGISTER.write_text(json.dumps(register, ensure_ascii=False, indent=2) + "\n")
    if register["revision"] != current:
        sys.exit("Stale equation evidence. Review changes and follow docs/VERIFICATION.md")
    print("Checked SI dimensions, rational vectors and register", current)
