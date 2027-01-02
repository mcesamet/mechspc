# Long recordings and recovery

Use a `.mechspc-run` file to keep a [gateway](INDUSTRIAL.md) recording on the instrument computer. The file contains source events, translated readings and an index. A [project](PROJECTS.md) can carry one selected window as a normal capture. The full archive, mapping and receipt stay separate.

For a separate waveform export, open [TDMS waveforms](TDMS.md) in Instruments. These files carry their own sampling times. They cannot establish a gateway receipt or verified clock bound.

## Try it offline

The [example mapping](examples/industrial.json) and [events](examples/industrial.ndjson) describe four synthetic sources. From the repository root with Python 3.12, choose a new destination for each run.

```sh
mkdir -p instrument-runs
python -m tools.industrial docs/examples/industrial.json --events docs/examples/industrial.ndjson --archive instrument-runs/example.mechspc-run
python -m tools.industrial docs/examples/industrial.json --verify-archive instrument-runs/example.mechspc-run
```

1. Open **Instruments → Long recordings and recovery** on localhost or HTTPS. Select the finished file. Look for **12 frames**, **18 packets** and **End of input**.
2. Choose **Verify all blocks**. Enter **200** for the start and **400** for the end. Choose **Inspect window**. The range includes 200 ms and excludes 400 ms.
3. Expect four frames and six packets. The first observation occurred at 201 ms. **Open frozen window** shows the final state immediately. **Replay window** reproduces the spacing between arrivals.
4. Choose **Attach capture to project** and save a project file. Keep the separate **Download receipt** if you need to trace the capture back to this run. **Close archive** releases the file and preview. An opened capture or existing attachment stays available.

![A selected 200 to 400 ms interval contains four source frames and six readings](screenshots/recordings.png)

## What the checks establish

| Operation | Scope |
| --- | --- |
| Select a file | Check the header, index chain, elapsed ranges, lengths and ending. Skip over payloads using byte offsets. |
| Inspect a window | Hash and decode every complete block intersecting the requested interval. An error outside the interval can remain undetected. |
| Verify all blocks | Read each complete payload, check its checksum, decode readings and compare counts, device identities and timestamps. |
| Python `--verify-archive` | Check the original mapping bytes and reapply the configured translations to every stored frame, in order. Compare the resulting packet text, sequence and times exactly. No devices are opened. |
| Node `--check-receipt` | Recreate the window and compare all receipt fields. Optionally check exported files or a project attachment against it. |

A checksum detects changes relative to the recorded digest. It cannot authenticate a writer or prove that a sensor was calibrated. Retranslation uses the gateway's own conversion rules. A shared mistake in those rules requires an independent reference to detect. [Lean timing checks](INSTRUMENTS.md#clock-evidence) evaluate eligible clock intervals separately.

### Reproduce the window with Node 24

```sh
node --experimental-strip-types tools/read_run.mjs instrument-runs/example.mechspc-run
node --experimental-strip-types tools/read_run.mjs instrument-runs/example.mechspc-run --from-ms 200 --until-ms 400 --output instrument-runs/window.json --events-out instrument-runs/events.ndjson --receipt instrument-runs/receipt.json
node --experimental-strip-types tools/read_run.mjs instrument-runs/example.mechspc-run --check-receipt instrument-runs/receipt.json --check-capture instrument-runs/window.json --check-events instrument-runs/events.ndjson --mapping docs/examples/industrial.json
```

