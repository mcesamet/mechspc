import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";
import {
  Capture,
  attachment,
  timingSnapshot,
  correction,
  cadence,
  decode,
  recording,
  timing,
} from "../apps/web/app/instruments/acquisition.ts";
import { gateway, motor, serial, replay } from "../apps/web/app/instruments/adapters.ts";
import { trace, vertexLimit } from "../apps/web/app/instruments/reduction.ts";

const reading = {
  v: 1,
  device: "bench",
  channel: "temperature",
  unit: "°C",
  value: 31.3,
  seq: 0,
  clock: "DAQ",
  t_us: 5000,
};
const raw = (changes = {}) => JSON.stringify({ ...reading, ...changes });
const packet = (changes = {}, elapsed_ms = 0) => ({
  raw: raw(changes),
  received_us: 9876000,
  elapsed_ms,
});
const corrected = { offset_us: 1000, uncertainty_us: 20 };

test("strict quantities, metadata and integer clock bounds", () => {
  for (const bad of [
    { unit: "" },
    { value: "0" },
    { value: null },
    { clock: " " },
    { seq: -1 },
    { seq: 1.1 },
    { t_us: 2 ** 53 },
    { offset_us: 0 },
    { uncertainty_us: 20 },
    { ...corrected, uncertainty_us: -1 },
    { u: -1 },
    { v: 2 },
    { command: "write" },
  ])
    assert.throws(() => decode(raw(bad)));
  assert.deepEqual(decode(raw()), reading);
});
test("bound includes both clock errors, independent of receipt time", () => {
  const run = new Capture();
  run.push(packet(corrected));
  const state = (t = 0, tol = 50) => timing([...run.channels.values()], t, tol);
  assert.match(state(), /Waiting/);
  run.push(
    packet({
      channel: "b",
      clock: "second",
      t_us: 6010,
      offset_us: 0,
      uncertainty_us: 20,
    }),
  );
  assert.equal(state(), "Within tolerance · 50 µs bound");
  assert.match(state(0, 49), /Outside/);
  assert.match(state(2001), /Stale/);
  run.push(packet({ channel: "c" }));
  assert.match(state(), /unknown/);
});
test("late, duplicate, unit switch, malformed and clock regression never replace latest", () => {
  const run = new Capture();
  for (const change of [
    { ...corrected },
    { ...corrected, seq: 3 },
    { seq: 2 },
    { seq: 3 },
    { seq: 4, t_us: 1 },
    { ...corrected, seq: 4, offset_us: 0 },
    { seq: 4, unit: "K" },
    { seq: 4, clock: "reset" },
  ])
    run.push(packet(change));
  run.push({ ...packet(), raw: "broken" });
  const ch = [...run.channels.values()][0];
  assert.equal(ch.gaps, 2);
  assert.equal(ch.latest.seq, 3);
  assert.equal(run.late, 4);
  assert.equal(run.rejected, 3);
  assert.equal(run.packets.length, 9);
});
test("capture backpressure and replay validation", async () => {
  const run = new Capture();
  for (let seq = 0; seq < 5000; seq++) assert(run.push(packet({ seq })));
  const full = run.frame();
  assert.equal(full.channels[0].history.length, 5000);
  assert.equal(full.fill, 1);
  assert.equal(cadence(full.channels[0].history).count, 79);
  assert(!run.push(packet()));
  const doc = {
    format: "mechspc.capture/1",
    origin: "serial",
    packets: [packet(), packet({ seq: 1 }, 1)],
  };
  const parsed = recording(JSON.stringify(doc));
  const got = [];
  await replay(parsed).run(new AbortController().signal, (p) => got.push(p));
  assert.deepEqual(got, doc.packets);
  for (const bad of [
    { ...doc, origin: "unknown" },
    { ...doc, packets: [] },
    { ...doc, packets: [...got, packet()] },
    { ...doc, packets: [{ ...packet(), raw: "x".repeat(4097) }] },
  ])
    assert.throws(() => recording(JSON.stringify(bad)));
});
test("read-only serial input joins split UTF-8 lines, cancels pending read and releases port", async () => {
  let closed = false,
    cancelled = false;
  const readable = new ReadableStream({
    start(c) {
      const data = new TextEncoder().encode(
        raw() + "\r\n" + raw({ seq: 1 }) + "\n",
      );
      const i = data.indexOf(194) + 1;
      c.enqueue(data.slice(0, i));
      c.enqueue(data.slice(i));
    },
    cancel() {
      cancelled = true;
    },
  });
  const fake = {
    requestPort: async () => ({
      readable,
      open: async (opts) => assert.equal(opts.baudRate, 115200),
      close: async () => {
        assert(!readable.locked);
        closed = true;
      },
    }),
  };
  const ctl = new AbortController(),
    got = [];
  await serial(115200, fake).run(ctl.signal, (p) => {
    got.push(p.raw);
    if (got.length === 2) setTimeout(() => ctl.abort(), 1);
  });
  assert.deepEqual(got, [raw(), raw({ seq: 1 })]);
  assert(closed && cancelled);
});
test("simulated frames share one synthetic time and stop as requested", async () => {
  const ctl = new AbortController(),
    run = new Capture();
  await motor.run(ctl.signal, (p) => {
    run.push(p);
    if (run.channels.size === 5) ctl.abort();
  });
  assert.equal(
    timing([...run.channels.values()], 0, 0),
    "Within tolerance · 0 µs bound",
  );
});

