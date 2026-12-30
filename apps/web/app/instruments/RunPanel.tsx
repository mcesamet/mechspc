import { memo, useEffect, useRef, useState } from "react";
import { file } from "../studyTools";
import { decode, recording, type Recording } from "./acquisition";
import { incomplete, indexRun, runWindow, verifyRun, type RunIndex } from "./runArchive";

type Preview = Awaited<ReturnType<typeof runWindow>>;
type Work = { signal: AbortSignal; progress: (fraction: number) => void };
const count = (n: number, unit: string) => n + " " + unit + (n === 1 ? "" : "s");
const endings = {
  offline: "End of input", duration: "Duration reached", limit: "Storage limit reached",
  error: "Acquisition error", interrupted: "Interrupted recording",
};

export const RunPanel = memo(function RunPanel({ running, onUse }: {
  running: boolean; onUse: (data: Recording, play: boolean) => void;
}) {
  const [run, select] = useState<RunIndex>();
  const [preview, show] = useState<Preview>();
  const [from, setFrom] = useState("");
  const [until, setUntil] = useState("");
  const [recover, confirm] = useState(false);
  const [verified, mark] = useState(false);
  const [busy, working] = useState("");
  const [fraction, progress] = useState(0);
  const [error, warn] = useState("");
  const active = useRef<AbortController | null>(null);
  const picker = useRef<HTMLInputElement | null>(null);
  useEffect(() => () => { active.current?.abort(); }, []);
  useEffect(() => { if (running) active.current?.abort(); }, [running]);

  async function work(label: string, fn: (options: Work) => Promise<void>) {
    if (running || active.current) return;
    const controller = new AbortController();
    active.current = controller;
    working(label);
    progress(0);
    warn("");
    show(undefined);
    try {
      await fn({ signal: controller.signal, progress });
    } catch (e) {
      mark(false);
      if (!controller.signal.aborted) warn(e instanceof SyntaxError ? "Invalid JSON in the recording."
        : e instanceof Error ? e.message : "Cannot read recording.");
    } finally {
      active.current = null;
      working("");
    }
  }
  function range(start: string, end: string) {
    show(undefined);
    warn("");
    setFrom(start);
    setUntil(end);
  }
  function read(input: File) {
    return work("Reading index", async options => {
      select(undefined);
      mark(false);
      confirm(false);
      const next = await indexRun(input, options);
      options.signal.throwIfAborted();
      const first = next.blocks[0];
      const last = next.packets <= 5000 && input.size <= 4000000 ? next.blocks.at(-1)! : first;
      range(String(first.first_ms), String(last.last_ms + 1));
      select(next);
    });
  }

  const receipt = preview?.receipt;
  const ready = run && (!incomplete(run) || recover);
  return <details className="run-study">
    <summary>Long recordings and recovery</summary>
    <p>Open a local .mechspc-run file. Read its index, then check a time window or every block.
      Only an attached window goes into a project. Source events can contain private device data.</p>
    <fieldset disabled={!!busy || running}>
      <label>Local run archive · up to 1 GiB
        <input ref={picker} type="file" accept=".mechspc-run" onChange={(e) => {
          const input = e.target.files?.[0];
          if (input) void read(input);
        }} />
      </label>
      {run && <>
        <p><strong>{endings[run.end]}</strong> · {run.header.mode} · {count(run.frames, "frame")} · {count(run.packets, "packet")} · {count(run.blocks.length, "block")}
          <br />{run.blocks[0].first_ms} to {run.blocks.at(-1)!.last_ms} ms elapsed · Run {run.header.run.slice(0, 8)}</p>
        {run.end === "limit" && <p>Recording stopped at capacity. Later input is absent.</p>}
        {incomplete(run) && <div className="run-recovery">
          <p>Incomplete run. The last observations may be missing. Excluded tail of {count(run.ignored, "byte")}.</p>
          <label><input type="checkbox" checked={recover} onChange={e => {
            confirm(e.target.checked);
            show(undefined);
          }} /> Recover complete blocks only</label>
        </div>}
        <div className="dev-actions">
          <button disabled={!ready} onClick={() => work("Checking blocks", async options => {
            mark(false);
            await verifyRun(run, decode, options);
            options.signal.throwIfAborted();
            mark(true);
          })}>Verify all blocks</button>
          <span>{verified ? "All complete blocks verified" : "Index checked"}</span>
          <button onClick={() => {
            if (picker.current) picker.current.value = "";
            select(undefined);
            range("", "");
          }}>Close archive</button>
        </div>
        <p>Choose elapsed milliseconds. Include the start and exclude the end.
          A window can hold up to 5,000 packets, 4 MB of readings and 8 MB of events.</p>
        <div className="instrument-controls">
          <label>Start (ms)
            <input type="number" min={0} max={86400000} value={from} onChange={e => range(e.target.value, until)} />
          </label>
          <label>End (ms, exclusive)
            <input type="number" min={1} max={86400001} value={until} onChange={e => range(from, e.target.value)} />
          </label>
          <button className="primary" disabled={!ready || !from || !until} onClick={() => work("Checking window", async options => {
            const next = await runWindow(run, { from: Number(from), until: Number(until), recover }, decode, options);
            options.signal.throwIfAborted();
            recording(JSON.stringify(next.capture));
            show(next);
          })}>Inspect window</button>
        </div>
        {receipt && preview && <>
          <p><strong>{count(receipt.frames, "frame")} · {count(receipt.packets, "packet")}</strong> · Checked {receipt.blocks_checked} of {count(receipt.total_blocks, "block")}
            <br />Replay starts at {receipt.origin_ms} ms in this run. Device clocks and receipt times are unchanged.</p>
          <div className="dev-actions">
            <button className="primary" onClick={() => onUse(preview.capture, false)}>Open frozen window</button>
            <button onClick={() => onUse(preview.capture, true)}>Replay window</button>
            <button onClick={() => file("window.json", JSON.stringify(preview.capture), "application/json")}>Download window</button>
            <button onClick={() => file("receipt.json", JSON.stringify(receipt), "application/json")}>Download receipt</button>
            <button onClick={() => file("events.ndjson", preview.source, "application/x-ndjson")}>Export source events</button>
          </div>
        </>}
      </>}
    </fieldset>
    {busy && <div className="dev-actions">
      <label>{busy} <progress max={1} value={fraction || undefined} /></label>
      <button onClick={() => active.current?.abort()}>Cancel read</button>
    </div>}
    {error && <p role="alert">{error}</p>}
  </details>;
});
