"""Exercise frozen exchanges and measure one offline writer workload per host."""
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

from .recording_baseline import ROOT, execute
from .recording_stress import stress


EXAMPLES = ROOT / "docs/examples"
PROJECTS = (
    ("camera-and-timing", 2, "79b9d2ebca72c4f88ef0d19929ba0456172cfc5abe5f40732d83ca2218e1e782"),
    ("probe-and-timing", 3, "7d7bc1f667794d62146eca4c41fbed2c1a6799996b751b747263b7c407ae0caf"),
    ("linked-fields", 4, "89165eaa041fefb76345c66c7911ec4f21e2063c92f8c2ff35036b00e9fc7882"),
    ("synthetic-event", 5, "ff12343c0e27210775e38516655149ac18d5c86915e1a54892eb98000b75137a"),
)
INSPECT = ["node", "--experimental-strip-types", "tools/check_project.mjs"]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def clients():
    observed = {}
    for line in (ROOT / "tools/industrial/requirements-live.txt").read_text().splitlines():
        if line and not line.startswith("#"):
            name, pin = line.split("==")
            observed[name] = version(name)
            require(pin == observed[name], f"Unexpected version of {name}")
    return observed


def projects(folder):
    grid = EXAMPLES / "openfoam/housing.vtu"
    document = EXAMPLES / "synthetic-document.txt"
    binding = EXAMPLES / "synthetic-binding.json"
    reports = {}
    for name, schema, digest in PROJECTS:
        path = EXAMPLES / (name + ".mechspc")
        command = [*INSPECT, path]
        if schema == 4:
            command.extend(["--grid", grid])
        if schema == 5:
            command.extend(["--binding", binding, "--certificate", document])
        result = json.loads(execute(command))
        require(result["format"] == f"mechspc.project/{schema}" and result["payload_sha256"] == digest,
                "Unexpected project revision")
        reports[name] = result
    field = reports["linked-fields"]["grid"]
    require(field["file_checked"] is True and field["sha256"] == sha256(grid.read_bytes()).hexdigest(),
            "External grid not verified")
    event = reports["synthetic-event"]["comparison"]
    residuals = [row["residual_K"] for row in event["rows"]]
    require(event["synthetic"] is True and event["physical_validation"] is False and
            residuals == [0.25, 0, -0.25], "Event regression mismatch")
    changed = folder / "changed.txt"
    changed.write_bytes(document.read_bytes()[::-1])
    rejected = subprocess.run([*INSPECT, EXAMPLES / "synthetic-event.mechspc", "--certificate", changed],
                              cwd=ROOT, capture_output=True)
    require(rejected.returncode == 1 and b"Calibration document checksum mismatch" in rejected.stderr,
            "Changed calibration bytes must fail with the expected reason")
    return dict(payloads={r["format"]: r["payload_sha256"] for r in reports.values()},
                grid_sha256=field["sha256"], document_sha256=event["document_sha256"],
                event_residuals_K=residuals, rejected_changed_document=True)


def run(folder):
    packages = clients()
    opened = projects(folder)
    su2 = json.loads(execute([sys.executable, "tools/check_su2.py"]))
    require(su2["nodes"] == 153 and su2["iterations"] == 78 and su2["meets_fixture_limits"] is True
            and su2["physical_validation"] is False, "Unexpected conduction fixture")
    trials, mappings = [], set()
    for i in range(3):
        sub = folder / str(i)
        sub.mkdir()
        trials.append(stress(sub, 20000))
        mappings.add(sha256((sub / "config.json").read_bytes()).hexdigest())
    require(len(mappings) == 1 and len({t["bytes"] for t in trials}) == 1, "Writer fixtures differ")
    return dict(format="mechspc.compatibility/1", source=execute(["git", "rev-parse", "HEAD"]).decode().strip(),
                tracked_changes=bool(execute(["git", "status", "--porcelain", "--untracked-files=no"])),
                os_release=platform.mac_ver()[0] or platform.release(), os_build=platform.version(),
                node=execute(["node", "-v"]).decode().strip(),
                clients=packages, project_readback=opened, su2_readback=su2, trials=trials,
                mapping_sha256=mappings.pop(),
                physical_validation=False, device=None, firmware=None, browser=None)


def summary(report):
    trials = report["trials"]
    w = trials[0]
    rate = median(t["packets_per_s"] for t in trials)
    p99 = max(t["block_write_and_sync_ms"]["99"] for t in trials)
    return (f'{w["system"]} {w["arch"]} • Python {w["python"]} • Node {report["node"]}\n\n'
            f'Project v2–5, original VTU, changed-document rejection, 78 SU2 iterations and 153 nodes passed. '
            f'Python and Node verified {w["packets"]:,} synthetic packets across {w["blocks"]} blocks per trial. '
            f'Three offline trials, median {rate:,.0f} packets/s, largest p99 write and sync '
            f'{p99:.3f} ms. No hardware, browser or live rate qualification.\n')


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        report = run(Path(directory))
    encoded = json.dumps(report, allow_nan=False, sort_keys=True)
    print(encoded)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        require(not report["tracked_changes"] and report["source"] == os.environ["GITHUB_SHA"],
                "Report requires the exact workflow revision")
        (Path(os.environ["RUNNER_TEMP"]) / "compatibility.json").write_text(encoded + "\n", encoding="utf-8", newline="\n")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write(summary(report))