import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
test("gateway accepts piped frames and refuses an unusable stream", () => {
  const cli = fileURLToPath(
    new URL("./instrument_capture.mjs", import.meta.url),
  );
  const run = (input) =>
    spawnSync(process.execPath, ["--experimental-strip-types", cli], {
      input,
      encoding: "utf8",
    });
  const result = run(raw() + "\ninvalid\n" + raw({ seq: 1 }));
  assert.equal(result.status, 0);
  const data = recording(result.stdout);
  assert.equal(data.origin, "gateway");
  assert.deepEqual(
    data.packets.map((p) => p.raw),
    [raw(), "invalid", raw({ seq: 1 })],
  );
  assert.equal(run("invalid\n").status, 1);
  assert.equal(run("x".repeat(5000)).status, 1);
});
test("channels retain independent histories and enforce count and memory caps", () => {
  const run = new Capture();
  for (let i = 0; i < 65; i++) run.push(packet({ channel: String(i) }));
  assert.equal(run.channels.size, 64);
  assert.equal(run.rejected, 1);
  const p = { ...packet(), raw: "x".repeat(4096) };
  while (run.push(p)) {}
  assert(run.packets.length < 1100);
});


const mixed = recording(
  readFileSync(
    new URL("../docs/examples/industrial-capture.json", import.meta.url),
    "utf8",
  ),
);

test("industrial fixture uses common replay, preserves gaps and keeps unbounded clocks separate", () => {
  const cap = new Capture();
  for (const p of mixed.packets) assert(cap.push(p));
  const channels = [...cap.channels.values()];
  assert.equal(cap.rejected + cap.late, 0);
  assert.equal(channels.length, 6);
  assert.equal(channels.reduce((n, c) => n + c.gaps, 0), 2);
  assert.equal(timing(channels, 404, 1000), "Clock alignment unknown");
  const supply = channels.filter((c) => c.latest.device === "Supply");
  assert.equal(
    timing(supply, 404, 150, mixed.expected_channels),
    "Incomplete channel set · 2 of 6",
  );
  assert.equal(timing(supply, 404, 150), "Within tolerance · 150 µs bound");
  assert.equal(timing(supply, 404, 149), "Outside tolerance · 150 µs bound");
  assert.deepEqual(
    channels.map((c) => c.latest.value),
    [2250, -0.27, 24, 3.5, 38.2, 270],
  );
});

test("partial replays retain expected channel counts and reject conflicting claims", async () => {
  for (const expected_channels of [0, -1, false, 6.5, 5, 65, null]) {
    assert.throws(() => recording(JSON.stringify({ ...mixed, expected_channels })));
  }
  const subset = recording(
    JSON.stringify({ ...mixed, packets: mixed.packets.slice(2, 4) }),
  );
  const counts = [];
  await replay(subset).run(new AbortController().signal, (_, expected) => {
    counts.push(expected);
  });
  assert.deepEqual(counts, [6, 6]);
});

