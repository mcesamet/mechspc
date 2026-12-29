import { strictJson } from "../strictJson.mjs";
// The transport boundary is deliberately independent of React, devices and solvers.
export type Packet = { raw: string; received_us: number; elapsed_ms: number };
export type Adapter = {
  mode: "simulated" | "serial" | "gateway" | "replay";
  run: (
    signal: AbortSignal,
    receive: (packet: Packet, expectedChannels?: number) => void,
  ) => Promise<void | "limit">;
};
export type ClockBasis = {
  method: "ptp" | "ntp" | "trigger";
  reference: string;
  event?: string;
  anchor_us: number;
  utc_us: number;
  rate_ppb: number;
  residual_ppb: number;
  uncertainty_us: number;
  valid_for_us: number;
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
  sync?: ClockBasis;
  offset_us?: number;
  uncertainty_us?: number;
  calibration?: string;
  u?: number;
  reference?: number;
};
export type Point = Reading & {
  utc_us: number | null;
  received_us: number;
  elapsed_ms: number;
  gap: number;
};
export type Channel = { latest: Point; history: Point[]; gaps: number; late: number };
export type Recording = {
  format: "mechspc.capture/1";
  origin: "simulated" | "serial" | "gateway";
  expected_channels?: number;
  packets: Packet[];
};

export type Attachment = {
  recording: Recording;
  frozen_ms: number;
  tolerance_us: number;
};
export const tolerances = [100, 1000, 10000, 100000];

const limit = 5000,
  size = 4_000_000;
