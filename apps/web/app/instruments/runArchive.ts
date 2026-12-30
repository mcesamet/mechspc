import { strictJson } from "../strictJson.mjs";
import type { Packet, Reading, Recording } from "./acquisition";

// Only offsets and compact per-block metadata stay in memory during indexing.
type Header = {
  format: "mechspc.run/1"; mode: "live" | "offline"; run: string;
  expected_channels: number; limit_bytes: number; mapping_sha256: string;
};
type Block = {
  chunk: number; offset: number; first_ms: number; last_ms: number;
  bytes: number; sha256: string; packets: number; frames: number;
};
export type RunIndex = {
  file: Blob; header: Header; blocks: Block[]; digest: string;
  frames: number; packets: number; ignored: number;
  end: "offline" | "duration" | "limit" | "error" | "interrupted";
};
type Options = { signal?: AbortSignal; progress?: (fraction: number) => void };
export type Window = { from: number; until: number; recover: boolean };
type Decode = (raw: string) => Reading;
const lineLimit = 1024, maxTime = 86_400_000;
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
const size = (s: string) => encoder.encode(s).length;
const integer = (n: number, lo: number, hi: number) => Number.isSafeInteger(n) && n >= lo && n <= hi;
const digest = (s: unknown) => typeof s === "string" && /^[a-f0-9]{64}$/.test(s);
const keys = (x: unknown, n: number) =>
  !!x && typeof x === "object" && !Array.isArray(x) && Object.keys(x).length === n;

async function hash(bytes: Uint8Array<ArrayBuffer>) {
  if (!globalThis.crypto?.subtle) throw Error("Use HTTPS or localhost to check recordings.");
  const result = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(result), b => b.toString(16).padStart(2,"0")).join("");
}

async function readLine(file: Blob, offset: number) {
  const bytes = new Uint8Array(await file.slice(offset, offset + lineLimit).arrayBuffer());
  const end = bytes.indexOf(10);
  if (end === -1) {
    if (bytes.length === lineLimit || bytes[0] !== 91) throw Error("Invalid archive index line.");
    return null; // The writer stopped in the middle of a final record.
  }
  const text = decoder.decode(bytes.subarray(0, end));
  const pair = strictJson(text, "run index");
  if (!Array.isArray(pair) || pair.length !== 2 || !pair[0] || typeof pair[0] !== "object" ||
      Array.isArray(pair[0]) || !digest(pair[1]) || JSON.stringify(pair) !== text ||
      pair[1] !== await hash(encoder.encode(JSON.stringify(pair[0]))))
    throw Error("Archive index checksum mismatch.");
  return { meta: pair[0], digest: pair[1] as string, next: offset + end + 1 };
}

export async function indexRun(file: Blob, options: Options = {}): Promise<RunIndex> {
  options.signal?.throwIfAborted();
  if (!file.size || file.size > 1024 ** 3) throw Error("Select a recording up to 1 GiB.");
  const header = await readLine(file, 0);
  const h = header?.meta;
  if (!header || !keys(h, 6) || h.format !== "mechspc.run/1" ||
      typeof h.run !== "string" || !/^[a-f0-9]{32}$/.test(h.run) ||
      (h.mode !== "live" && h.mode !== "offline") || !integer(h.expected_channels, 1, 64) ||
      !integer(h.limit_bytes, 1024 ** 2, 1024 ** 3) || file.size > h.limit_bytes || !digest(h.mapping_sha256))
    throw Error("Invalid MECHSPC run header.");
  const index: RunIndex = { file, header: h, digest: header.digest, frames: 0, packets: 0,
    blocks: [], end: "interrupted", ignored: 0 };
  let offset = header.next;
  while (offset < file.size) {
    options.signal?.throwIfAborted();
    const line = await readLine(file, offset);
    if (!line) break;
    const a = line.meta;
    if (a.previous !== index.digest) throw Error("Missing or reordered archive block.");
    if ("end" in a) {
      if (!keys(a, 5) || !["duration", "offline", "limit", "error"].includes(a.end) ||
          (a.end === "offline" && h.mode !== "offline") || (a.end === "duration" && h.mode !== "live") ||
          a.frames !== index.frames || a.packets !== index.packets || a.chunks !== index.blocks.length ||
          line.next !== file.size) throw Error("Invalid archive ending or trailing bytes.");
      index.end = a.end;
      index.digest = line.digest;
      offset = line.next;
      break;
    }
    if (!keys(a, 8) || index.blocks.length >= 16384 || a.chunk !== index.blocks.length ||
        !integer(a.bytes, 1, 524288) || !integer(a.first_ms, index.blocks.at(-1)?.last_ms ?? 0, maxTime) ||
        !integer(a.last_ms, a.first_ms, maxTime) || !integer(a.frames, 1, 256) ||
        !integer(a.packets, a.frames, a.frames * h.expected_channels) || !digest(a.sha256))
      throw Error("Invalid archive block metadata.");
    if (line.next + a.bytes > file.size) break;
    index.blocks.push({ ...a, offset: line.next });
    index.frames += a.frames;
    index.packets += a.packets;
    index.digest = line.digest;
    offset = line.next + a.bytes;
    if (index.blocks.length % 32 === 0) options.progress?.(offset / file.size);
  }
  index.ignored = file.size - offset;
  if (!index.blocks.length) throw Error("No complete recording blocks.");
  return index;
}

