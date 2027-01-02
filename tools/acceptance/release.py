"""Offline release review. Never tag, sign, upload, deploy or operate equipment."""
import argparse
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from tools.equations import ROOT
from .criteria import AREAS, areas_packet, inspect_areas
from .packet import clean_source, digest, encode, engineering
from .records import EvidenceError, assess, authority, directory, read, require
from .templates import prepare


def prepare_areas(packet, target):
    require(not target.resolve().is_relative_to(ROOT.resolve()), "Keep private records outside Git")
    target.mkdir()
    equations = prepare(packet, target / "engineering", ROOT)
    areas = prepare(areas_packet(packet), target / "areas", ROOT)
    return dict(format="mechspc.release-request/1", source=packet["source"],
                engineering=equations, areas=areas, published=False)


def decision_packet(source, equations, areas):
    require(equations["status"] == areas["status"] == "complete", "Prior reviews incomplete")
    return dict(format="mechspc.release-decision/1", source=source,
                equation_decisions_sha256=digest(encode(equations)),
                area_decisions_sha256=digest(encode(areas)),
                subjects={"release": dict(checks=["minutes", "residual_risks", "approved_scope"])})


def owners(packet, folder, pin, now):
    approved, _ = authority(read(folder / "authority.json"), pin, digest(encode(packet)), packet["subjects"], now)
    return {p["public_key"] for p in approved.values() if p["role"] == "owner"}, {
        p["name"].casefold() for p in approved.values() if p["role"] == "owner"}


def evaluate(packet, root=None, *, now, engineering_pin=None, areas_pin=None, decision_pin=None, draft=False):
    plans = areas_packet(packet)
    if root is not None:
        directory(root)
    else:
        require(engineering_pin is None and areas_pin is None and decision_pin is None and not draft,
                "Missing private directory")
    eq = assess(packet, root / "engineering" if engineering_pin is not None else None, engineering_pin, now=now)
    groups = assess(plans, root / "areas" if areas_pin is not None else None, areas_pin, now=now)
    if areas_pin is not None:
        inspect_areas(plans, groups, eq, root / "areas", now)
    final = None
    if draft or decision_pin is not None:
        conclusion = decision_packet(packet["source"], eq, groups)
        if draft:
            require(decision_pin is None, "Already have decision authority")
            return prepare(conclusion, root / "decision", ROOT)
        final = assess(conclusion, root / "decision", decision_pin, now=now)
        people, _ = authority(read(root / "decision" / "authority.json"), decision_pin,
                              digest(encode(conclusion)), conclusion["subjects"], now)
        for scope, name, pin in [(packet, "engineering", engineering_pin), (plans, "areas", areas_pin)]:
            keys, names = owners(scope, root / name, pin, now)
            require(all(p["public_key"] not in keys and p["name"].casefold() not in names
                        for p in people.values() if p["role"] == "reviewer"), "Release reviewer also an owner")
    blockers = [k for k in AREAS if groups["subjects"][k]["status"] != "accept"]
    if eq["status"] != "complete":
        blockers.append("independent-equation-decisions")
    if not final or final["status"] != "complete":
        blockers.append("independent-release-decision")
    return dict(format="mechspc.release-status/1", source=packet["source"], register=packet["register"],
                status="blocked" if blockers else "review-complete", blockers=blockers,
                engineering=eq, areas=groups, decision=final, published=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "check", "decision"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--root", type=Path)
    for group in ("engineering", "areas", "decision"):
        parser.add_argument("--" + group + "-pin")
    args = parser.parse_args(argv)
    if (args.out is not None) != (args.action == "prepare"):
        parser.error("Use --out with prepare only")
    if args.out and any(v is not None for v in (args.root, args.engineering_pin, args.areas_pin, args.decision_pin)):
        parser.error("Preparation does not use approval records")
    try:
        packet = engineering(clean_source())
        if args.out:
            result = prepare_areas(packet, args.out)
        else:
            result = evaluate(packet, args.root, now=int(time.time()), engineering_pin=args.engineering_pin,
                              areas_pin=args.areas_pin, decision_pin=args.decision_pin,
                              draft=args.action == "decision")
    except EvidenceError as error:
        print(f"Release blocked. {error}.", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, ImportError, KeyError, IndexError, RecursionError, AssertionError,
            subprocess.SubprocessError, zipfile.BadZipFile, RuntimeError) as exc:
        print(f"Release blocked ({type(exc).__name__}). Check the candidate, evidence and authority.",
              file=sys.stderr)
        return 1
    sys.stdout.buffer.write(encode(result))
    return 2 if result.get("status") == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
