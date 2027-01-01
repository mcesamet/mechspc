"""Preview a bounded replay. Execution requires a reviewed plan digest and explicit archive."""
import argparse
import json
from pathlib import Path

from run_fmu import ROOT, execute
from twins.contract import decode, digest, fields, integer, is_hash, number, read_bytes, require

HASHES = "project_sha256 capture_sha256 reference_sha256 document_sha256 probe_sha256 binding_sha256 archive_sha256 binary_sha256 xml_sha256"


def schedule(p):
    fields(p, HASHES + " format synthetic policy model guid event_utc_us step_us max_gap_us offset_K scale_K samples")
    require(p["format"] == "mechspc.twin-plan/1" and p["synthetic"] is True and
            p["policy"] == "nominal-left-hold" and all(is_hash(p[k]) for k in HASHES.split()),
            "Invalid identity or unsupported policy")
    pins = json.loads((ROOT / "verification/fmi.json").read_bytes())
    require(any(row["file"] == "Gain.fmu" and row["sha256"] == p["archive_sha256"]
                and all(row[key] == p[key] for key in ("binary_sha256", "xml_sha256", "guid", "model"))
                for row in pins),
            "Plan model mismatch")
    step = p["step_us"]
    require(integer(p["event_utc_us"]) and integer(step, 500, 500)
            and integer(p["max_gap_us"], 1004, 1004) and number(p["offset_K"], 300, 300)
            and number(p["scale_K"], 1, 1), "Timing or normalization profile mismatch")
    rows = p["samples"]
    require(type(rows) is list and 2 <= len(rows) <= 1001, "Invalid sample count")
    values, seq, uncertainty = [], [], []
    for i, row in enumerate(rows):
        fields(row, "seq t_us radius_us corrected_K measurement_u_K")
        t = row["t_us"]
        require(integer(t, 0, 500000) and not t % step and integer(row["seq"])
                and integer(row["radius_us"], 0, 2) and integer(p["event_utc_us"] + t + row["radius_us"])
                and number(row["corrected_K"], 0, 1e6) and number(row["measurement_u_K"], 0, 1e6),
                "Invalid observation or off-grid timestamp")
        if i == 0:
            require(t == 0, "Missing event origin")
            continue
        prior = rows[i-1]
        dt = t - prior["t_us"]
        require(row["seq"] == prior["seq"] + 1 and 0 < dt and
                dt + row["radius_us"] + prior["radius_us"] <= p["max_gap_us"], "Sequence or clock gap")
        repeat = dt // step
        values.extend([(prior["corrected_K"] - p["offset_K"]) / p["scale_K"]] * repeat)
        uncertainty.extend([2.5 * prior["measurement_u_K"] / p["scale_K"]] * repeat)
        seq.extend([prior["seq"]] * repeat)
    return values, seq, [uncertainty[0], *uncertainty]


def replay(raw, model=None, approval=None):
    p = decode(raw)
    values, seq, bounds = schedule(p)
    identity = digest(raw)
    if model is None and approval is None:
        return dict(format="mechspc.twin-preview/1", plan_sha256=identity, plan=p,
                    interval_seq=seq, input_values=values, executed=False)
    require(model is not None and approval == identity, "Review the exact plan before execution")
    run = execute(model, values, p["step_us"], expected_archive=p["archive_sha256"])
    require(run["archive_sha256"] == p["archive_sha256"], "Model revision mismatch")
    return dict(format="mechspc.twin-replay/1", plan_sha256=identity, interval_seq=seq,
                output_u=bounds, physical_validation=False, run=run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--approve")
    args = parser.parse_args()
    try:
        print(json.dumps(replay(read_bytes(args.plan, 256000), args.model, args.approve), allow_nan=False))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