const line = (o) => JSON.stringify(o) + "\n";
const header = line({
  format: "mechspc.stream/1",
  run: "a".repeat(32),
  expected_channels: 6,
});
const end = (packets) => line({ end: "duration", packets });

function snapshots(...items) {
  return gateway(async () => ({
    async getFile() {
      assert(items.length > 0, "Unexpected additional read");
      const next = items.shift();
      if (next instanceof Error) throw next;
      return new Blob([next]);
    },
  }), 1);
}

test("gateway tails split UTF-8, retries an invalidated snapshot and stops on a complete footer", async () => {
  const data = header + mixed.packets.map(line).join("");
  const bytes = new TextEncoder().encode(data);
  const part = bytes.slice(0, bytes.indexOf(194) + 1);
  const source = snapshots(
    header,
    part,
    new DOMException("changed", "NotReadableError"),
    part,
    data,
    data + end(18),
  );
  const cap = new Capture();
  await source.run(new AbortController().signal, (p) => cap.push(p));
  assert.deepEqual(cap.packets, mixed.packets);
});

test("gateway refuses replacement, truncation, oversize and incomplete or conflicting runs", async () => {
  const row = header + line(packet());
  for (const files of [
    [row, header],
    [row, row.replace("a".repeat(32), "b".repeat(32))],
    [row, row.replace('"expected_channels":6', '"expected_channels":7')],
    [row.replace('"expected_channels":6', '"expected_channels":0')],
    ["not a stream\n"],
    [header + "x".repeat(33000)],
    [header + line({ raw: "partial" })],
    [row + end(2)],
    [row + end(1) + line(packet())],
    [row + line({ end: "error", packets: 1 })],
    ["x".repeat(4_000_257)],
  ]) {
    await assert.rejects(
      snapshots(...files).run(new AbortController().signal, () => {}),
      /gateway|stream|Gateway/,
    );
  }
});

test("gateway cancellation avoids opening or further reads and reports recording limits", async () => {
  const ctl = new AbortController();
  const row = header + line(packet());
  let count = 0;
  await snapshots(row + line(packet())).run(ctl.signal, () => {
    count++;
    ctl.abort();
  });
  await gateway(() => assert.fail("must not open")).run(ctl.signal, () => {});
  assert.equal(count, 1);
  assert.equal(
    await snapshots(row + line({ end: "limit", packets: 1 })).run(
      new AbortController().signal,
      () => {},
    ),
    "limit",
  );
});

const sync = {
  method: "ptp", reference: "bench", anchor_us: 5000, utc_us: 6000,
  rate_ppb: -100, residual_ppb: 1, uncertainty_us: 20, valid_for_us: 86_400_000_000,
};
test("drift is signed, rounded outwards and bounded at both endpoints", () => {
  assert.deepEqual(correction(5000, sync), corrected);
  assert.deepEqual(correction(5001, sync), { offset_us: 999, uncertainty_us: 21 });
  const long = 86_400_000_000;
  const max = { ...sync, rate_ppb: 999999, residual_ppb: 1000000 };
  assert.deepEqual(correction(long+5000, max), { offset_us: 1000+86399913, uncertainty_us: 86400021 });
  assert.deepEqual(correction(long+5000, { ...max, rate_ppb: -999999 }),
    { offset_us: 1000-86399914, uncertainty_us: 86400021 });
  assert.equal(correction(long+5001, max), null);
  const run = new Capture();
  run.push(packet({sync, t_us: long+5001}));
  run.push(packet({channel: "b", sync}));
  const channels = [...run.channels.values()];
  assert.match(timing(channels, 0, 1000), /expired/);
  assert.equal(timingSnapshot(channels, 0, 1000), null);
  for (const change of [
    {method:"gps"}, {event:"spurious"}, {method:"trigger"}, {rate_ppb: 1e6+1},
    {residual_ppb: -1}, {residual_ppb: 1e6+1}, {reference:""}, {anchor_us:5001},
    {utc_us: 10}, {utc_us:Number.MAX_SAFE_INTEGER}, {valid_for_us:long+1},
    {method:"ntp", extra: 5}, {uncertainty_us:0.5},
  ]) assert.throws(() => decode(raw({sync:{...sync,...change}})));
  assert.throws(() => decode(raw({sync,...corrected})));
});

