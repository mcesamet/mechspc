import { useEffect, useRef, useState } from "react";
import { Activity } from "lucide-react";
import { file, fmt } from "../studyTools";
import {
  Capture,
  recording,
  timing,
  type Adapter,
  type Recording,
  type Channel,
} from "./acquisition";
import { gateway, motor, replay, serial } from "./adapters";
import "./instruments.css";

function Trace({
  history,
  latest,
  range,
}: {
  history: Channel["history"];
  latest: Channel["latest"];
  range: [number, number] | null;
}) {
  const values = history.map((p) => p.value);
  const lo = Math.min(...values),
    hi = Math.max(...values);
  const [start, end] = range ?? [history[0].t_us, latest.t_us];
  const path = history
    .map((p, i) => {
      const x =
        2 + (296 * ((range ? p.utc_us! : p.t_us) - start)) / (end - start || 1);
      const y = hi === lo ? 32 : 60 - (56 * (p.value - lo)) / (hi - lo);
      return (p.gap || !i ? "M" : "L") + x + " " + y;
    })
    .join(" ");
  return (
    <svg
      viewBox="0 0 300 64"
      role="img"
      aria-label={latest.channel + " trend by source time"}
    >
      <path d={path} fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

type Session = {
  capture: Capture;
  mode: Adapter["mode"];
  origin: Recording["origin"];
  expected?: number;
};
export default function Instruments() {
  const active = useRef<AbortController | null>(null);
  const [session, setSession] = useState<Session>();
  const [running, setRunning] = useState(false);
  const [status, message] = useState("Idle");
  const [baud, setBaud] = useState(115200);
  const [tolerance, adjust] = useState(1000);
  const [elapsed, tick] = useState(0);
  useEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [],
  );
  async function start(source: Adapter, origin: Recording["origin"]) {
    if (active.current) return;
    const control = new AbortController();
    active.current = control;
    const capture = new Capture();
    const started = performance.now();
    const next: Session = { capture, mode: source.mode, origin };
    let full = false,
      first = true;
    let offset = 0;
    setRunning(true);
    message(
      source.mode === "gateway"
        ? "Waiting for gateway input"
        : source.mode === "serial"
          ? "Waiting for serial input"
          : "Starting",
    );
    // Publishing snapshots is separate from collecting each measurement.
    const timer = setInterval(() => {
      if (!first) tick(Math.floor(performance.now() - started - offset));
    }, 100);
    let final =
      source.mode === "gateway" ? "Gateway complete" : "Replay complete";
    try {
      const reason = await source.run(control.signal, (p, expected) => {
        if (control.signal.aborted) return;
        if (!capture.push(p)) {
          full = true;
          control.abort();
          return;
        }
        if (first) {
          next.expected = expected;
          // A local stream can contain older readings when the user attaches.
          const age =
            source.mode === "gateway"
              ? Math.max(0, Date.now() - Math.floor(p.received_us / 1000))
              : 0;
          offset =
            source.mode === "replay"
              ? 0
              : performance.now() - started - p.elapsed_ms - age;
          setSession(next);
          first = false;
          message("Receiving");
          tick(p.elapsed_ms + age);
        }
      });
      if (reason === "limit") final = "Gateway capture full";
      if (control.signal.aborted)
        final = full ? "Capture full · stopped" : "Stopped";
    } catch (error) {
      final =
        control.signal.aborted ||
        (error instanceof DOMException && error.name === "AbortError")
          ? "Stopped"
          : error instanceof Error
            ? error.message
            : "Acquisition interrupted";
    } finally {
      clearInterval(timer);
      if (active.current === control) {
        active.current = null;
        setRunning(false);
        if (!first)
          tick(
            source.mode === "replay" && !control.signal.aborted
              ? capture.packets.at(-1)!.elapsed_ms
              : Math.max(
                  capture.packets.at(-1)!.elapsed_ms,
                  Math.floor(performance.now() - started - offset),
                ),
          );
        message(final);
      }
    }
  }
  const capture = session?.capture;
  const channels = Array.from(capture?.channels.values() ?? []);
  const gaps = channels.reduce((total, c) => total + c.gaps, 0);
  const sampling = running && status === "Receiving";
  const times = channels.flatMap((c) => c.history.map((p) => p.utc_us));
  const range: [number, number] | null =
    times.length && times.every((v) => v !== null)
      ? [Math.min(...times), Math.max(...times)]
      : null;
  return (
    <div className="dev instruments">
      <div className="intro">
        <div>
          <div className="crumb">
            <Activity />
            Read-only acquisition
          </div>
          <h1>Instruments</h1>
        </div>
        <div className="dev-actions">
          <button
            className="primary"
            disabled={running}
            onClick={() => start(motor, "simulated")}
          >
            Simulate motor
          </button>
          <button disabled={!running} onClick={() => active.current?.abort()}>
            Stop
          </button>
          <button
            disabled={running || !capture}
            onClick={() =>
              file(
                "capture.json",
                JSON.stringify({
                  format: "mechspc.capture/1",
                  origin: session!.origin,
                  expected_channels: session!.expected,
                  packets: capture!.packets,
                }),
                "application/json",
              )
            }
          >
            Export capture
          </button>
        </div>
      </div>
      <section className="panel">
        <div className="instrument-controls">
          <label>
            Serial baud
            <select
              disabled={running}
              value={baud}
              onChange={(e) => setBaud(Number(e.target.value))}
            >
              {[9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600].map(
                (v) => (
                  <option key={v}>{v}</option>
                ),
              )}
            </select>
          </label>
          <button
            disabled={running}
            onClick={() => start(serial(baud), "serial")}
          >
            Connect serial
          </button>
          <button
            disabled={running}
            onClick={() => start(gateway(), "gateway")}
          >
            Follow gateway
          </button>
          <label>
            Replay capture
            <input
              type="file"
              accept=".json"
              disabled={running}
              onChange={async (e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (!f) return;
                try {
                  if (f.size > 4000256) throw Error("Recording exceeds 4 MB");
                  const data = recording(await f.text());
                  await start(replay(data), data.origin);
                } catch {
                  message(
                    "Invalid recording · select a MECHSPC capture up to 4 MB",
                  );
                }
              }}
            />
          </label>
          <label>
            Alignment tolerance
            <select
              value={tolerance}
              onChange={(e) => adjust(Number(e.target.value))}
            >
              {[100, 1000, 10000, 100000].map((v) => (
                <option key={v} value={v}>
                  {v} µs
                </option>
              ))}
            </select>
          </label>
        </div>
        <p>
          Use only a compatible measurement output streaming MECHSPC v1 JSON
          lines. Opening a serial port can reset a device. Check its manual
          first. No commands are sent.
        </p>
        <p>
          <b>Follow gateway</b> reads a local .ndjson stream from the industrial
          recorder. Stop ends viewing only. For a finished run, replay its
          .json capture.
        </p>
        <p>
          Stop and export before leaving or starting another run. The capture
          stays in this tab and includes raw lines, even invalid ones. Limit
          5,000 packets or 4 MB.
        </p>
        <strong role="status">{status}</strong>
      </section>
      {session && capture && (
        <>
          <section className="panel instrument-summary">
            <h2>
              {session.mode === "replay" ? "Replay · " : ""}
              {session.origin === "simulated"
                ? "Simulated motor"
                : session.origin === "gateway"
                  ? "Gateway input"
                  : "Serial input"}
              {sampling ? "" : " · frozen"}
            </h2>
            <strong>{timing(channels, elapsed, tolerance, session.expected)}</strong>
            <p>
              {capture.packets.length} packets · {capture.rejected} invalid ·{" "}
              {capture.late} late or duplicate · {gaps} sequence{" "}
              {gaps === 1 ? "gap" : "gaps"}
            </p>
            <p>
              {session.expected !== undefined && channels.length === session.expected &&
                channels.length + " of " + session.expected + " channels · "}
              Alignment uses the latest reported timestamps and clock bounds.
              Receipt age uses the capture timeline.{" "}
              {range
                ? "Shared corrected time axis · " +
                  fmt((range[1] - range[0]) / 1000) +
                  " ms."
                : "Independent source time axes."}{" "}
              Each trace has its own value scale.
            </p>
          </section>
          <div className="instrument-grid">
            {channels.map((c) => {
              const p = c.latest;
              const age = Math.max(0, elapsed - p.elapsed_ms);
              const stale = age > 2000;
              return (
                <section
                  className="panel"
                  key={JSON.stringify([p.device, p.channel])}
                >
                  <h2>
                    {p.channel} · {p.device}
                  </h2>
                  <div className="instrument-value">
                    {stale ? "Stale" : fmt(p.value) + " " + p.unit}
                  </div>
                  <Trace {...c} range={range} />
                  {!stale && p.reference !== undefined && (
                    <p>
                      Reference {fmt(p.reference)} · difference{" "}
                      {fmt(p.value - p.reference)} {p.unit}
                    </p>
                  )}
                  <p>
                    #{p.seq} · {age} ms since receipt · {c.gaps}{" "}
                    {c.gaps === 1 ? "gap" : "gaps"}
                  </p>
                  <details>
                    <summary>Timing and evidence</summary>
                    <p>
                      Source {p.clock} · {p.t_us} µs
                      <br />
                      Received {p.received_us} µs UTC
                      <br />
                      {p.utc_us === null
                        ? "Clock alignment unknown"
                        : "Corrected " +
                          p.utc_us +
                          " ± " +
                          p.uncertainty_us +
                          " µs UTC"}
                      {p.utc_us !== null && (
                        <>
                          <br />
                          Reported offset {p.offset_us} µs
                          <br />
                          Host minus corrected time {p.received_us -
                            p.utc_us}{" "}
                          µs (includes clock error)
                        </>
                      )}
                    </p>
                    <p>
                      Calibration · {p.calibration ?? "unknown"}
                      <br />
                      Standard uncertainty ·{" "}
                      {p.u === undefined ? "unknown" : fmt(p.u) + " " + p.unit}
                    </p>
                  </details>
                </section>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
