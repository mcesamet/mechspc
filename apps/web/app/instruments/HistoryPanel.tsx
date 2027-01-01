import { memo, useMemo, useState } from "react";
import { sha256 } from "../archive";
import { file, fmt } from "../studyTools";
import { SeriesPlot } from "./Trace";
import { reduceSeries } from "./reduction";
import { mapHistory, maxHistoryBytes, parseHistory, type HistoryTable } from "./solverHistory";

type Source = { table: HistoryTable; hash: string };
type Report = ReturnType<typeof mapHistory>;

function Trace({ report, hash }: { report: Report; hash: string }) {
  const [index, select] = useState(0);
  const { quantity, unit, axisUnit, rows } = report;
  const plot = useMemo(() => {
    let gap = 0;
    const data = rows.flatMap(r => {
      if (r.value === null) { gap++; return []; }
      const point = { ...r, seq: r.line, value: r.value, gap };
      gap = 0;
      return [point];
    });
    return reduceSeries(data, r => r.position, { start: rows[0].position, end: rows.at(-1)!.position })!;
  }, [rows]);
  const cursor = plot.locate(index);
  const p = cursor.point;
  return <>
    <div className="probe-preview">
      <figure className="instrument-trace">
        <SeriesPlot plot={plot} cursor={cursor} label={quantity + " by " + report.axis} />
        <figcaption>
          <span>{plot.start} to {plot.end} · {axisUnit}</span>
          <span>{fmt(plot.lo)} to {fmt(plot.hi)} {unit}</span>
        </figcaption>
      </figure>
      <div className="trace-inspector">
        <strong>{p.value} {unit} · {axisUnit} {p.position}</strong>
        <div>Row {p.line} · source {p.raw} {report.sourceUnit} at {p.rawAxis}</div>
        <input aria-label="Solver history sample" type="range" min={0} max={plot.count - 1}
          value={index} onChange={e => select(Number(e.target.value))} />
        <div>{plot.count} values · {report.missing} missing</div>
      </div>
    </div>
    {report.omitted.length > 0 && <p>Omitted columns · {report.omitted.join(", ")}</p>}
    <button onClick={() => file("solver-history.json", JSON.stringify({ ...report, source_sha256: hash }), "application/json")}>
      Download mapped history</button>
  </>;
}

function Mapping({ source }: { source: Source }) {
  const { table, hash } = source;
  const [axis, x] = useState(table.horizontal[0]), [quantity, y] = useState(table.vertical[0]);
  const mapped = useMemo(() => {
    try { return mapHistory(table, axis, quantity); }
    catch (e) { return e instanceof Error ? e.message : "Invalid mapping"; }
  }, [table, axis, quantity]);
  return <>
    <p>{table.data.length} rows · SHA-256 {hash.slice(0, 12)}…</p>
    <div className="history-columns">
      <label>Horizontal axis<select value={axis} onChange={e => x(e.target.value)}>
        {table.horizontal.map(s => <option key={s}>{s}</option>)}
      </select></label>
      <label>History quantity<select value={quantity} onChange={e => y(e.target.value)}>
        {table.vertical.map(s => <option key={s}>{s}</option>)}
      </select></label>
    </div>
    {typeof mapped === "string" ? <p role="alert">{mapped}</p> :
      <Trace key={axis + quantity} report={mapped} hash={hash} />}
  </>;
}

export const HistoryPanel = memo(function HistoryPanel({ running }: { running: boolean }) {
  const [source, setSource] = useState<Source>();
  const [busy, load] = useState(false);
  const [error, warn] = useState("");
  async function read(input: File) {
    setSource(undefined);
    warn("");
    load(true);
    try {
      if (input.size > maxHistoryBytes) throw Error("History exceeds 2 MB");
      const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await input.arrayBuffer());
      setSource({ table: parseHistory(text), hash: await sha256(text) });
    } catch (e) {
      warn(e instanceof TypeError ? "Expected UTF-8 CSV" : e instanceof Error ? e.message : "Cannot read history");
    } finally { load(false); }
  }
  return <details className="probe-study solver-history">
    <summary>Solver history CSV</summary>
    <p>Inspect SU2 residuals by iteration or temperature probes by time. Use headers such as Time [ms] and Temperature [K].
      The file stays in this tab. Keep the original for verification.</p>
    <fieldset disabled={busy || running}>
      <label>Solver CSV · up to 2 MB
        <input type="file" accept=".csv" onChange={e => {
          const next = e.target.files?.[0];
          e.target.value = "";
          if (next) void read(next);
        }} />
      </label>
      {error && <p role="alert">{error}</p>}
      {source && <>
        <Mapping key={source.hash} source={source} />
        <button onClick={() => setSource(undefined)}>Close history</button>
      </>}
    </fieldset>
  </details>;
});