test("triggers require a shared event and reference across all sources", () => {
  const trigger = {...sync, method:"trigger", event:"edge-1"};
  for (const other of [{sync}, corrected, {sync:{...trigger, event:"edge-2"}},
    {sync:{...trigger, reference:"other"}}]) {
    const run = new Capture();
    run.push(packet({sync:trigger}));
    run.push(packet({channel:"b", ...other}));
    const channels = [...run.channels.values()];
    assert.match(timing(channels, 0, 100), /mismatch/);
    assert.equal(run.frame().axis, "Trigger event mismatch");
    assert.equal(timingSnapshot(channels, 0, 100), null);
  }
  const run = new Capture();
  for (const channel of ["a","b"]) run.push(packet({channel,sync:trigger}));
  assert.deepEqual(run.frame().axis, { start: 6000, end: 6000 });
  assert.equal(timing([...run.channels.values()], 0, 40), "Within tolerance · 40 µs bound");
});

test("two-rate replay has an independently calculated 381 µs envelope", () => {
  const data = recording(readFileSync(new URL("../docs/examples/clock-study.json", import.meta.url), "utf8"));
  const run = new Capture();
  for (const p of data.packets) run.push(p);
  assert.equal(run.rejected, 0);
  assert.equal(run.late, 1);
  const channels = [...run.channels.values()];
  const report = timingSnapshot(channels, 200, 381);
  assert.deepEqual(report.channels.map(c => [c.lower_us,c.upper_us]), [
    [1800000600200009,1800000600200077],
    [1800000600200190,1800000600200390],
  ]);
  assert.equal(report.bound_us,381);
  assert.equal(timing(channels,200,381), "Within tolerance · 381 µs bound");
  assert.match(timing(channels,200,380), /Outside/);
  assert.deepEqual(cadence(channels[0].history), {median:50000, jitter:4, count:4});
  assert.deepEqual(cadence(channels[1].history), {median:100000, jitter:2, count:2});
  assert.equal(timingSnapshot(channels,2201,1000), null);
  assert.equal(timingSnapshot(channels,200,1000,3), null);
  assert.ok(!JSON.stringify(report).includes("Voltage"));
  const input = {recording:data,frozen_ms:200,tolerance_us:1000};
  assert.deepEqual(attachment(input),input);
  assert.throws(() => attachment({...input, frozen_ms:199}));
  assert.throws(() => attachment({...input, tolerance_us:NaN}));
});

test("source jitter ignores sequence gaps", () => {
  const run = new Capture();
  for (const [seq, t_us] of [[1,10],[2,20],[4,100]]) run.push(packet({seq, t_us}));
  const series = () => cadence([...run.channels.values()][0].history);
  assert.equal(series(), null);
  run.push(packet({seq:5,t_us:120}));
  assert.deepEqual(series(), {median:15,jitter:10,count:2});
});

test("an escaped duplicate timestamp and repeated timing keys cannot influence a verdict", () => {
  const duplicate = raw({sync}).replace('"t_us":', '"\\u0074_us":4200,"t_us":');
  assert.throws(() => decode(duplicate), /Duplicate/);
  assert.throws(() => decode(raw({sync}).replace('"utc_us":', '"utc_us":0,"utc_us":')), /Duplicate/);
  const capture = new Capture();
  capture.push({ ...packet(), raw: duplicate });
  assert.equal(capture.channels.size, 0);
  assert.equal(capture.rejected, 1);
  assert.equal(capture.packets.length, 1);
});

test("published frames stay coherent while accepted, late and invalid input arrives", () => {
  const run = new Capture();
  run.push(packet({ seq: 2, ...corrected }));
  const first = run.frame();
  run.push(packet({ seq: 1, value: 888 }));
  run.push(packet({ seq: 3, value: 999, unit: "A" }));
  run.push(packet({ seq: 5, value: 27, ...corrected }));
  const next = run.frame();
  assert.equal(first.count, 1);
  assert.equal(first.channels[0].history.length, 1);
  assert.equal(first.channels[0].late, 0);
  assert.equal(first.channels[0].latest.seq, 2);
  assert.equal(next.count, 4);
  assert.equal(next.rejected, 1);
  assert.equal(next.late, 1);
  assert.equal(next.channels[0].late, 1);
  assert.equal(next.channels[0].gaps, 2);
  assert.deepEqual(next.channels[0].history.map(p => p.seq), [2, 5]);
  assert.equal(next.channels[0].latest.value, 27);
  assert.ok(next.fill > first.fill);
});

