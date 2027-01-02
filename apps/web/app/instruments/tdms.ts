import { Section, width } from "./tdmsBytes.ts";

export const maxTdmsBytes = 8_000_000;
type Clock = ReturnType<Section["timestamp"]>;
type Block = Clock & { offset_us: number; start_us: number; gap_before: number; values: number[] };
export type Waveform = {
  path: string; group: string; name: string; unit: string; type: number; interval_us: number;
  segments: Block[];
};
type Description = Omit<Waveform, "segments"> & {
  clock: Clock; offset_us: number; count: number;
};

function micros(seconds: number) {
  const us = seconds * 1e6, rounded = Math.round(us);
  if (Math.abs(us - rounded) > 1e-6 || !Number.isSafeInteger(rounded))
    throw Error("TDMS increment and offset must use whole microseconds");
  return rounded;
}

function properties(meta: Section, channel: boolean) {
  const count = meta.u32();
  if (count > 6) throw Error("Unexpected TDMS properties");
  const seen = new Set<string>();
  let clock: Clock | undefined, unit = "", axis = "";
  let increment = 0, offset = NaN, samples = 0;
  for (let i = 0; i < count; i++) {
    const key = meta.text(), type = meta.u32();
    if (seen.has(key)) throw Error("Duplicate TDMS property");
    seen.add(key);
    if (!channel && key === "name" && type === 32) { meta.text(); continue; }
    if (!channel) throw Error("Unsupported TDMS group or file property");
    if (key === "wf_start_time" && type === 68) clock = meta.timestamp();
    else if (key === "wf_start_offset" && type === 10) offset = micros(meta.number(type));
    else if (key === "wf_increment" && type === 10) increment = micros(meta.number(type));
    else if (key === "wf_samples" && (type === 3 || type === 7)) samples = meta.number(type);
    else if (key === "wf_xunit_string" && type === 32) axis = meta.text();
    else if (key === "unit_string" && type === 32) unit = meta.text();
    else throw Error("Unsupported TDMS waveform property or type");
  }
  if (!channel) return;
  if (!clock || !unit || axis !== "s" || !Number.isFinite(offset) || increment <= 0 || samples < 1)
    throw Error("Incomplete TDMS waveform, time axis or units");
  return { clock, unit, interval_us: increment, offset_us: offset, samples };
}

function metadata(meta: Section, bytes: number, budget: number) {
  const count = meta.u32(), paths = new Set<string>(), groups = new Set<string>();
  if (count > 129) throw Error("Too many TDMS objects");
  const entries: Description[] = [];
  for (let i = 0; i < count; i++) {
    const path = meta.text(), index = meta.u32();
    if (paths.has(path)) throw Error("Duplicate TDMS object");
    paths.add(path);
    const names = /^\/'((?:[^']|'')+)'(?:\/'((?:[^']|'')+)')?$/.exec(path);
    if (!names && path !== "/") throw Error("Invalid TDMS object path");
    const group = names?.[1].replaceAll("''", "'"), name = names?.[2]?.replaceAll("''", "'");
    if (group?.trim() !== group || name?.trim() !== name) throw Error("Ambiguous TDMS object path");
    if (!name || !group) {
      if (index !== 0xffffffff) throw Error("TDMS group or file carries raw data");
      properties(meta, false);
      if (group) groups.add(group);
      continue;
    }
    if (index !== 20 || entries.length >= 64) throw Error("Expected up to 64 complete TDMS channel indices");
    const type = meta.u32();
    if (meta.u32() !== 1) throw Error("Expected one-dimensional TDMS data");
    const n = meta.u64();
    if (!n || n > budget) throw Error("Expected 1 to 50,000 total TDMS samples");
    budget -= n;
    bytes -= n * width(type);
    const p = properties(meta, true)!;
    if (n !== p.samples) throw Error("TDMS sample count disagrees with raw index");
    entries.push({ path, group, name, type, count: n, unit: p.unit, clock: p.clock,
      interval_us: p.interval_us, offset_us: p.offset_us });
  }
  if (bytes || meta.remaining) throw Error("Expected exactly one complete TDMS chunk");
  if (!paths.has("/") || !entries.length || entries.some(e => !groups.has(e.group)) ||
      new Set(entries.map(e => e.group)).size !== groups.size)
    throw Error("Expected file, groups and their TDMS channels");
  return entries;
}

