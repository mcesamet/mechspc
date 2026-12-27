import test from "node:test";
import assert from "node:assert/strict";
import {
  Capture,
  decode,
  recording,
  timing,
} from "../apps/web/app/instruments/acquisition.ts";
import { gateway, motor, serial, replay } from "../apps/web/app/instruments/adapters.ts";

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
  assert.equal([...run.channels.values()][0].history.length, 80);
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

import { readFileSync } from "node:fs";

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