Add `--check-project instrument-runs/window.mechspc` to the last command after saving the attached project under that name. This checks the project envelope and the recording inside it. Project tolerance and the choice of design remain independent. Use [the project checker](PROJECTS.md#offline-evidence-check) for a saved timing report or external grid.

The receipt records the run ID, mode, ending, excluded byte count, index and mapping digests, requested interval, original first time, packet and frame counts, blocks checked, total blocks and checksums of the two exports. Save the files without reformatting or changing line endings. A run ID changes on every recording.

## Storage and live acquisition

For live acquisition, first review [connection restrictions](INDUSTRIAL.md#connect-deliberately) and confirm the source mapping. Replace `--output run.json` in a live command with `--archive run.mechspc-run --limit-mib 64`. Optionally pair it with `--stream run.ndjson`. Use **Follow gateway** for the stream and open the archive after the process stops.

- The browser stream retains its initial 5,000 packets or 4 MB, stopping before the first frame that would overflow. The archive can continue under the same run ID. Stopping the viewer leaves the separate gateway running.
- The archive stops at a whole frame before the chosen size limit, with space reserved for index and ending records. The default is 64 MiB. Choose 1 through 1,024 MiB per file. The maximum is 16,384 blocks. Live duration remains 1 to 3,600 seconds. An offline timeline can span up to 24 hours, subject to those limits.
- Each block holds up to 256 frames or 512 KiB. A new frame at least one elapsed second from the first pending frame starts a new block. A live timer also flushes pending frames about once a second. The writer requests a filesystem sync for each block. Storage stalls and operating system scheduling can delay sampling. There is no hard latency or power-loss guarantee.
- No rotation, deletion or overwrite occurs. Plan disk capacity, protect the directory and apply your own retention policy. Keep an unchanged copy of the mapping. Connection profiles stay outside the archive. Event content can still reveal device identities, process data or extra MQTT fields. Review files before sharing or syncing them.

## Recovery

| Ending | Meaning and action |
| --- | --- |
| `offline` or `duration` | The input ended or the requested live time elapsed. Check all blocks before relying on the run. |
| `limit` | A configured capacity was reached. The saved prefix has a final count. Later observations are absent. |
| `error` | Acquisition failed. Check the source and logs, then start a new file. |
| `interrupted` | No valid ending was written. A trailing partial block or index line is excluded. Data still buffered in the process can disappear without leaving bytes on disk. |

Keep the original file. For an error or interruption, explicitly choose **Recover complete blocks only** or add `--recover` to the verification and extraction commands. Review the ending and ignored byte count on the receipt. A checksum failure in a complete block fails that block's check even in recovery mode. The reader never silently skips a corrupted middle block during full verification. A file without a complete block has no recoverable window.

## File contract

The [writer](../tools/industrial/archive.py) emits UTF-8 records. Each index line is a compact JSON pair containing a metadata object and the lowercase SHA-256 of that compact object, followed by LF. Each record after the header includes the preceding index digest in `previous`.

1. The `mechspc.run/1` header declares the random run ID, acquisition mode, expected channel count, byte limit and SHA-256 of the mapping bytes.
2. A zero-based block index gives first and last elapsed milliseconds, frame and packet counts, byte length and SHA-256 of the following payload. Each payload line stores one source event as a string and every translated packet from that event. Offline input retains the original UTF-8 line and terminator. Live input retains the decoded protocol event seen by the gateway. Network packets, device firmware and frames rejected before translation are outside this format.
3. The final record carries an ending and aggregate counts. The [browser and Node reader](../apps/web/app/instruments/runArchive.ts) retain offsets and block summaries. The [Python audit](../tools/industrial/audit.py) checks the translation sequentially.

A window includes every matching frame, even when equal milliseconds cross two blocks. The `mechspc.capture/1` export subtracts the first selected elapsed time from each elapsed value. Source clocks, receipt times, sequence numbers, units, uncertainty and expected channel count remain unchanged. Gaps before the window cannot be inferred from its first sample. A window missing a configured channel receives no complete alignment verdict. Narrow the interval if it exceeds 5,000 packets, 4 MB of readings or 8 MB of source events. The reader never silently truncates a requested interval.

## Evidence and limits

In a synthetic run, 50,000 two-channel register frames produced 100,000 readings across 250 blocks. Both readers agreed on the counts and final index digest. The last 100 ms returned 40 readings by checking one payload block. A separate process exited abruptly after 525 frames. The two committed blocks recovered 512 frames. The 13 pending frames were absent. These are software observations on local storage. Disk failure, sustained physical capture and independent instrument qualification remain open.

Run `python tools/recording_baseline.py` with Python 3.12 and Node 24 to [repeat both cases](../tools/recording_baseline.py). The script uses a temporary directory and exits a disposable child process before its last block can be flushed.

[Gateway tests](../tools/test_industrial.py) · [Cross-reader and corruption tests](../tools/test_project.mjs) · [Browser tests](../tests/recordings.py) · [Release readiness](READINESS.md)

## Recover an interrupted prefix to a new file

When an offline audit reports an interruption, stop the writer and preserve the original. Verify the identity of the mapping. To save just the complete prefix use Python 3.12 in a private directory.

```sh
python -m tools.industrial docs/examples/industrial.json --verify-archive instrument-runs/interrupted.mechspc-run --recover --recover-to instrument-runs/prefix.mechspc-run
python -m tools.industrial docs/examples/industrial.json --verify-archive instrument-runs/prefix.mechspc-run --recover
```

The gateway replays every complete block against the mapping, creates the destination exclusively, copies the verified prefix, flushes and syncs it and audits it again. The copy has the same run and index identity and **still requires recovery mode**. The operation never creates a success footer. It refuses an already finalized recording, an existing destination, a damaged complete block or a run with no complete blocks. A failed copy can leave a partial new file. Use the original for any retry and choose a different destination. A changed size or modification timestamp during recovery is an error. The source must be quiescent.

The writer handles short blocking writes, rejects a stalled output and stops on storage errors. Fault tests include a full device at the next block boundary, partway through an index and inside a payload. These are injected faults. No disk was deliberately filled and no power supply was interrupted.

## Throughput experiment

Run `python -m tools.recording_stress --frames 500000` with Python and Node 24 available. The upper bound creates roughly 300 MB of temporary data. Use an appropriate test volume. The run generates frames in a tight loop with a simulated 5 ms timestamp interval, times the writes and verifies both readers after closing. No connection is made to hardware.

One Windows AMD64 run using Python 3.12.10 wrote 500,000 two-channel register frames in 14.10 seconds. Both readers accepted 1,000,000 packets in 2,500 blocks and 299,223,017 bytes. Median block write and sync latency was 0.437 ms, 99th percentile 1.143 ms and maximum 7.478 ms. These timings exclude independent readback. The timestamp interval describes synthetic input only. Throughput depends on machine, caching and storage. It cannot establish device deadlines, physical durability or a supported live rate.
