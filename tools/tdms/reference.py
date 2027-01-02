"""Reproduce the synthetic waveform transfer with the optional npTDMS writer and reader."""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess

from nptdms import ChannelObject, GroupObject, RootObject, TdmsFile, TdmsWriter
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs/examples/drive.tdms"
TABLE = SOURCE.with_suffix(".reference.csv")


def channel(group, name, values, unit, offset, interval):
    return ChannelObject(group, name, values, properties={
        "wf_start_time": np.datetime64("2026-12-01T12:00:00.125000", "us"),
        "wf_start_offset": offset, "wf_increment": interval, "wf_samples": len(values),
        "unit_string": unit, "wf_xunit_string": "s",
    })


def segment(i):
    # Restart each writer so there is no implicit index or inherited property.
    data = io.BytesIO()
    with TdmsWriter(data, version=4713) as writer:
        writer.write_segment([
            RootObject(properties={"name": "Synthetic transfer only"}),
            GroupObject("Drive"), GroupObject("Jacket's A"),
            channel("Drive", "Temperature", np.array([283, 287.5, 290.75], np.float64) + i,
                    "K", i * .005, .001),
            channel("Drive", "Speed", np.array([1400, 1410, 1420], np.int32) + i,
                    "rpm", i * .006, .002),
            channel("Jacket's A", "Temperature", np.array([32.5, 33.25], np.float32) + i,
                    "°C", i * .004, .002),
        ])
    return data.getvalue()


def reference(parts):
    # Read each independent segment. A single time_track over the concatenated
    # file would apply the last waveform properties to earlier observations.
    output = io.StringIO()
    table = csv.writer(output, lineterminator="\n")
    table.writerow(["segment", "group", "channel", "unit", "utc_us", "interval_us", "gap_before", "value"])
    channels = {}
    for number, part in enumerate(parts, 1):
        recording = TdmsFile.read(io.BytesIO(part), raw_timestamps=True)
        for group in recording.groups():
            for ch in group.channels():
                props = ch.properties
                dt = round(props["wf_increment"] * 1e6)
                times = ch.time_track(absolute_time=True, accuracy="us").astype(np.int64).tolist()
                stamp = props["wf_start_time"]
                start = stamp.as_datetime64("us").astype(np.int64).item()
                values = ch[:].tolist()
                unit = props["unit_string"]
                entry = channels.setdefault(ch.path, dict(
                    path=ch.path, group=group.name, name=ch.name, unit=unit,
                    type=ch.data_type.enum_value, interval_us=dt, segments=[]))
                blocks = entry["segments"]
                gap = 0
                if blocks:
                    prev = blocks[-1]
                    gap, remainder = divmod(times[0] - prev["start_us"], dt)
                    assert not remainder
                    gap -= len(prev["values"])
                blocks.append(dict(seconds_1904=str(stamp.seconds), fraction_ticks=str(stamp.second_fractions),
                                   epoch_us=start, start_us=times[0], offset_us=round(props["wf_start_offset"] * 1e6),
                                   gap_before=gap, values=values))
                for i, (when, value) in enumerate(zip(times, values, strict=True)):
                    assert when == times[0] + i * dt
                    table.writerow([number, group.name, ch.name, unit, when, dt, 0 if i else gap, value])
    complete = TdmsFile.read(io.BytesIO(b"".join(parts)))
    for c in channels.values():
        combined = complete[c["group"]][c["name"]][:]
        assert combined.tolist() == [v for block in c["segments"] for v in block["values"]]
    return output.getvalue().encode(), list(channels.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="write example and CSV, both must be absent")
    args = parser.parse_args()
    parts = [segment(i) for i in range(2)]
    original = b"".join(parts)
    expected_csv, expected_channels = reference(parts)
    if args.create:
        if TABLE.exists() or SOURCE.exists():
            parser.error("Example exists")
        for path, content in ((SOURCE, original), (TABLE, expected_csv)):
            with path.open("xb") as out:
                out.write(content)
    if SOURCE.read_bytes() != original or TABLE.read_bytes() != expected_csv:
        raise ValueError("Example or reference differs from npTDMS reproduction")
    result = subprocess.run(["node", "--experimental-strip-types", "tools/tdms/read.mjs", str(SOURCE)],
                            cwd=ROOT, check=True, stdout=subprocess.PIPE, timeout=20)
    actual = json.loads(result.stdout)
    expected = dict(format="mechspc.tdms/1", version=4713, segments=2, channels=expected_channels,
                    samples=16, source_sha256=sha256(original).hexdigest())
    if actual != expected:
        raise ValueError("TDMS browser reader disagrees with npTDMS")
    print(f"{expected['source_sha256']}  {len(original)} bytes, 3 channels, 16 samples, 2 missing intervals")


if __name__ == "__main__":
    main()