// Compare against the first segment before rounding. Two origins can differ by
// one tick when a writer splits a time between timestamp and offset.
function aligned(first: Block, clock: Clock, offset: number, elapsed: number) {
  const seconds = BigInt(clock.seconds_1904) - BigInt(first.seconds_1904);
  const ticks = BigInt(clock.fraction_ticks) - BigInt(first.fraction_ticks);
  const us = seconds * BigInt(1_000_000) + BigInt(offset) - BigInt(first.offset_us) - BigInt(elapsed);
  const error = us * BigInt(2) ** BigInt(64) + ticks * BigInt(1_000_000);
  return error >= BigInt(-1_000_000) && error <= BigInt(1_000_000);
}

function append(c: Waveform, e: Description, raw: Section) {
  if (e.unit !== c.unit || e.type !== c.type || e.interval_us !== c.interval_us)
    throw Error("Changed TDMS unit, numeric type or cadence");
  const start_us = e.clock.epoch_us + e.offset_us;
  const span = (e.count - 1) * c.interval_us;
  const first = c.segments[0], prev = c.segments.at(-1);
  const elapsed = start_us - (first?.start_us ?? start_us);
  if (![start_us, span, start_us + span, elapsed, elapsed + span].every(Number.isSafeInteger))
    throw Error("TDMS time exceeds safe precision");
  let gap_before = 0;
  if (prev) {
    const delta = start_us - prev.start_us;
    gap_before = delta / c.interval_us - prev.values.length;
    if (gap_before < 0 || delta % c.interval_us || !aligned(first, e.clock, e.offset_us, elapsed))
      throw Error("Overlapping or off-grid TDMS segments");
  }
  const values = Array.from({ length: e.count }, () => raw.number(e.type));
  c.segments.push({ ...e.clock, offset_us: e.offset_us, start_us, gap_before, values });
}

export function parseTdms(bytes: ArrayBuffer) {
  if (!bytes.byteLength || bytes.byteLength > maxTdmsBytes) throw Error("Expected TDMS up to 8 MB");
  const file = new Section(new DataView(bytes));
  const channels = new Map<string, Waveform>();
  let segments = 0, samples = 0, version = 0;
  while (file.remaining) {
    if (++segments > 128) throw Error("Too many TDMS segments");
    if (file.u32() !== 0x6d534454 || file.u32() !== 14)
      throw Error("Expected complete little-endian TDMS segments with contiguous data");
    const current = file.u32();
    if ((current !== 4712 && current !== 4713) || (version && current !== version))
      throw Error("Unsupported or changing TDMS version");
    version = current;
    const size = file.u64(), metadataSize = file.u64();
    const raw = file.split(size), meta = raw.split(metadataSize);
    const entries = metadata(meta, raw.remaining, 50_000 - samples);
    if (segments > 1 && entries.length !== channels.size) throw Error("Changed TDMS channels");
    for (const e of entries) {
      const { path, group, name, unit, type, interval_us } = e;
      if (segments === 1) channels.set(path, { path, group, name, unit, type, interval_us, segments: [] });
      const channel = channels.get(path);
      if (!channel) throw Error("Changed TDMS channels");
      append(channel, e, raw);
      samples += e.count;
    }
  }
  return { format: "mechspc.tdms/1", version, segments, samples, channels: [...channels.values()] };
}

export async function inspectTdms(bytes: ArrayBuffer) {
  if (!globalThis.crypto?.subtle) throw Error("Use HTTPS or localhost to verify file integrity.");
  const report = parseTdms(bytes);
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  const source_sha256 = Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2, "0")).join("");
  return { ...report, source_sha256 };
}
