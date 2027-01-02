# Local TDMS waveform inspection

Use **Instruments → TDMS waveforms** on localhost or HTTPS with acquisition stopped. Choose the [synthetic drive recording](examples/drive.tdms) and select a group and channel. Follow the cursor with the arrow keys. The chart uses the file’s clock and leaves missing intervals blank. A channel in a second group can have the same name and different units.

| Group | Channel | Unit | Period | Observed samples | Missing intervals |
| --- | --- | --- | --- | --- | --- |
| Drive | Temperature | K | 1 ms | 6 | 2 |
| Drive | Speed | rpm | 2 ms | 6 | 0 |
| Jacket's A | Temperature | °C | 2 ms | 4 | 0 |

The first temperature is 283 K at 2026-12-01 12:00:00.125000 UTC. After 290.75 K at .127000 the next reading is 284 K at .130000. No values are assigned to .128000 or .129000. This detects a break in the declared cadence. It cannot distinguish lost packets from an intentional pause.

Choose **Download all waveforms** for a separate `mechspc.tdms/1` JSON report. Each channel retains its escaped path, group, name, TDMS type number, unit and interval. Each segment retains the original timestamp as decimal seconds since 1904 and ticks of 2⁻⁶⁴ s, a rounded Unix origin in microseconds, the signed offset in microseconds, first sample time, number of missing intervals before it and original numeric values. Reconstruct sample `i` from `start_us + i × interval_us`. The SHA-256 covers the complete original binary file. Keep that file separately.

This inspector runs locally. It has no path to device commands, model providers, calibration approval or a shared clock. The file cannot establish a [recording receipt](RECORDINGS.md), measurement uncertainty or sensor location. The example comes from a software writer. Qualification needs an original LabVIEW export, its settings and independent observations of a known input and clock.

## Supported profile

The [NI format description](https://www.ni.com/en/support/documentation/supplemental/07/tdms-file-format-internal-structure.html) defines a larger format. The [reader](../apps/web/app/instruments/tdms.ts) accepts this subset.

- At most 8,000,000 bytes, 128 segments, 64 channels and 50,000 total samples. Each segment must be closed, little-endian, version 4712 or 4713, with metadata, a complete new object list and one contiguous raw chunk (ToC 14). Include the file object, each nonempty group and its channels in every segment. UTF-8 paths and strings have a 512-byte limit. A doubled apostrophe represents a literal apostrophe.
- Supply one-dimensional unscaled numeric channels with explicit raw indices. Signed and unsigned 8-, 16-, 32- and 64-bit integers must be exactly representable as safe JavaScript integers. Single and double values must be finite with magnitude at most half the maximum binary64 value so plot spans remain finite.
- Only the optional descriptive `name` string is accepted on the file and groups. Each channel must specify `wf_start_time` (timestamp), `wf_start_offset` and `wf_increment` (double seconds, whole microseconds), `wf_samples` (32-bit integer equal to the raw count), `wf_xunit_string` (`s`) and `unit_string`. Compound scaling, additional properties, implicit inheritance, interleaved and DAQmx data are unsupported.
- Keep version, channel paths, numeric types, units and positive intervals fixed. The origin rounds to the nearest microsecond, ties toward the later time. Check each new start against the first segment at the original timestamp precision, allowing one binary tick of encoding difference. Reject overlaps, fractional gaps, unsafe time ranges and unsupported records. A valid shorter file ending exactly at a segment boundary needs an external length or digest to detect a missing tail.

## Reproduce the comparison

The [npTDMS reference](../tools/tdms/reference.py) writes two independent segments, reproduces the file bytes and [CSV table](examples/drive.reference.csv), and cross-checks the complete browser decoder output using Node 24. It reads individual segments for their separate waveform clocks and checks the combined arrays again with the [npTDMS reader](https://nptdms.readthedocs.io/en/stable/reading.html). One time track built from final channel properties could conceal the gap.

In a separate Python 3.12 environment from the repository root run

```sh
python -m pip install --only-binary=:all: --require-hashes -r tools/tdms/requirements.txt
python tools/tdms/reference.py
node --experimental-strip-types --test tools/test_tdms.mjs
node --experimental-strip-types tools/tdms/read.mjs docs/examples/drive.tdms
```

The expected file is 1,676 bytes with SHA-256 `bbc67c4177444336992afeb58e09cc05a3cca437b0be8f63451d8e8a9c959929`. [Browser tests](../tests/tdms.py) compare every exported point with the table, inspect gap rendering and reject a truncated replacement. The optional comparison uses npTDMS 1.14.0 (LGPL-3.0-only) and NumPy 2.5.5 (BSD-3-Clause with bundled components). Neither library is shipped in the web application.
