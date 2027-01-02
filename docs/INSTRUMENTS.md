# Instruments and clock alignment

MECHSPC can read a compatible measurement stream, compare its latest samples and replay a local capture. The browser never sends a device command. **Opening a serial port can reset a controller or change its control lines.** Use an isolated measurement output approved for the instrument. Check the hardware manual first. Keep emergency stops, interlocks and all control loops outside the browser.

For an existing simulation, choose **Instruments → OpenFOAM temperature probes**. The [temperature study](OPENFOAM.md) uses the case's simulation time in a separate plot. Attaching it alongside a capture keeps the two sources independent. Only measurements contribute to the timing indicator and Lean interval check.

For an unpacked case, [inspect a result folder](RESULT_FOLDERS.md) without starting a solver.

For a spatial result, **Instruments → VTK and ParaView fields** opens a [stationary ASCII grid](FIELDS.md). Stop live acquisition before inspecting simulations. A project saves the grid link separately from any embedded temperature history.

For an attached capture, [review calibration evidence](CALIBRATION.md) separately from clock verification. The optional reference applies to one temperature channel and does not alter the plotted data or packet export.

## Try a motor without hardware

1. Open **Instruments → Simulate motor**. The example produces five readings per synthetic tick at about 10 Hz. Speed, voltage, current, torque and temperature have one generated timestamp. The zero timing bound describes how the example was constructed.
2. Choose **Stop → Export capture**. Keep the file private. It contains raw input lines including invalid ones. Starting a new stream replaces the previous capture when its first packet arrives. Changing views disconnects the source and discards unattached readings. **Attach capture to project** keeps a frozen copy in the browser until you [save the project](PROJECTS.md).
3. Choose **Replay capture** and open [the two-channel example](examples/instruments.json). Its latest corrected timestamps differ by 2,380 µs. Each has a 50 µs error bound. Expect **Outside tolerance · 2480 µs bound** at 1,000 µs, **Within tolerance** at 10,000 µs and one missing sequence number. Both packets in a pair have the same receipt time. This illustrates why arrival alone cannot establish synchrony.
4. Expand **Timing and evidence** to inspect source time, host receipt, correction, calibration and uncertainty. A reference supplied with a sample produces a measured-minus-reference difference in the same unit. The device or gateway must establish that relationship.

## Connect a measurement source

Use a browser with Web Serial on localhost or HTTPS. Choose the documented baud rate, select **Connect serial** and select one compatible port in the browser permission prompt. The initial adapter expects 8 data bits, no parity, one stop bit and newline-delimited UTF-8 JSON. Feed a continuous measurement-only stream. Proprietary protocols require a separate translator. No automatic port scanning, writes, polling commands or driver installation are involved.

A device can publish multiple channels. Each line carries one observation. A gateway can multiplex several devices onto a single stream. Use the same identifier for a device throughout a run. Example line with a source clock measured from boot and a correction to Unix time follows.

```json
{"v":1,"device":"bench-1","channel":"speed","unit":"rpm","seq":17,"clock":"encoder","t_us":1000000,"value":2450,"offset_us":1699999999000000,"uncertainty_us":80,"calibration":"example-001","u":2,"reference":2500}
```

