import { memo, useMemo, useState } from "react";
import { sha256 } from "../archive";
import { file, fmt } from "../studyTools";
import { SeriesPlot } from "./Trace";
import { reduceSeries } from "./reduction";
import { checkStudy, maxProbeBytes, parseProbes, series, type ProbeStudy, type ProbeTable } from "./openfoam";

type Source = Pick<ProbeStudy, "source" | "sha256"> & { table: ProbeTable };

function firstSelection(table: ProbeTable) {
  for (const [segment, rows] of table.segments.entries()) {
    const probe = table.probes.find((p) => !p.missing && rows.some((r) => r.values[p.id] !== null));
    if (probe) return { probe: probe.id, segment };
  }
  throw Error("No probe data");
}

function ProbePlot({ study, table }: { study: ProbeStudy; table: ProbeTable }) {
  const { probe, segment, timeUnit, unit } = study;
  const rows = table.segments[segment];
  const plot = useMemo(() => reduceSeries(series(table, probe, segment), (p) => p.time,
    { start: rows[0].time, end: rows.at(-1)!.time }), [table, probe, segment, rows]);
  const [index, select] = useState(0);
  if (!plot) return <p role="alert">No available readings for this selection.</p>;
  const cursor = plot.locate(index);
  const label = "OpenFOAM probe " + probe + " temperature in " + unit;
  return <div className="probe-preview">
    <figure className="instrument-trace">
      <SeriesPlot plot={plot} cursor={cursor} label={label} />
      <figcaption>
        <span>{plot.start} to {plot.end} {timeUnit} · simulation time</span>
        <span>{fmt(plot.lo)} to {fmt(plot.hi)} {unit}</span>
      </figcaption>
    </figure>
    <div className="trace-inspector">
      <strong>{cursor.point.value} {unit} at {cursor.point.time} {timeUnit}</strong>
      <div>{plot.count} of {rows.length} readings · {plot.vertices.length} plotted</div>
      {plot.count > 1 && <>
        <input type="range" min={0} max={plot.count - 1} value={index}
          aria-label="Simulation sample" aria-valuetext={cursor.point.value + " " + unit + " at " + cursor.point.time + " " + timeUnit}
          onChange={(e) => select(Number(e.target.value))} />
        <div className="dev-actions">
          <button onClick={() => select(plot.minIndex)}>Minimum</button>
          <button onClick={() => select(plot.maxIndex)}>Maximum</button>
          <button onClick={() => select(plot.count - 1)}>Last sample</button>
        </div>
      </>}
    </div>
  </div>;
}

