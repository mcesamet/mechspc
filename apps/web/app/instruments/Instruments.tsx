import { useCallback, useEffect, useRef, useState } from "react";
import { SummaryPanel } from "./SummaryPanel";
import { CalibrationPanel } from "./CalibrationPanel";
import type { Calibration } from "./calibration";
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
import { Trace, interval } from "./Trace";
import { timeWindow } from "./reduction";
import type { ProbeStudy } from "./openfoam";
import type { GridReference } from "../fields/reference";
import { ResultFolder } from "../fields/ResultFolder";
import { GridPanel } from "../fields/GridPanel";
import { RunPanel } from "./RunPanel";
import { TdmsPanel } from "./TdmsPanel";
import { HistoryPanel } from "./HistoryPanel";
import { ProbePanel } from "./ProbePanel";
import "./instruments.css";

type Session = {
  run: number;
  capture: Capture;
  frame: ReturnType<Capture["frame"]>;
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
  return { run: 0, capture, frame: capture.frame(), mode: "replay", origin: data.origin, expected: data.expected_channels };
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
  const snapshot = timingSnapshot(session.frame.channels, elapsed, tolerance, session.expected);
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

export default function Instruments({ attached, onAttach, calibration, onCalibration, probes, onProbes, grid, onGrid }: {
  calibration?: Calibration; onCalibration: (link?: Calibration) => void;
  attached?: Attachment; onAttach: (attachment?: Attachment) => void;
  probes?: ProbeStudy; onProbes: (study?: ProbeStudy) => void;
  grid?: GridReference; onGrid: (ref?: GridReference) => void;
}) {
  const active = useRef<AbortController | null>(null);
  const run = useRef(0);
  const [session, setSession] = useState<Session | undefined>(() => attached && restore(attached.recording));
  const [running, setRunning] = useState(false);
  const [status, message] = useState(attached ? "Project capture · frozen" : "Idle");
  const [durationUs, setDuration] = useState(0);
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
  const start = useCallback(async (source: Adapter, origin: Recording["origin"]) => {
    if (active.current) return;
    const control = new AbortController();
    active.current = control;
    const capture = new Capture();
    const started = performance.now();
    // A replay with no elapsed delay can start and finish in a single render.
    // Give every run its own verification state even when timing values repeat.
    const next: Omit<Session, "frame"> = { run: ++run.current, capture, mode: source.mode, origin };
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
    let shown = 0;
    function publish() {
      if (shown === capture.packets.length) return;
      shown = capture.packets.length;
      setSession({ ...next, frame: capture.frame() });
    }
    const timer = setInterval(() => {
      if (first) return;
      publish();
      tick(Math.max(capture.packets.at(-1)!.elapsed_ms, Math.floor(performance.now() - started - offset)));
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
          publish();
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
        publish();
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
  }, []);
  const openWindow = useCallback((data: Recording, play: boolean) => {
    if (active.current) return;
    if (play) {
      void start(replay(data), data.origin);
      return;
    }
    setSession({ ...restore(data), run: ++run.current });
    tick(data.packets.at(-1)!.elapsed_ms);
    message("Archive window · frozen");
  }, [start]);
  const capture = session?.capture;
  const frame = session?.frame;
  const channels = frame?.channels ?? [];
  const gaps = channels.reduce((total, c) => total + BigInt(c.gaps), BigInt(0));
  const sampling = running && status === "Receiving";
  const shared = frame && typeof frame.axis !== "string" ? frame.axis : null;
  const range = shared && timeWindow(shared, durationUs);
  const showEvidence = !running || typeof alignment(channels, elapsed, session?.expected) === "number";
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
        <div className="source-status">
          <strong role="status">{status}</strong>
          <span>Opening a serial port can reset a device. Check its manual first. No commands are sent.</span>
        </div>
        <details className="source-help">
          <summary>Source and capture limits</summary>
          <p>Use a compatible measurement output streaming MECHSPC v1 JSON lines.
            Follow gateway reads a local .ndjson file. Stop ends viewing only.
            Replay a finished run from its .json capture.</p>
          <p>Captures retain raw lines including invalid ones. Acquisition stops
            in the browser at 5,000 packets or 4 MB. A separate gateway archive can continue.
            Stop and attach or export before leaving this view.</p>
        </details>
        <RunPanel running={running} onUse={openWindow} />
        <ProbePanel attached={probes} onAttach={onProbes} running={running} />
        <HistoryPanel running={running} />
        <TdmsPanel running={running} />
        <GridPanel linked={grid} onLink={onGrid} running={running} />
        <ResultFolder running={running} />
        {attached && <p>Project attachment · {attached.recording.packets.length} packets at {attached.tolerance_us} µs tolerance.
          Save a project file to keep the attachment after closing this tab.</p>}
      </section>
      {attached && !running && <SummaryPanel capture={attached} />}
      {attached && !running && <CalibrationPanel capture={attached} linked={calibration} onLink={onCalibration} />}
      {session && frame && (
        <>
          <section className="panel instrument-summary">
            <div className="trace-toolbar">
              <div className="trace-heading">
                <h2>
                  {session.mode === "replay" ? "Replay · " : ""}
                  {session.origin === "simulated"
                    ? session.mode === "simulated" ? "Simulated motor" : "Simulated input"
                    : session.origin === "gateway"
                      ? "Gateway input"
                      : "Serial input"}
                  {sampling ? "" : " · frozen"}
                </h2>
                <strong>{timing(channels, elapsed, tolerance, session.expected)}</strong>
              </div>
              <label>
                Plot window
                <select value={durationUs} onChange={(e) => setDuration(Number(e.target.value))}>
                  <option value={0}>Full capture</option>
                  <option value={1_000_000}>Last 1 s</option>
                  <option value={5_000_000}>Last 5 s</option>
                  <option value={30_000_000}>Last 30 s</option>
                </select>
              </label>
              <label>
                Capture capacity
                <progress max={1} value={frame.fill} />
                {frame.fill < 0.01 ? "<1" : Math.floor(frame.fill * 100)}% used
              </label>
            </div>
            <p>
              {frame.count} packets · {frame.rejected} invalid ·{" "}
              {frame.late} late or duplicate · {String(gaps)} sequence{" "}
              {gaps === BigInt(1) ? "gap" : "gaps"}
            </p>
            <div className="trace-notes">
              <span>
                {range
                  ? "Shared corrected time axis · " + interval(range.end - range.start)
                  : "Independent source time axes · " + frame.axis}
              </span>
              {showEvidence && <a href="#instrument-evidence">
                {running ? "Clock intervals" : "Save and verify capture"} ↓
              </a>}
            </div>
            <details className="trace-help">
              <summary>How to read the plots</summary>
              <p>{session.expected !== undefined && channels.length === session.expected &&
                channels.length + " of " + session.expected + " channels · "}
                Alignment compares the latest timestamps and their reported uncertainty.
                Window and sample selection change only the plot. Timing checks always use the latest readings. Receipt age uses the capture timeline.</p>
              <p>{range ? "Zero is the latest corrected time across all channels."
                : "Zero is each channel’s latest source time. Compare channels only with compatible clock evidence."}{" "}
                Each plot has its own value scale. Dense plots preserve peaks.
                A dashed mark flags a missing sequence. Late readings remain in the raw file.</p>
            </details>
          </section>
          {!channels.length && <p role="alert">No accepted measurements. Raw lines remain available for export.</p>}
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
                  <div className="instrument-value" data-stale={stale}>
                    {stale ? "Stale" : fmt(p.value) + " " + p.unit}
                  </div>
                  <Trace key={session.run + "/" + durationUs} channel={c}
                    shared={shared} durationUs={durationUs} frozen={!running} />
                  {!stale && p.reference !== undefined && (
                    <p>
                      Reference {fmt(p.reference)} · difference{" "}
                      {fmt(p.value - p.reference)} {p.unit}
                    </p>
                  )}
                  <p className={c.gaps || c.late ? "channel-loss" : undefined}>
                    #{p.seq} · {age} ms since receipt · {c.gaps}{" "}
                    {c.gaps === 1 ? "gap" : "gaps"} · {c.late} late or duplicate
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
          {showEvidence && <section id="instrument-evidence" className="panel" aria-label="Timing and capture">
            <ClockPlot channels={channels} elapsed={elapsed} expected={session.expected} running={running} />
            {!running && <>
              <div className="dev-actions">
                <button onClick={() => onAttach({ recording: asRecording(session), frozen_ms: elapsed, tolerance_us: tolerance })}>
                  {calibration ? "Replace capture and clear calibration" : attached ? "Replace project capture" : "Attach capture to project"}
                </button>
                {attached && <button onClick={() => onAttach(undefined)}>Detach capture</button>}
              </div>
              <FrozenTiming key={session.run + "/" + tolerance} session={session} elapsed={elapsed} tolerance={tolerance} />
            </>}
          </section>}
        </>
      )}
    </div>
  );
}
