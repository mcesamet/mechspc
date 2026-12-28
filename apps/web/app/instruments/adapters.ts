import { strictJson } from "../strictJson.mjs";
import type { Adapter, Packet, Recording } from "./acquisition";

export function clock() {
  const start = performance.now();
  return (raw: string): Packet => ({
    raw,
    elapsed_ms: Math.floor(performance.now() - start),
    received_us: Date.now() * 1000,
  });
}

function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve) => {
    if (signal.aborted) return resolve();
    function done() {
      clearTimeout(timer);
      signal.removeEventListener("abort", done);
      resolve();
    }
    const timer = setTimeout(done, ms);
    signal.addEventListener("abort", done, { once: true });
  });
}

export const motor: Adapter = {
  mode: "simulated",
  async run(signal, receive) {
    const packet = clock();
    let seq = 0;
    while (!signal.aborted) {
      const t_us = Date.now() * 1000;
      const wave = Math.sin(seq / 9);
      const readings = [
        ["Speed", "rpm", 2450 + 35 * wave, 2500],
        ["Voltage", "V", 24.13 - 0.07 * wave, 24],
        ["Current", "A", 3.82 + 0.21 * wave, 3.7],
        ["Torque", "N·m", 0.29 + 0.02 * wave, 0.3],
        ["Temperature", "°C", 47.3 + 0.4 * wave, 45.8],
      ];
      for (const [channel, unit, value, reference] of readings) {
        if (signal.aborted) return;
        receive(
          packet(
            JSON.stringify({
              v: 1,
              device: "Motor example",
              channel,
              unit,
              value,
              reference,
              seq,
              t_us,
              clock: "synthetic",
              offset_us: 0,
              uncertainty_us: 0,
            }),
          ),
        );
      }
      seq++;
      await pause(100, signal);
    }
  },
};

export function replay(data: Recording): Adapter {
  return {
    mode: "replay",
    async run(signal, receive) {
      const start = performance.now();
      for (const p of data.packets) {
        const delay = p.elapsed_ms - (performance.now() - start);
        if (delay > 0) await pause(delay, signal);
        if (signal.aborted) return;
        receive(p, data.expected_channels);
      }
    },
  };
}

// The CLI and browser consume the same bounded UTF-8 line protocol.
export class Lines {
  private pending = "";
  private decoder = new TextDecoder("utf-8", { fatal: true });
  *feed(value: Uint8Array) {
    this.pending += this.decoder.decode(value, { stream: true });
    const lines = this.pending.split("\n");
    this.pending = lines.pop()!;
    for (const line of lines) yield line.replace(/\r$/, "");
    if (this.pending.length > 4097)
      throw Error("Line exceeds the capture limit");
  }
  finish() {
    const last = this.pending + this.decoder.decode();
    this.pending = "";
    return last;
  }
}

// Deliberately expose only the readable side of a selected serial port.
type Port = {
  open: (options: { baudRate: number }) => Promise<void>;
  readable: ReadableStream<Uint8Array> | null;
  close: () => Promise<void>;
};
type Serial = { requestPort: () => Promise<Port> };

export function serial(
  baudRate: number,
  api = (navigator as Navigator & { serial?: Serial }).serial,
): Adapter {
  return {
    mode: "serial",
    async run(signal, receive) {
      if (!api)
        throw Error(
          "Web Serial requires a supported browser on localhost or HTTPS.",
        );
      const port = await api.requestPort();
      if (signal.aborted) return;
      await port.open({ baudRate });
      try {
        if (signal.aborted) return;
        const reader = port.readable?.getReader();
        if (!reader) throw Error("No readable stream");
        const packet = clock(),
          lines = new Lines();
        const stop = () => {
          void reader.cancel().catch(() => {});
        };
        signal.addEventListener("abort", stop, { once: true });
        try {
          while (!signal.aborted) {
            const { done, value } = await reader.read();
            if (signal.aborted) return;
            if (done)
              throw Error(
                "Serial stream ended. Any incomplete line was discarded.",
              );
            for (const raw of lines.feed(value)) {
              if (signal.aborted) return;
              receive(packet(raw));
            }
          }
        } finally {
          signal.removeEventListener("abort", stop);
          reader.releaseLock();
        }
      } finally {
        await port.close();
      }
    },
  };
}

type GatewayFile = { getFile: () => Promise<Blob> };
type Picker = () => Promise<GatewayFile>;