export const ProbePanel = memo(function ProbePanel({ attached, onAttach, running }: {
  attached?: ProbeStudy;
  onAttach: (study?: ProbeStudy) => void;
  running: boolean;
}) {
  const [source, setSource] = useState<Source | undefined>(() =>
    attached && { ...attached, table: parseProbes(attached.source) });
  const [study, setStudy] = useState(attached);
  const [editing, edit] = useState(false);
  const [busy, load] = useState(false);
  const [error, warn] = useState("");
  const table = source?.table;
  const missing = table?.probes.filter((p) => p.missing).map((p) => p.id);
  const changed = study !== attached;

  async function read(input: File) {
    warn("");
    load(true);
    try {
      if (!/^T(?:\.(?:txt|dat))?$/.test(input.name))
        throw Error("Choose the temperature field T, T.txt or T.dat. Pressure and vector fields are unsupported.");
      if (input.size > maxProbeBytes) throw Error("Probe file exceeds 2 MB");
      const source = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await input.arrayBuffer());
      const table = parseProbes(source);
      setSource({ source, table, sha256: await sha256(source) });
      setStudy(undefined);
      edit(true);
    } catch (e) {
      warn(e instanceof TypeError ? "Expected a UTF-8 text export." : e instanceof Error ? e.message : "Cannot read probe file");
    } finally { load(false); }
  }

  return <details className="probe-study" open={!!attached}>
    <summary>OpenFOAM temperature probes{attached && " · attached"}</summary>
    <p>Open a scalar T file from postProcessing. The source stays in this tab unless you attach and save it.
      Simulation time has no assumed connection to sensor clocks. No solver or case scripts run.</p>
    <fieldset disabled={busy || running}>
      <label>OpenFOAM T file · up to 2 MB
        <input type="file" onChange={(e) => {
          const next = e.target.files?.[0];
          e.target.value = "";
          if (next) void read(next);
        }} />
      </label>
      {source && table && <>
        <p>Loaded T · {table.probes.length} probe {table.probes.length === 1 ? "location" : "locations"} · {table.count} time {table.count === 1 ? "row" : "rows"} · SHA-256 {source.sha256.slice(0, 12)}…</p>
        {!!missing?.length && <p className="channel-loss">Unavailable probes · {missing.join(", ")}</p>}
        {!!table.missingValues && <p className="channel-loss">{table.missingValues} missing values excluded</p>}
        {table.segments.length > 1 && <p className="channel-loss">Repeated or decreasing simulation time.
          Review the {table.segments.length} segments separately.</p>}
        {editing && <form key={source.sha256} onSubmit={(event) => {
          event.preventDefault();
          try {
            const data = new FormData(event.currentTarget);
            const result: ProbeStudy = {
              field: "T", source: source.source, sha256: source.sha256,
              producer: String(data.get("producer")).trim(), region: String(data.get("region")).trim(),
              timeUnit: data.get("timeUnit") as ProbeStudy["timeUnit"],
              lengthUnit: data.get("lengthUnit") as ProbeStudy["lengthUnit"],
              unit: data.get("unit") as ProbeStudy["unit"],
              ...(study ? { probe: study.probe, segment: study.segment } : firstSelection(table)),
            };
            checkStudy(result);
            setStudy(result);
            edit(false);
            warn("");
          } catch (e) { warn(e instanceof Error ? e.message : "Check the source information"); }
        }}>
          <p>Confirm the temperature field and units against the originating case. The file does not declare them.</p>
          <div className="instrument-controls">
            <label>Producer and version<input required name="producer" maxLength={80} defaultValue={study?.producer} placeholder="OpenFOAM Foundation 13" /></label>
            <label>Case region<input required name="region" maxLength={80} defaultValue={study?.region} placeholder="housing" /></label>
            <label>Simulation time unit<select required name="timeUnit" defaultValue={study?.timeUnit ?? ""}>
              <option value="">Choose unit</option><option>s</option><option>ms</option></select></label>
            <label>Coordinate unit<select required name="lengthUnit" defaultValue={study?.lengthUnit ?? ""}>
              <option value="">Choose unit</option><option>m</option><option>mm</option></select></label>
            <label>Temperature unit<select required name="unit" defaultValue={study?.unit ?? ""}>
              <option value="">Choose unit</option><option>K</option><option>°C</option></select></label>
          </div>
          <button type="submit">Preview temperatures</button>
        </form>}
        {study && !editing && <>
          <p><b>{study.producer} · {study.region}</b> · T ({study.unit})</p>
          <div className="instrument-controls">
            <label>Probe location<select value={study.probe}
              onChange={(e) => {
                setStudy({ ...study, probe: Number(e.target.value) });
                warn("");
              }}>
              {table.probes.map((p) => <option key={p.id} value={p.id}
                disabled={p.missing || !table.segments[study.segment].some((r) => r.values[p.id] !== null)}>
                #{p.id} · ({p.xyz.join(", ")}) {study.lengthUnit}{p.missing && " · unavailable"}
              </option>)}
            </select></label>
            <label>Time segment<select value={study.segment} onChange={(e) => {
              const segment = Number(e.target.value);
              const rows = table.segments[segment];
              const probe = rows.some((r) => r.values[study.probe] !== null) ? study.probe
                : firstSelection({ ...table, segments: [rows] }).probe;
              setStudy({ ...study, segment, probe });
              warn("");
            }}>
              {table.segments.map((rows, i) => <option key={i} value={i}
                disabled={!rows.some((r) => r.values.some((v) => v !== null))}>
                {i + 1} · {rows[0].time} to {rows.at(-1)!.time} {study.timeUnit}
              </option>)}
            </select></label>
          </div>
          <ProbePlot key={study.sha256 + "/" + study.probe + "/" + study.segment} study={study} table={table} />
          <div className="dev-actions">
            <button onClick={() => edit(true)}>Edit source details</button>
            <button onClick={() => file("T", study.source, "text/plain")}>Export original T</button>
            <button disabled={!changed} onClick={() => onAttach(study)}>
              {attached ? "Update project probes" : "Attach probes to project"}
            </button>
          </div>
        </>}
      </>}
      {attached && <div className="dev-actions">
        <p>Project attachment · {attached.region} · probe {attached.probe}, segment {attached.segment + 1}.
          {changed || editing ? " Preview changes are not attached." : " Save with Project files to keep this study."}</p>
        {(changed || editing) && <button onClick={() => {
          setSource({ ...attached, table: parseProbes(attached.source) });
          setStudy(attached);
          edit(false);
          warn("");
        }}>Restore attached probes</button>}
        <button onClick={() => onAttach(undefined)}>Detach probes</button>
      </div>}
    </fieldset>
    {running && <p>Stop acquisition to open or edit a simulation.</p>}
    {error && <p role="alert">{error}</p>}
  </details>;
});
