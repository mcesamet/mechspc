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
        receive(p);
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
