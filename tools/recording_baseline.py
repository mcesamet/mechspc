"""Reproduce the recording and abrupt-exit checks in a temporary directory."""

from collections import deque
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable, "-m", "tools.industrial"]
NODE = ["node", "--experimental-strip-types", "tools/read_run.mjs"]


def execute(command):
    return subprocess.run(command, cwd=ROOT, check=True, capture_output=True).stdout


def verify(mapping, archive, recover=False):
    py = [*PYTHON, mapping, "--verify-archive", archive]
    js = [*NODE, archive, "--mapping", mapping]
    if recover:
        for command in (py, js):
            result = subprocess.run(command, cwd=ROOT, capture_output=True)
            if not result.returncode or b"--recover" not in result.stderr:
                raise ValueError("Incomplete run failed to require explicit recovery")
            command.append("--recover")
    audit = json.loads(execute(py))
    summary = json.loads(execute(js))
    if any(summary[key] != value for key, value in audit.items()):
        raise ValueError("Python and Node disagree")
    return audit


def baseline(root):
    mapping, events, archive, capture, receipt, source, cut = [
        root / name for name in ("map", "events", "run", "capture", "receipt", "source", "incomplete")
    ]
    config = json.loads((ROOT / "docs/examples/industrial.json").read_bytes())
    config["sources"] = config["sources"][:1]
    mapping.write_bytes(json.dumps(config).encode())
    with events.open("wb") as f:
        for i in range(50_000):
            event = dict(device="Drive", elapsed_ms=i * 5, received_us=1700000000000000 + i * 5000,
                         frame={"registers": [i, 65500]})
            f.write((json.dumps(event, separators=(",", ":")) + "\r\n").encode())
    execute([*PYTHON, mapping, "--events", events, "--archive", archive])
    audit = verify(mapping, archive)
    if (audit["frames"], audit["packets"], audit["blocks_checked"]) != (50_000, 100_000, 250):
        raise ValueError("Unexpected full recording totals")
    late = json.loads(execute([*NODE, archive, "--from-ms", "249900", "--until-ms", "250000",
                               "--output", capture, "--receipt", receipt, "--events-out", source]))
    execute([*NODE, archive, "--check-receipt", receipt, "--check-capture", capture, "--check-events", source])
    packets = json.loads(capture.read_bytes())["packets"]
    with events.open("rb") as f:
        if (late["packets"] != 40 or late["blocks_checked"] != 1
                or json.loads(packets[0]["raw"])["seq"] != 49980
                or b"".join(deque(f, 20)) != source.read_bytes()):
            raise ValueError("Late window differed from source")

    # Only a disposable child exits abruptly. Its pending block is never flushed.
    child = subprocess.run([sys.executable, "-c", """
from pathlib import Path
import os, sys
from tools.industrial.mapping import configuration
from tools.industrial.capture import Capture
from tools.industrial.archive import RunWriter

data = Path(sys.argv[1]).read_bytes()
writer = RunWriter(open(sys.argv[2], "xb"), data, 2, True, 64)
capture = Capture(configuration(data), archive=writer)
for i in range(525):
    capture.receive("Drive", {"registers": [i, 65000]}, elapsed_ms=i, received_us=1500000000000000+i*1000)
os._exit(19)
""", mapping, cut], cwd=ROOT)
    if child.returncode != 19:
        raise ValueError("Unexpected child exit")
    saved = verify(mapping, cut, recover=True)
    if (saved["end"], saved["frames"], saved["packets"]) != ("interrupted", 512, 1024):
        raise ValueError("Incorrect recovered prefix")
    return dict(test="Synthetic Modbus register events, two channels, 5 ms apart in elapsed time",
                archive_bytes=archive.stat().st_size, python_and_node_checked=audit, last_100ms=late,
                abrupt_exit=dict(frames_sent=525, uncommitted_frames_lost=525-saved["frames"], recovered=saved))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(json.dumps(baseline(Path(folder)), indent=2))