const encoder = new TextEncoder();
const allowed = new Set(
  "v device channel unit seq clock t_us value sync offset_us uncertainty_us calibration u reference".split(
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

// Floor the signed correction. Charge the exact remainder to the error
// budget and round the radius up. BigInt avoids losing low bits in long runs.
export function correction(t: number, s: ClockBasis) {
  if (
    !s ||
    !["ptp", "ntp", "trigger"].includes(s.method) ||
    !label(s.reference) ||
    (s.method === "trigger" ? !label(s.event) : s.event !== undefined) ||
    Object.keys(s).length !== (s.method === "trigger" ? 9 : 8) ||
    ![s.anchor_us, s.utc_us, s.uncertainty_us, s.residual_ppb, s.valid_for_us].every(count) ||
    !Number.isSafeInteger(s.rate_ppb) ||
    Math.abs(s.rate_ppb) > 1_000_000 ||
    s.residual_ppb > 1_000_000 ||
    s.valid_for_us > 86_400_000_000 ||
    !count(t) || t < s.anchor_us
  )
    throw Error("Invalid timing reference");
  const dt = t - s.anchor_us;
  if (dt > s.valid_for_us) return null;
  const scale = BigInt(1_000_000_000);
  const product = BigInt(dt) * BigInt(s.rate_ppb);
  const remainder = ((product % scale) + scale) % scale;
  const center = BigInt(s.utc_us) + BigInt(dt) + (product - remainder) / scale;
  const radius = BigInt(s.uncertainty_us) +
    (BigInt(dt) * BigInt(s.residual_ppb) + remainder + scale - BigInt(1)) / scale;
  if (center < radius || center + radius > BigInt(Number.MAX_SAFE_INTEGER))
    throw Error("Invalid corrected time");
  return { offset_us: Number(center) - t, uncertainty_us: Number(radius) };
}

export function decode(raw: string): Reading {
  const r: Reading = strictJson(raw);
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
  if (r.sync !== undefined) {
    if (r.offset_us !== undefined || r.uncertainty_us !== undefined)
      throw Error("Ambiguous clock evidence");
    const corrected = correction(r.t_us, r.sync);
    if (corrected) return { ...r, ...corrected };
    return r; // Expired evidence leaves the reading visible without a UTC claim.
  }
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

  // The capture appends to each history. Pin the array lengths and counters
  // together so later arrivals cannot change an in-progress React render.
  frame() {
    const channels = Array.from(this.channels.values(), (c) => ({
      ...c,
      history: c.history.slice(),
    }));
    return {
      channels,
      count: this.packets.length,
      rejected: this.rejected,
      late: this.late,
      fill: Math.max(this.packets.length / limit, this.bytes / size),
      axis: correctedAxis(channels),
    };
  }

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
      channel && last &&
      (r.seq <= last.seq ||
        r.t_us < last.t_us ||
        (utc_us !== null && last.utc_us !== null && utc_us < last.utc_us))
    ) {
      this.late++;
      channel.late++;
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
    this.channels.set(id, {
      latest: point,
      history,
      gaps: (channel?.gaps ?? 0) + gap,
      late: channel?.late ?? 0,
    });
    return true;
  }
}

// Apply the same evidence rules to a latest-value comparison and to the
// complete series. A valid latest pair cannot repair an earlier clock gap.
function clockIssue(points: Point[]) {
  if (points.some((p) => p.sync && p.utc_us === null)) return "Clock reference expired";
  if (points.some((p) => p.utc_us === null)) return "Clock alignment unknown";
  const trigger = points.find((p) => p.sync?.method === "trigger")?.sync;
  if (trigger && points.some((p) =>
    p.sync?.method !== "trigger" || p.sync.reference !== trigger.reference ||
    p.sync.event !== trigger.event))
    return "Trigger event mismatch";
}

function correctedAxis(channels: Channel[]) {
  if (channels.length < 2) return "Waiting for two channels";
  const issue = clockIssue(channels.flatMap((c) => c.history));
  if (issue) return issue;
  // Capture rejects corrected time regressions, so endpoints suffice here.
  return {
    start: Math.min(...channels.map((c) => c.history[0].utc_us!)),
    end: Math.max(...channels.map((c) => c.latest.utc_us!)),
  };
}

export function alignment(
  channels: Channel[],
  elapsed: number,
  expected?: number,
): number | string {
  if (expected !== undefined && channels.length !== expected)
    return channels.length < expected
      ? "Incomplete channel set · " + channels.length + " of " + expected
      : "Unexpected channel count";
  if (channels.length < 2) return "Waiting for two channels";
  const points = channels.map((c) => c.latest);
  if (points.some((p) => elapsed - p.elapsed_ms > 2000)) return "Stale channel";
  const issue = clockIssue(points);
  if (issue) return issue;
  return Math.max(...points.map((p) => p.utc_us! + p.uncertainty_us!)) -
    Math.min(...points.map((p) => p.utc_us! - p.uncertainty_us!));
}

export function timing(
  channels: Channel[],
  elapsed: number,
  tolerance: number,
  expected?: number,
) {
  const span = alignment(channels, elapsed, expected);
  if (typeof span === "string") return span;
  return (
    (span <= tolerance ? "Within tolerance" : "Outside tolerance") +
    " · " +
    span +
    " µs bound"
  );
}

// Source-period jitter excludes gaps. Arrival time includes buffering.
export function cadence(history: Point[]) {
  // Keep this diagnostic local to the latest 80 readings at every zoom.
  const recent = history.slice(-80);
  const periods = recent.slice(1).flatMap((p, i) =>
    p.gap ? [] : [p.t_us - recent[i].t_us],
  );
  if (periods.length < 2) return null;
  periods.sort((a, b) => a - b);
  const mid = Math.floor(periods.length / 2);
  const median = periods.length % 2
    ? periods[mid]
    : periods[mid - 1] + (periods[mid] - periods[mid - 1]) / 2;
  return { median, jitter: periods.at(-1)! - periods[0], count: periods.length };
}

export function timingSnapshot(
  channels: Channel[],
  elapsed: number,
  tolerance: number,
  expected?: number,
) {
  const bound = alignment(channels, elapsed, expected);
  if (typeof bound === "string") return null;
  return {
    expected_channels: expected ?? channels.length,
    tolerance_us: tolerance,
    bound_us: bound,
    channels: channels.map(({ latest: p }) => ({
      t_us: p.t_us,
      age_ms: Math.max(0, elapsed - p.elapsed_ms),
      lower_us: p.utc_us! - p.uncertainty_us!,
      upper_us: p.utc_us! + p.uncertainty_us!,
      ...(p.sync
        ? { sync: p.sync }
        : { offset_us: p.offset_us, uncertainty_us: p.uncertainty_us }),
    })),
  };
}

export function recording(text: string): Recording {
  if (encoder.encode(text).length > size + 256)
    throw Error("Recording exceeds 4 MB");
  const data = strictJson(text);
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
  return {
    format: "mechspc.capture/1",
    origin: data.origin,
    expected_channels: data.expected_channels,
    packets: data.packets,
  };
}

export function attachment(value: Attachment): Attachment {
  const data = recording(JSON.stringify(value.recording));
  if (!tolerances.includes(value.tolerance_us) || !count(value.frozen_ms) ||
      value.frozen_ms < data.packets.at(-1)!.elapsed_ms)
    throw Error("Invalid capture timeline or tolerance");
  return { recording: data, frozen_ms: value.frozen_ms, tolerance_us: value.tolerance_us };
}
