import { strict as assert } from "node:assert";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { inspectTdms, parseTdms, maxTdmsBytes } from "../apps/web/app/instruments/tdms.ts";
import { Section } from "../apps/web/app/instruments/tdmsBytes.ts";

const original = readFileSync(new URL("../docs/examples/drive.tdms", import.meta.url));
const boundary = Number(original.readBigUInt64LE(12)) + 28;
const first = original.subarray(0, boundary);
const raw = 28 + Number(original.readBigUInt64LE(20));
const channel = "/'Drive'/'Temperature'";
function after(label, from = 0) {
  const start = original.indexOf(label, from);
  assert.notEqual(start, -1);
  return start + Buffer.byteLength(label);
}
const index = after(channel);
const property = (key, start = 0) => after(key, start) + 4;
const input = (b = original) => Uint8Array.from(b).buffer;
function reject(change, expected) {
  const bytes = Buffer.from(original);
  change(bytes);
  assert.throws(() => parseTdms(input(bytes)), expected);
}

test("full waveform, separate names, fractional origin, gaps and untouched original", async () => {
  const bytes = input();
  const result = await inspectTdms(bytes);
  assert.equal(result.source_sha256, createHash("sha256").update(original).digest("hex"));
  assert.deepEqual(Buffer.from(bytes), original);
  assert.equal(result.samples, 16);
  const [motor, speed, jacket] = result.channels;
  assert.equal(jacket.group, "Jacket's A");
  assert.equal(jacket.name, motor.name);
  assert.deepEqual(result.channels.map(c => c.unit), ["K", "rpm", "°C"]);
  assert.equal(motor.segments[1].start_us, 1796126400130000);
  assert.equal(motor.segments[1].fraction_ticks, "2305843009213693952");
  assert.equal(motor.segments[1].gap_before, 2);
  assert.equal(speed.segments[1].gap_before, 0);
  assert.deepEqual(jacket.segments[1].values, [33.5, 34.25]);
  const older = Buffer.from(first);
  older.writeUInt32LE(4712, 8);
  assert.equal(parseTdms(input(older)).version, 4712);
});

test("all shortened prefixes except one complete segment fail, including final sample loss", () => {
  for (let n = 0; n < original.length; n++) {
    const read = () => parseTdms(input(original.subarray(0, n)));
    if (n === boundary) assert.equal(read().samples, 8);
    else assert.throws(read, Error);
  }
  assert.throws(() => parseTdms(new ArrayBuffer(maxTdmsBytes + 1)), /8 MB/);
  reject(b => b.writeUInt32LE(0xffffffff, 28), /objects/);
  reject(b => b.writeUInt32LE(0xffffffff, 32), /length/);
  reject(b => b.writeUInt32LE(0xffffffff, index + 20), /properties/);
  reject(b => b.writeBigUInt64LE(50001n, index + 12), /50,000/);
  reject(b => b.writeBigUInt64LE(0n, index + 12), /50,000/);
});

test("invalid lead-in, shared indices, interleaving, version and chunk changes are refused", () => {
  for (const flags of [0, 6, 10, 46, 78, 142]) reject(b => b.writeUInt32LE(flags, 4), /little-endian/);
  reject(b => b.write("TDSh"), /little-endian/);
  reject(b => b.writeUInt32LE(4712, boundary + 8), /version/);
  reject(b => b.writeBigUInt64LE(2n ** 64n - 1n, 12), /precision/);
  reject(b => b.writeBigUInt64LE(BigInt(boundary), 20), /Truncated/);
  reject(b => b.writeBigUInt64LE(BigInt(boundary - 27), 12), /one complete/);
  reject(b => b.writeUInt32LE(0, index), /indices/);
  reject(b => b.writeUInt32LE(32, index + 4), /numeric type/);
  reject(b => b.writeUInt32LE(2, index + 8), /one-dimensional/);
  reject(b => b.writeUInt32LE(4, property("wf_samples")), /count/);
});

test("ambiguous paths, invisible labels, duplicate and unsupported properties are refused", () => {
  reject(b => b.write(" ", index - 2), /Ambiguous/);
  reject(b => b.write("!", index - 1), /object path/);
  reject(b => b.write("S", index - 2 + boundary), /Changed TDMS channels/);
  reject(b => b.write("D", after("/'Drive'") - 2), /groups/);
  reject(b => b.writeUInt8(0xff, index - 2), TypeError);
  reject(b => b.writeUInt8(0, index - 2), /Unsafe/);
  reject(b => b.writeUInt32LE(10, after("wf_start_time")), /waveform property/);
  reject(b => {
    b.write("wf_start_time", after("wf_start_offset") - 15);
    b.writeUInt32LE(13, after("wf_start_offset") - 19);
  }, /Duplicate/);
  reject(b => b.write("NI_Scale[0]", after("unit_string") - 11), /waveform property/);
  reject(b => b.write("m", property("wf_xunit_string") + 4), /time axis/);
});

test("overlap, cadence changes and fractional clock errors cannot create false continuity", () => {
  const second = key => property(key, boundary);
  reject(b => b.write("C", second("unit_string") + 4), /unit/);
  reject(b => b.writeUInt32LE(4, boundary + index + 4), /numeric type/);
  reject(b => b.writeDoubleLE(.002, second("wf_increment")), /cadence/);
  reject(b => b.writeDoubleLE(.0000015, second("wf_increment")), /whole microseconds/);
  reject(b => b.writeDoubleLE(.002, second("wf_start_offset")), /Overlapping/);
  reject(b => b.writeDoubleLE(.0045, second("wf_start_offset")), /off-grid/);
  const stamp = second("wf_start_time");
  reject(b => b.writeBigUInt64LE(b.readBigUInt64LE(stamp) + 1024n, stamp), /off-grid/);
  const shifted = Buffer.from(original);
  shifted.writeBigInt64LE(3878971201n, stamp + 8);
  shifted.writeDoubleLE(-.995, second("wf_start_offset"));
  assert.equal(parseTdms(input(shifted)).channels[0].segments[1].gap_before, 2);
});

test("decode signed and unsigned integer types with exactness limits, bound floats and epochs", () => {
  const block = Buffer.alloc(30, 255);
  const view = new DataView(input(block));
  const bytes = new Section(view);
  for (const type of [1, 2, 3, 4]) assert.equal(bytes.number(type), -1);
  for (const type of [5, 6, 7]) assert.equal(bytes.number(type), 2 ** (2 ** (type - 5) * 8) - 1);
  assert.throws(() => bytes.number(8), /precision/);
  view.setBigInt64(0, -9007199254740992n, true);
  assert.throws(() => new Section(view).number(4), /precision/);
  view.setBigUint64(0, 1n, true);
  assert.equal(new Section(view).number(8), 1);
  view.setBigInt64(8, -1n, true);
  assert.equal(new Section(view).timestamp().epoch_us, -2082844801000000);
  view.setBigUint64(0, 2n ** 64n - 1n, true);
  assert.equal(new Section(view).timestamp().epoch_us, -2082844800000000);
  reject(b => b.writeBigInt64LE(2n ** 62n, property("wf_start_time") + 8), /precision/);
  reject(b => b.writeDoubleLE(NaN, raw), /finite/);
  reject(b => b.writeFloatLE(Infinity, boundary - 4), /finite/);
});