export const incomplete = (run: RunIndex) => run.end === "interrupted" || run.end === "error";

type EventRow = { event: string; packets: Packet[] };
async function blockRows(run: RunIndex, b: Block, decode: Decode, channels: Set<string>) {
  const data = new Uint8Array(await run.file.slice(b.offset, b.offset + b.bytes).arrayBuffer());
  if (await hash(data) !== b.sha256) throw Error("Checksum mismatch in archive block " + (b.chunk + 1) + ".");
  const lines = decoder.decode(data).split("\n", 258);
  if (lines.pop() !== "" || lines.length !== b.frames) throw Error("Invalid frame count.");
  let previous = b.first_ms, count = 0;
  const rows: EventRow[] = [];
  for (const line of lines) {
    const row: EventRow = strictJson(line, "archive frame");
    if (!keys(row, 2) || typeof row.event !== "string" || size(row.event) > 32768 ||
        !Array.isArray(row.packets) || !integer(row.packets.length, 1, run.header.expected_channels))
      throw Error("Invalid archive frame.");
    const event = strictJson(row.event, "original event");
    const final = b.chunk === run.blocks.length - 1 && rows.length === b.frames - 1;
    if ((!final && !row.event.endsWith("\n")) || row.event.slice(0, -1).includes("\n") ||
        !keys(event, 4) || typeof event.device !== "string" ||
        !event.frame || typeof event.frame !== "object" || Array.isArray(event.frame) ||
        !integer(event.received_us, 0, Number.MAX_SAFE_INTEGER) ||
        !integer(event.elapsed_ms, previous, b.last_ms) || (!count && event.elapsed_ms !== b.first_ms))
      throw Error("Inconsistent archive timeline.");
    const names = new Set<string>();
    for (const p of row.packets) {
      if (!keys(p, 3) || typeof p.raw !== "string" || p.raw.length > 4096 ||
          p.elapsed_ms !== event.elapsed_ms || p.received_us !== event.received_us)
        throw Error("Archive packet disagrees with the original frame.");
      const reading = decode(p.raw);
      if (reading.device !== event.device || names.has(reading.channel))
        throw Error("Unexpected device or duplicate channel in a frame.");
      names.add(reading.channel);
      channels.add(JSON.stringify([reading.device, reading.channel]));
      if (channels.size > run.header.expected_channels) throw Error("Too many channels in archive.");
      count++;
    }
    previous = event.elapsed_ms;
    rows.push(row);
  }
  if (count !== b.packets || previous !== b.last_ms) throw Error("Archive block totals disagree.");
  return rows;
}

export async function verifyRun(run: RunIndex, decode: Decode, options: Options = {}) {
  const channels = new Set<string>();
  for (const b of run.blocks) {
    options.signal?.throwIfAborted();
    await blockRows(run, b, decode, channels);
    if (b.chunk % 16 === 0) options.progress?.((b.chunk + 1) / run.blocks.length);
  }
  if (!incomplete(run) && channels.size !== run.header.expected_channels)
    throw Error("Recording is missing configured channels.");
}

// Range endpoints are original monotonic milliseconds. Only the replay's
// elapsed origin moves. All device clocks, receipts and raw readings survive.
export async function runWindow(run: RunIndex, window: Window, decode: Decode, options: Options = {}) {
  const { from, until, recover } = window;
  if (!integer(from, 0, maxTime) || !integer(until, from + 1, maxTime + 1))
    throw Error("Use whole milliseconds with the end after the start.");
  if (incomplete(run) && !recover) throw Error("Confirm recovery of the incomplete recording.");
  const blocks = run.blocks.filter(b => b.last_ms >= from && b.first_ms < until);
  const packets: Packet[] = [], events: string[] = [];
  const channels = new Set<string>();
  let start = -1, bytes = 0, sourceBytes = 0;
  for (const b of blocks) {
    options.signal?.throwIfAborted();
    for (const row of await blockRows(run, b, decode, channels)) {
      const ms = row.packets[0].elapsed_ms;
      if (ms < from || ms >= until) continue;
      if (start < 0) start = ms;
      events.push(row.event);
      sourceBytes += size(row.event);
      for (const p of row.packets) {
        const packet = { ...p, elapsed_ms: ms - start };
        bytes += size(JSON.stringify(packet)) + 1;
        if (packets.length >= 5000 || bytes > 4_000_000 || sourceBytes > 8_000_000)
          throw Error("Choose a smaller window. Limit 5,000 packets, 4 MB of readings and 8 MB of events.");
        packets.push(packet);
      }
    }
  }
  options.signal?.throwIfAborted();
  if (!packets.length) throw Error("No observations in that interval.");
  const capture: Recording = { format: "mechspc.capture/1", origin: "gateway",
    expected_channels: run.header.expected_channels, packets };
  const source = events.join("");
  const receipt = {
    format: "mechspc.run-window/1", run: run.header.run, mode: run.header.mode, end: run.end,
    index_sha256: run.digest, mapping_sha256: run.header.mapping_sha256, ignored_bytes: run.ignored,
    from_ms: from, until_ms: until, origin_ms: start, frames: events.length, packets: packets.length,
    blocks_checked: blocks.length, total_blocks: run.blocks.length,
    events_sha256: await hash(encoder.encode(source)),
    capture_sha256: await hash(encoder.encode(JSON.stringify(capture))),
  };
  return { capture, source, receipt };
}