| Fields | Contract |
| --- | --- |
| v | The numeric version 1 |
| device, channel | Stable pair identifying a series. Use separate channels for different physical quantities |
| seq | Nonnegative safe integer, increasing by one per channel. Start a new run after a counter reset or wrap |
| clock, t_us | Stable source clock name and nonnegative integer microseconds. A source may be relative to boot |
| value, unit | Finite numeric value and explicit unit. The adapter does no implicit conversion |
| offset_us, uncertainty_us | Optional pair of integer microseconds. Add the signed offset to source time to estimate UTC. Uncertainty is a nonnegative absolute timing bound. Omit both when unknown |
| sync | Optional [clock reference](#clock-evidence) with drift and expiry. Supply it instead of the offset pair. |
| calibration, u | Optional calibration identifier and nonnegative standard uncertainty of the value in its own unit. No certificate verification is inferred |
| reference | Optional finite same-event model or target value in the channel unit |

Use unique JSON keys, trimmed labels up to 80 characters, safe integer timestamps and readings of magnitude at most 10³⁰. Unknown fields are rejected. Channel unit and clock names are fixed for the run. A later packet with an older sequence or regressing source or corrected time stays in the raw capture and cannot replace the displayed value. The gap counter records skipped sequence numbers at arrival and is not reduced by late arrivals.

## What the timing indicator means

Industrial gateway runs declare how many channels to expect. If any are missing, the indicator reports an incomplete set. Early exports preserve that count on replay. Serial streams and older recordings without a declaration compare only observed channels.

The aggregate compares the **latest accepted sample** for each device/channel. It requires at least two channels. For each reported corrected time t and bound b, form [t − b, t + b]. The displayed bound is the largest upper endpoint minus the smallest lower endpoint. This conservative envelope includes all supplied timing uncertainties. It is a test of the supplied information. The application does not establish UTC accuracy, discipline clocks, interpolate missing data or guarantee simultaneous physical sampling.

Without a correction and bound, the status shows unknown alignment. The historical plots use a stricter test described below. Each trace uses its own vertical scale. Current values older than two seconds of capture receipt time are marked stale and their differences are hidden. A slow channel can legitimately cross that threshold. A recent receipt can still contain old data. Host minus corrected time includes clock error and buffering. It is not a calibrated latency measurement.

Acquisition and display run independently. The interface requests display updates about every 100 ms. Each refresh takes one snapshot of the accepted histories and packet counters. Browser scheduling can delay updates. A run admits up to 64 channels, 5,000 packets, approximately 4 MB of serialized packets and 24 hours of elapsed capture time. The first packet exceeding the buffer limit stops acquisition. Overlong lines or invalid UTF-8 interrupt the stream. Complete accepted lines are retained as text without line terminators. For a longer gateway run, [record a local archive](RECORDINGS.md). Open **Long recordings and recovery** to check an interval before replaying it. The browser limit still applies to the selected window.

## Inspect a trace

Choose **Plot window** for the full capture or the last 1, 5 or 30 seconds of sample time. The window ends at the newest accepted timestamp. A quiet channel can have no points in that interval. The card still reports the age of its last reading. The capacity bar shows whichever fraction is larger, packets or serialized bytes.

- **Shared corrected time axis** places every channel on the same UTC scale. It requires at least two channels, valid corrections throughout the accepted history and matching trigger evidence. Zero is the latest corrected sample across the channels. Sharing an axis does not mean the latest times fall within tolerance.
- **Independent source time axes** place zero at each channel’s latest source timestamp. Horizontally aligned peaks can represent different instants. A missing, expired or mismatched clock reference earlier in the capture keeps these axes separate even when the latest pair qualifies for the clock check.
- **Missing sequences** break the line. A dashed mark locates the first accepted sample after a gap, with at most one mark per time bin. An isolated sample appears as a dot. The gap count tracks missing sequence numbers across the run. Late or duplicate readings remain in the raw recording and cannot replace accepted values.

The [plot reduction](../apps/web/app/instruments/reduction.ts) shows all samples up to 384 per trace. Above that, it divides the time window into 96 equal intervals and keeps the first, lowest, highest and last readings in each occupied interval, in source order. A line cannot cross a missing sequence, even if the original gap marker falls between retained points. The plot never averages the input or fills gaps.

After **Stop** or replay, select **Inspect samples**. Use the slider or arrow keys to visit every accepted observation in that window, including those omitted by reduction. **Minimum** and **Maximum** select the first occurrence of each extreme. The orange cursor shows the selected value at its source or corrected time. The slider advances by sample index, so irregular samples can move the cursor by unequal amounts. The readout uses the parsed numeric value. Export the capture to see the original text.

The main value, reference difference and Lean timing check still refer to the latest accepted observations. Changing the plot window closes the inspector and preserves the capture, evidence identifier and timing review.

## Clock evidence

Open the [synthetic two-rate capture](examples/clock-study.json) in **Replay capture**. The encoder produces a sample about every 50 ms and the supply about every 100 ms. One out-of-order encoder packet stays in the recording. The latest intervals share an axis starting at 1,800,000,600,200,009 µs UTC. The display uses these offsets.

| Channel | Offset from origin | Reported bound | Interval | Peak-to-peak source jitter |
| --- | ---: | ---: | ---: | ---: |
| Speed | 34 µs | ±34 µs | 0–68 µs | 4 µs |
| Voltage | 281 µs | ±100 µs | 181–381 µs | 2 µs |

The centers differ by 247 µs. The largest possible separation under the declared errors is **381 µs**. At 100 µs the display reports outside tolerance. At 1,000 µs the same observations pass. The plot shows the corrected time as a dot and its uncertainty as a band. Source jitter is the longest minus the shortest sample period among consecutive sequence pairs in the latest 80 accepted readings of the channel, independent of the plot window. Gaps are excluded. A minimum of two periods is required.

### Reference format

Use a `sync` object when the device or gateway supplies measured clock evidence. All times are integer microseconds. The method is `ptp`, `ntp` or `trigger`. Identify the reference and clock domain. For hardware triggers, include a common event ID on every participating channel. The trigger must correspond to the same physical event and its timing budget must include trigger distribution and input delays. Mixed or unequal trigger events block alignment.

```json
{
  "method": "trigger",
  "reference": "Bench UTC generator",
  "event": "edge-42",
  "anchor_us": 1000000,
  "utc_us": 1800000000000000,
  "rate_ppb": 0,
  "residual_ppb": 20,
  "uncertainty_us": 8,
  "valid_for_us": 100000
}
```

- `anchor_us` is the device time at the reference event. `utc_us` estimates the corresponding Unix time. The initial uncertainty is an absolute bound in microseconds.
- `rate_ppb` is the signed correction added to elapsed source time, in parts per billion. A fast source usually needs a negative correction. `residual_ppb` bounds the remaining rate error and must be nonnegative. Each rate magnitude is limited to 1,000,000 ppb.
- `valid_for_us` is the validity horizon from the anchor, up to one day. A pre-anchor observation is rejected. After expiry the value remains visible on its source clock, with no alignment verdict. Refresh the reference after any clock reset.
- For elapsed source time `d`, define `q` and `r` by floor division of `d × rate_ppb` by one billion with a nonnegative remainder. The center is `utc_us + d + q`. The radius is `uncertainty_us + ceil((d × residual_ppb + r) / 10⁹)`. The extra remainder accounts for signed rounding. Browser products use arbitrary-precision integers.

### Recorded exchanges

The [clock helper](../tools/industrial/clock.py) accepts a recorded four-timestamp exchange or trigger reference on standard input and emits the `sync` object. It never sends packets, sets clocks or estimates drift from a single exchange.

```sh
python -m tools.industrial.clock < docs/examples/ptp.json
python -m tools.industrial.clock < docs/examples/ntp.json
```

| Exchange | `t1` | `t2` | `t3` | `t4` | Offset interval before drift |
| --- | --- | --- | --- | --- | --- |
| [PTP example](examples/ptp.json) | Master Sync sent | Local receipt | Local Delay_Req sent | Master receipt | [t1 − t2, t4 − t3] |
| [NTP example](examples/ntp.json) | Local request sent | Reference receipt | Reference reply sent | Local receipt | [t3 − t4, t2 − t1] |

Convert master timestamps to Unix UTC before use. Account for the PTP timescale, TAI offset, correction fields, hardware timestamp location and leap handling at the source. The bounds assume nonnegative transit delays with no equal-path assumption. The helper moves the earlier endpoint to the last local timestamp using the signed rate and residual bound, rounds outwards and adds the supplied uncertainty. Include the source error, timestamp resolution, path corrections and other unmodeled effects in that allowance. Reject unsupported clock discontinuities and invalid master status upstream.

### Independent check and physical qualification

Stop acquisition and choose **Check timing with Lean** to compare every endpoint, the envelope width and the tolerance decision using exact integer arithmetic. The report includes the capture SHA-256 digest. The latest timestamps, ages, clock references and bounds are sent to the local API. Raw measurement values are excluded from that request. A matching calculation can correctly report a failed timing threshold. See [approval scope](VERIFICATION.md#timing-and-arithmetic-review).

For physical validation, feed a common pulse into independent acquisition channels and a calibrated time reference. Retain source clock status and packet logs. Repeat across rates, drift, packet loss, network loading, clock resets and reference loss. For every trial compare the reference interval with the predicted bounds and record any missed bound. Report device, firmware, transport, sampling and host timestamp resolution separately. A motor value also needs amplitude calibration in its physical units. The bundled data supply no such qualification.

## Measure display delay

The live workbench collects incoming lines continuously and asks the browser to refresh the display every 100 ms. A display refresh shows the latest value for each channel. The exported recording retains intermediate lines. A shared timestamp or a passing timing check says nothing about how quickly the screen updates.

With a local stack, Python, Playwright and Chromium installed, run `python tools/display_baseline.py` from the repository root. Use `--port 3810` for a development launcher. The [test](../tools/display_baseline.py) runs an isolated browser, substitutes a synthetic Web Serial stream and observes the real dashboard. It checks every exported line against the input, verifies the displayed channel values at each count change and checks the 5,000-packet stop. Use `--start-delay-ms 50` to vary the phase of the stream relative to the refresh timer. Two channels at 20 and 10 Hz provide a baseline. The remaining cases exercise four rates, 64 channels and a 1,300-reading/s source delivered in 25 ms batches. The test checks that every trace covers the accepted sample count and respects the vertex limit at each update. Add `--sustained` for a 150-second, 4,500-reading run at 20 and 10 Hz.

- **Counter delay** measures the time from each line entering the browser stream to the first displayed count that includes that line.
- **Latest value delay** measures the time from a sample entering the stream to its value appearing in the browser document. Intermediate readings superseded before refresh contribute only to counter delay.
- **Render opportunity** measures time from enqueue to the second animation frame callback after that document change. It includes a browser rendering opportunity. Actual presentation on a monitor requires separate measurement.
- **Update interval** measures the time between changes to the displayed count. Percentiles use nearest ranks. Each run reports the browser version.

These measurements use one monotonic clock and exclude batch formation, the device, the serial wire, the operating system driver and physical screen refresh. The test can exceed a real port's capacity. Measure those stages separately on a target installation before stating an end-to-end limit. Synthetic timings can vary with system load and browser throttling.

### Example synthetic run

One Linux run with headless Chromium 156.0.8078.79 used `--sustained --start-delay-ms 25`. All 20,400 retained lines matched the source. In three runs the first excess line triggered the 5,000-packet stop. These are observations from this run. Scheduling, hardware and the stream phase affect the results.

| Channels and nominal rates | Retained | Duration | Counter p95 | Latest value p95 | Render opportunity p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 20 and 10 Hz | 900 | 29.95 s | 80.2 ms | 78.9 ms | 106.6 ms |
| 100, 50, 20 and 10 Hz | 5,000 | 27.77 s | 94.6 ms | 83.1 ms | 100.5 ms |
| 64 channels at 10 Hz | 5,000 | 7.81 s | 97.2 ms | 97.2 ms | 119.4 ms |
| 1,000, 250 and 50 Hz in batches | 5,000 | 3.83 s | 81.8 ms | 14.9 ms | 42.5 ms |
| 20 and 10 Hz sustained | 4,500 | 149.95 s | 80.2 ms | 79.3 ms | 102.0 ms |

The high-rate case produced 118 updated channel values from 5,000 retained lines. Its lower latest-value delay reflects frequent replacement before refresh. Use the counter column for the delay until all preceding samples are counted. None of these percentiles guarantees a maximum delay.

A second 150-second test with the simulation panels installed and a 50 ms start delay retained all 4,500 lines. Its 95th percentiles were 102.6 ms for the counter, 59.0 ms for the latest value and 88.1 ms for the second animation callback. Different start delays sample different parts of the refresh interval. These results do not establish a speedup or a physical synchronization guarantee.

## Add an adapter

The [acquisition module](../apps/web/app/instruments/acquisition.ts) defines the versioned reading, packet, adapter, capture and clock comparison. The [source adapters](../apps/web/app/instruments/adapters.ts) handle transport and cancellation. [Instruments](../apps/web/app/instruments/Instruments.tsx) presents the data. None of these paths writes to the project database or sends readings to MCP or a model provider.

An adapter can return `"limit"` when a bounded source is full. Implement its `run(signal, receive)` to emit a packet for each line and release resources on cancellation or disconnect. The envelope contains `raw`, `received_us` (host Unix time in microseconds with millisecond resolution), and `elapsed_ms` (monotonic time since capture start). The browser and CLI use the same decoding and validation rules. Preserve the hardware timestamp when translating a vendor protocol. If only a gateway timestamp exists, label the clock accordingly.

A local process can pipe translated readings into [the capture tool](../tools/instrument_capture.mjs) with Node 24. This example uses a finite file of JSON lines. End the stream to finalize the recording.

```sh
node --experimental-strip-types tools/instrument_capture.mjs < readings.ndjson > capture.json
node --experimental-strip-types --test tools/test_acquisition.mjs
```

Use **Replay capture** for the output. Feeding an existing file stamps its ingestion into the CLI. Preserve the original capture envelope when the original receipt timing matters. Replay follows elapsed timestamps and retains the original timing evidence. The origin is self-reported and cannot authenticate a device.

## Industrial sources

The optional [industrial gateway](INDUSTRIAL.md) reads explicitly configured register blocks, MQTT topics, OPC UA variables and CAN frames. It produces the same replay format as the browser. The gateway runs separately from the web server. Its clients send connection, subscription and read requests. They expose no write operations for device values. Use the [offline fixture](examples/industrial-capture.json) before connecting any equipment.

## Phase 8 delivery plan

| Stage | Current baseline | Acceptance work |
| --- | --- | --- |
| 8.1 Hardware adapter SDK | Web Serial, JSON lines and [industrial clients](INDUSTRIAL.md) for Modbus TCP, MQTT, OPC UA and classic CAN | Validate [certificate profiles](INDUSTRIAL.md#protected-connections) and revocation procedures on physical devices. Add USB, SCPI/VISA, CANopen, ROS 2/DDS and EtherCAT translators |
| 8.2 Acquisition and clock synchronization | Signed drift, jitter, latency indicator, expiring PTP/NTP and trigger evidence, [Lean interval checks](#clock-evidence) and synthetic multi-rate replay | Qualify timestamps and actual error budgets with traceable hardware references |
| 8.3 Live display | [Windowed plots](#inspect-a-trace), peak retention, frozen sample inspection, [synthetic load tests](#measure-display-delay) and [gateway viewing](INDUSTRIAL.md#watch-a-local-run) | Validate physical latency and loss under sustained multi-device load. Qualify an authenticated WebSocket relay |
| 8.4 Storage and replay | [Indexed archives](RECORDINGS.md), size limits, interrupted run recovery, translation checks, paced replay and [project attachments](PROJECTS.md) | Qualify storage stalls, disk failure, retention and recovery across filesystems |
| 8.5 Calibration | [Additive and piecewise linear corrections with uncertainty](CALIBRATION.md) | Qualify real instruments, certificate chains and general curves |
| 8.6 Digital twins | [Synthetic temperature binding and residuals](EVENT_COMPARISON.md) | [Isolated FMI replay](TWIN_REPLAY.md) uses a synthetic trigger. Establish physical location, origin and transfer error |
| 8.7 Hardware in the loop | [Read-only deadline observer](OBSERVER.md) | Test an isolated deterministic controller with deadline, disconnect and fault scenarios |
| 8.8 MCP and BYOK | [Single channel summaries](INSTRUMENT_ANALYSIS.md) and one-shot suggestions | Review provider retention and client deployments |
| 8.9 Safety and permissions | [Scoped permissions](ACCESS.md), user-selected port and read-only interface | Validate physical interlocks, watchdogs, permissions and independent shutdown before considering actuation |
| 8.10 Instrument compatibility | Simulated devices, browser fixtures and [cross-platform measurements](COMPATIBILITY.md) | Publish measured hardware, OS, firmware, browser and sampling-rate results with independent references |
