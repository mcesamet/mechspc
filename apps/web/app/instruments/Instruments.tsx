import { useEffect, useRef, useState } from "react";
import { Activity } from "lucide-react";
import { LeanCheck } from "../LeanCheck";
import { sha256 } from "../archive";
import { file, fmt } from "../studyTools";
import {
  Capture,
  cadence,
  alignment,
  timingSnapshot,
  tolerances,
  type Attachment,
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
  run: number;
  capture: Capture;
  mode: Adapter["mode"];
  origin: Recording["origin"];
  expected?: number;
};
function asRecording(session: Session): Recording {
  return {
    format: "mechspc.capture/1",
    origin: session.origin,
    expected_channels: session.expected,
    packets: session.capture.packets,
  };
}

function restore(data: Recording): Session {
  const capture = new Capture();
  for (const packet of data.packets) capture.push(packet);
  return { run: 0, capture, mode: "replay", origin: data.origin, expected: data.expected_channels };
}

function ClockPlot({ channels, elapsed, expected, running }: {
  channels: Channel[]; elapsed: number; expected?: number; running: boolean;
}) {
  const span = alignment(channels, elapsed, expected);
  if (typeof span !== "number") return null;
  const start = Math.min(...channels.map(c => c.latest.utc_us! - c.latest.uncertainty_us!));
  const pct = (dt: number) => (span ? 100 * dt / span : 50) + "%";
  return <details className="clock-plot" open={!running && channels.length <= 6}>
    <summary>Latest clock intervals · {channels.length} channels</summary>
    <p>Offsets from the earliest possible instant, {start} µs UTC. A dot marks each corrected time. The band shows its reported uncertainty.</p>
    {channels.map(({ latest: p }) => {
      const offset = p.utc_us! - start;
      const radius = p.uncertainty_us!;
      return <div className="clock-row" key={JSON.stringify([p.device, p.channel])}>
        <b>{p.channel} · {p.device}</b>
        <div className="clock-axis" aria-hidden="true">
          <span style={{ left: pct(offset - radius), width: span ? pct(radius * 2) : 0 }} />
          <i style={{ left: pct(offset) }} />
        </div>
        <span>+{offset} ± {radius} µs</span>
      </div>;
    })}
  </details>;
}

function FrozenTiming({ session, elapsed, tolerance }: {
  session: Session; elapsed: number; tolerance: number;
}) {
  const [error, fail] = useState("");
  const [report, set] = useState<{ capture_sha256: string; bound_us: number; tolerance_us: number }>();
  const snapshot = timingSnapshot([...session.capture.channels.values()], elapsed, tolerance, session.expected);
  if (!snapshot) return <p>A timing check needs at least two fresh, comparable channels.</p>;
  return <>
    <p>Check the latest intervals with Lean. Only timing metadata and a capture checksum go to the verification API. Sensor values stay local.</p>
    {report ? <LeanCheck timing={report} /> :
      <button onClick={async () => {
        try {
          const capture_sha256 = await sha256(JSON.stringify(asRecording(session)));
          set({ ...snapshot, capture_sha256 });
        } catch (err) { fail(err instanceof Error ? err.message : "Cannot checksum capture"); }
      }}>Check timing with Lean</button>}
    {error && <p role="alert">{error}</p>}
  </>;
}

export default function Instruments({ attached, onAttach }: {
  attached?: Attachment; onAttach: (attachment?: Attachment) => void;
}) {
  const active = useRef<AbortController | null>(null);
  const run = useRef(0);
  const [session, setSession] = useState<Session | undefined>(() => attached && restore(attached.recording));
  const [running, setRunning] = useState(false);
  const [status, message] = useState(attached ? "Project capture · frozen" : "Idle");
  const [baud, setBaud] = useState(115200);
  const [tolerance, adjust] = useState(attached?.tolerance_us ?? 1000);
  const [elapsed, tick] = useState(attached?.frozen_ms ?? 0);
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
    // A replay with no elapsed delay can start and finish in a single render.
    // Give every run its own verification state even when timing values repeat.
    const next: Session = { run: ++run.current, capture, mode: source.mode, origin };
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
                JSON.stringify(asRecording(session!)),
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
              {tolerances.map((v) => (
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
          Stop and attach or export before leaving this view. A capture includes
          raw lines, even invalid ones. Limit 5,000 packets or 4 MB.
        </p>
        <strong role="status">{status}</strong>
        {attached && <p>Project attachment · {attached.recording.packets.length} packets at {attached.tolerance_us} µs tolerance.
          Save a project file to keep the attachment after closing this tab.</p>}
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
            <ClockPlot channels={channels} elapsed={elapsed} expected={session.expected} running={running} />
            {!running && <>
              <div className="dev-actions">
                <button onClick={() => onAttach({ recording: asRecording(session), frozen_ms: elapsed, tolerance_us: tolerance })}>
                  {attached ? "Replace project capture" : "Attach capture to project"}
                </button>
                {attached && <button onClick={() => onAttach(undefined)}>Detach capture</button>}
              </div>
              <FrozenTiming key={session.run + "/" + tolerance} session={session} elapsed={elapsed} tolerance={tolerance} />
            </>}
          </section>
          <div className="instrument-grid">
            {channels.map((c) => {
              const p = c.latest;
              const period = cadence(c.history);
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
                      Clock {p.clock} · {p.t_us} µs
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
                          Effective offset {p.offset_us} µs
                          <br />
                          Host minus corrected time {p.received_us -
                            p.utc_us}{" "}
                          µs (includes clock error)
                        </>
                      )}
                    </p>
                    <p>
                      {period ? <>Median source period {period.median} µs · peak-to-peak jitter {period.jitter} µs over {period.count} consecutive intervals</>
                        : "Need two gap-free intervals to estimate jitter."}
                    </p>
                    {p.sync && <p>
                      {p.sync.method.toUpperCase()} · {p.sync.reference}
                      {p.sync.event && " · event " + p.sync.event}
                      <br />Rate correction {p.sync.rate_ppb} ppb · residual ±{p.sync.residual_ppb} ppb
                      <br />Anchor {p.sync.anchor_us} µs → {p.sync.utc_us} ± {p.sync.uncertainty_us} µs UTC
                      <br />Reference age {p.t_us - p.sync.anchor_us} / {p.sync.valid_for_us} µs
                      {p.utc_us === null && " · expired"}
                    </p>}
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
