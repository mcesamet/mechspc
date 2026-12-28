"""Recheck a downloaded revision without trusting its outputs or running saved commands."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/api"))
from audit import RadioReport, check_result, verify_radio, verify
from fastapi import HTTPException
from science import Design, compare
from timing import TimingReport, verify_timing
from equations import REGISTER


def dashboard(snapshot):
    data = snapshot["input"]
    previous = snapshot["verification"]
    revision = previous["register_revision"]
    current = REGISTER["revision"]
    radio = "budget" in data
    timed = "capture_sha256" in data
    try:
        if timed:
            evidence = verify_timing(TimingReport.model_validate(data))
        elif radio:
            evidence = verify_radio(RadioReport.model_validate(data))
        else:
            evidence = verify(Design.model_validate(data))
    except HTTPException as exc:
        if exc.status_code not in (409, 503):
            raise
        evidence = {"status": "stale" if exc.status_code == 409 else "unavailable"}
    return {
        "scope": "submitted timing intervals" if timed else "submitted radio values" if radio else "selected design checks",
        "register": "current" if revision == current else "stale",
        "saved_revision": revision,
        "current_revision": current,
        "changed_result_fields": [] if previous == evidence else ["verification"],
        "same_evidence": previous == evidence,
        "verification": evidence,
    }


def replay(snapshot):
    if "input" in snapshot:
        return dashboard(snapshot)
    design = Design.model_validate(snapshot["design"])
    saved = snapshot["result"]
    result = compare(design)
    previous = snapshot.get("verification", {})
    revision = saved.get("equation_register", {}).get("revision")
    current = result["equation_register"]["revision"]
    changes = []
    for key in ("solver", "engine", "volume_mm3", "rows", "equation_register"):
        if saved.get(key) != result[key]:
            changes.append(key)
    try:
        evidence = check_result(design, result)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        evidence = {"status": "unavailable"}
    return {
        "register": "unknown" if not revision else "current" if revision == current else "stale",
        "saved_revision": revision,
        "current_revision": current,
        "changed_result_fields": changes,
        "saved_status": previous.get("status", "unrecorded"),
        "same_checker": (
            previous["checker_sha256"] == evidence["checker_sha256"]
            if "checker_sha256" in previous and "checker_sha256" in evidence else None
        ),
        "same_evidence": previous == evidence,
        "verification": evidence,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        report = replay(json.loads(args.snapshot.read_text(encoding="utf-8")))
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        parser.error("Expected a design revision or verification download")
    print(json.dumps(report, indent=2, allow_nan=False))
    if (report["changed_result_fields"] or not report["same_evidence"]
            or report["verification"]["status"] not in ("agree", "partial")):
        sys.exit(1)
