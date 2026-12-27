// The transport boundary is deliberately independent of React, devices and solvers.
export type Packet = { raw: string; received_us: number; elapsed_ms: number };
export type Adapter = {
  mode: "simulated" | "serial" | "gateway" | "replay";
  run: (
    signal: AbortSignal,
    receive: (packet: Packet, expectedChannels?: number) => void,
  ) => Promise<void | "limit">;
};
export type Reading = {
  v: 1;
  device: string;
  channel: string;
  unit: string;
  seq: number;
  clock: string;
  t_us: number;
  value: number;
  offset_us?: number;
  uncertainty_us?: number;
  calibration?: string;
  u?: number;
  reference?: number;
};
type Point = Reading & {
  utc_us: number | null;
  received_us: number;
  elapsed_ms: number;
  gap: number;
};
export type Channel = { latest: Point; history: Point[]; gaps: number };
export type Recording = {
  format: "mechspc.capture/1";
  origin: "simulated" | "serial" | "gateway";
  expected_channels?: number;
  packets: Packet[];
};

const limit = 5000,
  size = 4_000_000;
const encoder = new TextEncoder();
const allowed = new Set(
  "v device channel unit seq clock t_us value offset_us uncertainty_us calibration u reference".split(
    " ",
  ),
);
const label = (x: unknown) =>
  typeof x === "string" &&
  x.trim() === x &&
  x.length > 0 &&
  x.length <= 80 &&
  !/[\x00-\x1f\x7f]/.test(x);
const count = (n: number) => Number.isSafeInteger(n) && n >= 0;
const scalar = (v: number) => Number.isFinite(v) && Math.abs(v) <= 1e30;

export function decode(raw: string): Reading {
  const r: Reading = JSON.parse(raw);
  if (
    !r ||
    r.v !== 1 ||
    Object.keys(r).some((k) => !allowed.has(k)) ||
    ![r.device, r.channel, r.unit, r.clock].every(label) ||
    !count(r.seq) ||
    !count(r.t_us) ||
    !scalar(r.value) ||
    (r.reference !== undefined && !scalar(r.reference)) ||
    (r.calibration !== undefined && !label(r.calibration)) ||
    (r.u !== undefined && (!scalar(r.u) || r.u < 0))
  )
    throw Error("Invalid measurement");
  if (r.offset_us !== undefined || r.uncertainty_us !== undefined) {
    const utc = r.t_us + r.offset_us!;
    if (
      !Number.isSafeInteger(r.offset_us) ||
      !count(r.uncertainty_us!) ||
      !count(utc) ||
      !count(utc - r.uncertainty_us!) ||
      !count(utc + r.uncertainty_us!)
    )
      throw Error("Invalid timing bounds");
  }
  return r;
}

export class Capture {
  readonly channels = new Map<string, Channel>();
  readonly packets: Packet[] = [];
  rejected = 0;
  late = 0;
  private bytes = 0;
  private previous = 0;

  // False signals backpressure. Never evict an earlier packet silently.
  push(packet: Packet): boolean {
    if (
      !packet ||
      typeof packet.raw !== "string" ||
      packet.raw.length > 4096 ||
      !count(packet.received_us) ||
      !count(packet.elapsed_ms) ||
      packet.elapsed_ms < this.previous ||
      packet.elapsed_ms > 86_400_000 ||
      Object.keys(packet).length !== 3
    )
      throw Error("Invalid capture packet");
    const bytes = encoder.encode(JSON.stringify(packet)).length + 1;
    if (this.packets.length >= limit || this.bytes + bytes > size) return false;
    this.bytes += bytes;
    this.packets.push({ ...packet });
    this.previous = packet.elapsed_ms;
    let r: Reading;
    try {
      r = decode(packet.raw);
    } catch {
      this.rejected++;
      return true;
    }
    const id = JSON.stringify([r.device, r.channel]);
    const channel = this.channels.get(id);
    const last = channel?.latest;
    if (
      (!channel && this.channels.size >= 64) ||
      (last && (last.unit !== r.unit || last.clock !== r.clock))
    ) {
      this.rejected++;
      return true;
    }
    const utc_us = r.offset_us === undefined ? null : r.t_us + r.offset_us;
    if (
      last &&
      (r.seq <= last.seq ||
        r.t_us < last.t_us ||
        (utc_us !== null && last.utc_us !== null && utc_us < last.utc_us))
    ) {
      this.late++;
      return true;
    }
    const gap = last ? r.seq - last.seq - 1 : 0;
    const point = {
      ...r,
      utc_us,
      elapsed_ms: packet.elapsed_ms,
      received_us: packet.received_us,
      gap,
    };
    const history = channel?.history ?? [];
    history.push(point);
    if (history.length > 80) history.shift();
    this.channels.set(id, {
      latest: point,
      history,
      gaps: (channel?.gaps ?? 0) + gap,
    });
    return true;
  }
}

export function timing(
  channels: Channel[],
  elapsed: number,
  tolerance: number,
  expected?: number,
) {
  if (expected !== undefined && channels.length !== expected)
    return channels.length < expected
      ? "Incomplete channel set · " + channels.length + " of " + expected
      : "Unexpected channel count";
  if (channels.length < 2) return "Waiting for two channels";
  const points = channels.map((c) => c.latest);
  if (points.some((p) => elapsed - p.elapsed_ms > 2000)) return "Stale channel";
  if (points.some((p) => p.utc_us === null)) return "Clock alignment unknown";
  const span =
    Math.max(...points.map((p) => p.utc_us! + p.uncertainty_us!)) -
    Math.min(...points.map((p) => p.utc_us! - p.uncertainty_us!));
  return (
    (span <= tolerance ? "Within tolerance" : "Outside tolerance") +
    " · " +
    span +
    " µs bound"
  );
}

export function recording(text: string): Recording {
  if (encoder.encode(text).length > size + 256)
    throw Error("Recording exceeds 4 MB");
  const data = JSON.parse(text);
  if (
    data?.format !== "mechspc.capture/1" ||
    !["serial", "simulated", "gateway"].includes(data.origin) ||
    (data.expected_channels !== undefined &&
      (data.origin !== "gateway" ||
        !count(data.expected_channels) ||
        data.expected_channels < 1 ||
        data.expected_channels > 64)) ||
    !Array.isArray(data.packets) ||
    !data.packets.length ||
    data.packets.length > limit
  )
    throw Error("Expected a MECHSPC capture");
  const check = new Capture();
  for (const p of data.packets)
    if (!check.push(p)) throw Error("Capture exceeds storage limit");
  if (
    data.expected_channels !== undefined &&
    check.channels.size > data.expected_channels
  )
    throw Error("More channels than declared");
  return data;
}
