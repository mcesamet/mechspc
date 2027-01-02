"""Build a review request from the working copy of an exact Git candidate."""
from hashlib import sha256
import json
import subprocess

from tools import equations

EQUATION_CHECKS = ("source_edition", "units_and_domain", "independent_derivation",
                   "independent_case", "boundary_and_negative", "uncertainty_and_limits")


def encode(data):
    return (json.dumps(data, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(data):
    return sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=equations.ROOT, text=True).strip()


def clean_source():
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("Use a clean candidate checkout and keep evidence outside it")
    return dict(commit=git("rev-parse", "HEAD"), tree=git("rev-parse", "HEAD^{tree}"))


def engineering(source):
    if not __debug__:
        raise ValueError("Equation validation requires assertions")
    data = json.loads(equations.REGISTER.read_bytes())
    equations.validate(data)
    if data["revision"] != equations.revision(data):
        raise ValueError("Stale equation evidence")
    sources = set(equations.SOURCES) | {entry["reference"] for entry in data["equations"]}
    sources.update({"services/api/equations.json", "tools/equations.py", "tools/check-physics.sh"})
    files = {p: digest((equations.ROOT / p).read_bytes()) for p in sorted(sources)}
    items = {}
    for entry in data["equations"]:
        items[entry["id"]] = dict(
            version=entry["version"], output=entry["output"], owner_role=entry["owner_role"],
            inputs={name: data["variables"][name] for name in entry["inputs"]},
            assumptions=entry["assumptions"], implementation=entry["implementation"],
            expression_si=entry["expression_si"], reference=entry["reference"],
            theorem=entry["theorem"], definition=entry["definition"],
            fixture=entry.get("fixture", data["evidence"]["fixture"]),
            column=entry["fixture_column"], test=entry.get("test", data["evidence"]["test"]),
            checks=list(EQUATION_CHECKS))
    return dict(format="mechspc.engineering-packet/1", source=source, register=data["revision"],
                lean=data["lean_version"], evidence=data["evidence"], constants=data["constants"],
                sources=files, subjects=items)