test("plotting refuses incompatible historical evidence even when the latest clocks agree", () => {
  const trigger = { ...sync, method: "trigger", event: "new" };
  for (const [first, issue] of [
    [{}, "Clock alignment unknown"],
    [{ sync: { ...sync, anchor_us: 0, valid_for_us: 1 } }, "Clock reference expired"],
    [{ sync: { ...trigger, event: "old" } }, "Trigger event mismatch"],
  ]) {
    const run = new Capture();
    run.push(packet(first));
    run.push(packet({ seq: 1, sync: trigger }));
    run.push(packet({ channel: "b", sync: trigger }));
    const { axis, channels } = run.frame();
    assert.equal(axis, issue);
    assert.equal(timingSnapshot(channels, 0, 100).bound_us, 40);
  }
});

test("windowing uses shared microseconds for unequal rates and never invents a sample", () => {
  const run = new Capture();
  const epoch = 1_800_000_000_000_000;
  for (const [channel, seq, t_us] of [
    ["fast", 0, 0], ["slow", 0, 10], ["fast", 1, 20], ["fast", 2, 30],
  ]) run.push(packet({channel, seq, t_us, offset_us: epoch, uncertainty_us: 3}));
  const { axis, channels: [fast, slow] } = run.frame();
  assert.deepEqual(axis, { start: epoch, end: epoch + 30 });
  const plot = trace(fast.history, axis, 10);
  assert.deepEqual(plot.vertices.map(v => v.x), [0, 1]);
  assert.equal(plot.count, 2);
  assert.equal(trace(slow.history, axis, 10), null);
  assert.equal(trace(slow.history, axis, 20).vertices[0].x, 0);
  assert.equal(trace(slow.history, axis, 0).vertices[0].x, 1 / 3);
  const separate = trace(slow.history, null, 10);
  assert.equal(separate.vertices[0].x, 0.5);
  assert.equal(separate.vertices[0].y, 0.5);
  assert.equal(separate.vertices[0].move, true);
  assert.equal(separate.start, 10);
  assert.equal(separate.end, 10);
});

test("dense peaks and the final sample survive reduction without bridging hidden gaps", () => {
  const run = new Capture();
  for (let i = 0; i < 5000; i++) {
    // Both spikes and a missing sequence occur within the first time bucket.
    const value = i === 8 ? 1e30 : i === 39 ? -1e30 : 0;
    assert(run.push(packet({seq: i + (i >= 19 ? 1 : 0), t_us: i, value})));
  }
  const { channels: [channel] } = run.frame();
  const before = JSON.stringify(run.packets);
  const plot = trace(channel.history, null, 0);
  assert.equal(plot.count, 5000);
  assert.equal(plot.hi, 1e30);
  assert.equal(plot.lo, -1e30);
  assert.ok(plot.vertices.length <= vertexLimit);
  assert.deepEqual(plot.vertices.slice(0, 4).map(v => [v.point.seq, v.move]),
    [[0, true], [8, false], [40, true], [53, false]]);
  assert.equal(plot.vertices.at(-1).point, channel.latest);
  assert.deepEqual(plot.gaps, [19 / 4999]);
  const tail = trace(channel.history, null, 79);
  assert.equal(tail.count, 80);
  assert.equal(tail.lo, 0);
  assert.equal(tail.hi, 0);
  assert.equal(tail.gaps.length, 0);
  assert.equal(JSON.stringify(run.packets), before);
});

test("simultaneous readings with many gaps remain bounded and disconnected", () => {
  const run = new Capture();
  for (let i = 0; i < 1000; i++) {
    const value = i === 30 ? -1 : i === 40 ? 1 : 0;
    run.push(packet({seq: i * 2, value}));
  }
  const plot = trace(run.frame().channels[0].history, null, 0);
  assert.deepEqual(plot.vertices.map(v => v.point.value), [0, -1, 1, 0]);
  assert.deepEqual(plot.gaps, [0.5]);
  assert.ok(plot.vertices.every(v => v.move && v.x === 0.5));
});
