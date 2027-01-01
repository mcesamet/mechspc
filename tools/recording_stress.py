"""Synthetic writer throughput with durable flush latency and two independent readers."""
import argparse
import json
import math
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from .industrial.archive import RunWriter
from .industrial.capture import Capture
from .industrial.mapping import configuration, integer, require
from .recording_baseline import ROOT, verify


class TimedWriter(RunWriter):
    def __init__(self, *args):
        self.durations = []
        super().__init__(*args)

    def record(self, meta, payload=b""):
        start = perf_counter_ns()
        super().record(meta, payload)
        if payload:
            self.durations.append(perf_counter_ns() - start)


def stress(folder, count):
    integer(count, 256, 500000)
    mapping, run = folder / "config.json", folder / "test.mechspc-run"
    config = json.loads((ROOT / "docs/examples/industrial.json").read_bytes())
    config["sources"] = config["sources"][:1]
    data = json.dumps(config).encode()
    mapping.write_bytes(data)
    sources = configuration(data)
    start = perf_counter_ns()
    with run.open("xb") as target:
        writer = TimedWriter(target, data, 2, False, 512)
        capture = Capture(sources, archive=writer)
        for i in range(count):
            capture.receive("Drive", {"registers": [i % 65536, 65500]},
                            received_us=1700000000000000 + i * 5000, elapsed_ms=i * 5)
        capture.validate_sources()
        writer.finish("offline")
    duration = (perf_counter_ns() - start) / 1e9
    require(not capture.packets and capture.total == 2*count, "Unexpected in-memory retention or loss")
    summary = verify(mapping, run)
    require(summary["end"] == "offline" and summary["frames"] == count and
            summary["packets"] == count*2 and summary["blocks_checked"] == len(writer.durations)
            and summary["ignored_bytes"] == 0, "Incorrect readback")
    times = sorted(writer.durations)
    latency = {str(p): times[math.ceil(p * len(times) / 100) - 1] / 1e6 for p in [50, 95, 99, 100]}
    return dict(format="mechspc.recording-stress/1", synthetic=True, system=platform.system(),
                arch=platform.machine(), python=platform.python_version(), wall_s=duration,
                frames_per_s=count / duration, packets_per_s=2*count / duration,
                block_write_and_sync_ms=latency, bytes=run.stat().st_size, readers_agree=True,
                frames=count, packets=count*2, blocks=len(times), simulated_spacing_ms=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=50000)
    args = parser.parse_args()
    with TemporaryDirectory() as path:
        print(json.dumps(stress(Path(path), args.frames), indent=2, allow_nan=False))