async function chooseStream(): Promise<GatewayFile> {
  const browser = window as Window & {
    showOpenFilePicker?: (options: {
      multiple: boolean;
      types: { description: string; accept: Record<string, string[]> }[];
    }) => Promise<GatewayFile[]>;
  };
  if (!browser.showOpenFilePicker)
    throw Error(
      "File access unavailable · use Replay capture with the final JSON",
    );
  const [handle] = await browser.showOpenFilePicker({
    multiple: false,
    types: [
      {
        description: "MECHSPC gateway stream",
        accept: { "application/x-ndjson": [".ndjson"] },
      },
    ],
  });
  return handle;
}

function row(bytes: Uint8Array): Record<string, unknown> {
  try {
    const obj = strictJson(
      new TextDecoder("utf-8", { fatal: true }).decode(bytes),
    );
    if (obj && typeof obj === "object" && !Array.isArray(obj)) return obj;
  } catch {
    // Do not display file contents or parser excerpts.
  }
  throw Error("Invalid gateway stream");
}

// A file snapshot may be invalidated by the writer before either read finishes.
// Validate its run identifier before consuming the new, newline-terminated rows.
async function snapshot(handle: GatewayFile, cursor: number) {
  const file = await handle.getFile();
  if (file.size < cursor) throw Error("Gateway stream truncated");
  if (file.size > 4_000_256) throw Error("Gateway stream exceeds 4 MB");
  const first = new Uint8Array(await file.slice(0, 128).arrayBuffer());
  const end = first.indexOf(10);
  if (end === -1) throw Error("Select a running MECHSPC gateway stream");
  const header = row(first.subarray(0, end));
  if (
    header.format !== "mechspc.stream/1" ||
    typeof header.run !== "string" ||
    !/^[0-9a-f]{32}$/.test(header.run) ||
    typeof header.expected_channels !== "number" ||
    !Number.isInteger(header.expected_channels) ||
    header.expected_channels < 1 ||
    header.expected_channels > 64 ||
    Object.keys(header).length !== 3
  )
    throw Error("Select a MECHSPC .ndjson stream");
  const start = cursor || end + 1;
  const bytes = new Uint8Array(await file.slice(start).arrayBuffer());
  return { run: header.run, expected: header.expected_channels, start, bytes };
}

export function gateway(pick: Picker = chooseStream, pollMs = 250): Adapter {
  return {
    mode: "gateway",
    async run(signal, receive) {
      if (signal.aborted) return;
      const handle = await pick();
      let run: string | undefined;
      let expected: number | undefined;
      let cursor = 0,
        count = 0,
        retries = 0;
      while (!signal.aborted) {
        let part;
        try {
          part = await snapshot(handle, cursor);
          retries = 0;
        } catch (error) {
          if (
            !(error instanceof DOMException) ||
            error.name !== "NotReadableError" ||
            ++retries > 8
          )
            throw error;
          await pause(pollMs, signal);
          continue;
        }
        if (signal.aborted) return;
        if (run && (run !== part.run || expected !== part.expected))
          throw Error("Gateway stream replaced");
        run = part.run;
        expected = part.expected;
        cursor = part.start;
        let from = 0;
        const bytes = part.bytes;
        for (let i = 0; i < bytes.length; i++) {
          if (i - from > 32768) throw Error("Gateway row too long");
          if (bytes[i] !== 10) continue;
          const item = row(bytes.subarray(from, i));
          if ("end" in item) {
            if (
              i + 1 !== bytes.length ||
              !count ||
              item.packets !== count ||
              Object.keys(item).length !== 2 ||
              (item.end !== "duration" && item.end !== "limit")
            )
              throw Error("Gateway capture incomplete · check the recorder");
            if (item.end === "limit") return "limit" as const;
            return;
          }
          if (++count > 5000) throw Error("Too many gateway packets");
          if (
            Object.keys(item).length !== 3 ||
            typeof item.raw !== "string" ||
            typeof item.received_us !== "number" ||
            typeof item.elapsed_ms !== "number"
          )
            throw Error("Invalid gateway packet");
          receive(
            {
              raw: item.raw,
              received_us: item.received_us,
              elapsed_ms: item.elapsed_ms,
            },
            expected,
          );
          if (signal.aborted) return;
          from = i + 1;
        }
        // Retry only the incomplete suffix, including any split UTF-8 character.
        cursor += from;
        await pause(pollMs, signal);
      }
    },
  };
}
