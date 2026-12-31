import { useState } from "react";
import { file } from "../studyTools";
import { inventory, summary, type Inventory } from "./inventory";

function Inspection({ data }: { data: Inventory }) {
  const [selection, choose] = useState(0);
  const [point, locate] = useState<number>();
  const [comparison, set] = useState<object>();
  const [error, warn] = useState("");
  const part = data.parts[selection];
  const grid = part?.grid;
  const vectors = grid?.fields.filter(f => f.association === "PointData" && f.components === 3);
  const sample = data.samples[selection];
  return <>
    <p>{data.sources.length} files read · {data.ignored.length} files listed without reading.
      The report contains relative names. Keep original files separately.</p>
    {sample ? <>
      <label>Simulation time folder
        <select value={selection} onChange={e => choose(Number(e.target.value))}>
          {data.samples.map((s, i) => <option key={i} value={i}>{s.time}</option>)}
        </select>
      </label>
      <p>Uniform internal p = {sample.pressure} {sample.pressureUnit} [{sample.dimensions}]<br />
        U (X, Y, Z) = ({sample.velocity.join(", ")}) m/s</p>
      <p>Default region (region0). Mesh and control files checked for presence only. Pressure datum and time units are unspecified.</p>
    </> : <>
      <label>Result block
        <select value={selection} onChange={e => { choose(Number(e.target.value)); locate(undefined); set(undefined); warn(""); }}>
          {data.parts.map((p, i) => <option key={i} value={i}>
            {p.chain.map(b => b.index + " · " + b.name).join(" / ")}
          </option>)}
        </select>
      </label>
      <p>{part.path} · {grid.region ?? "Region unspecified"} · time {grid.stamp?.values[0] ?? "unspecified"} ·
        {" "}{grid.points.values.length / 3} points · {grid.cells.length} cells</p>
      <p>{grid.fields.map(f => f.association + " " + f.name + " × " + f.components).join(" · ")}</p>
      {vectors.length > 0 && grid.stamp && <form key={selection} onChange={() => { set(undefined); warn(""); }}
        onSubmit={e => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const read = (name: string) => String(form.get(name) ?? "").trim();
          const index = Number(read("point")), component = Number(read("component"));
          const field = vectors[Number(read("array"))];
          const upstream = Number(read("value"));
          const observed = field.values[index * 3 + component];
          const run = read("run");
          if (!run || !read("value") || !Number.isFinite(upstream) || Math.abs(upstream) > 1e100 ||
              (upstream === 0 && /[1-9]/.test(read("value").split(/[Ee]/)[0])) || !Number.isFinite(observed))
            return warn("Supply a run identifier, point and finite reference value.");
          set({ path: part.path, sha256: part.sha256, run, index, component: "XYZ"[component],
            xyz: grid.points.values.slice(3 * index, 3 * index + 3), coordinateUnit: read("length"),
            time: grid.stamp!.values[0], timeUnit: read("time"), field: field.name,
            displacementUnit: read("unit"), upstream, observed, difference: observed - upstream });
        }}>
        <h3>Compare a signed displacement</h3>
        <div className="instrument-controls">
          <label>Upstream run and version<input name="run" maxLength={120} required /></label>
          <label>Point vector<select name="array">{vectors.map((v, i) =>
            <option key={i} value={i}>{v.name}</option>)}</select></label>
          <label>Local point index<input name="point" type="number" min="0" step="1" required onChange={e => locate(e.target.valueAsNumber)}
            max={grid.points.values.length / 3 - 1} /></label>
          <label>Axis<select name="component">{["X", "Y", "Z"].map((x, i) =>
            <option key={x} value={i}>{x}</option>)}</select></label>
          {["length", "unit", "time"].map((key, i) => <label key={key}>
            {["Coordinate unit", "Displacement unit", "Time unit"][i]}
            <select name={key} required defaultValue=""><option value="">Choose unit</option>
              {(i === 2 ? ["s", "ms"] : ["m", "mm"]).map(u => <option key={u}>{u}</option>)}</select>
          </label>)}
          <label>Upstream displacement<input name="value" type="number" step="any" required /></label>
        </div>
        {point !== undefined && Number.isInteger(point) && point >= 0 && point < grid.points.values.length / 3 &&
          <p>Point {point} · XYZ ({grid.points.values.slice(3*point, 3*point+3).join(", ")}) in source coordinates</p>}
        <label><input type="checkbox" required /> I checked the displacement field, point location, frame, time and units against this run.</label>
        <button>Compare displacement</button>
        {error && <p role="alert">{error}</p>}
        {comparison && <><p>Difference = file minus upstream. No acceptance threshold applied.</p>
          <pre>{JSON.stringify(comparison, null, 2)}</pre></>}
      </form>}
    </>}
    <button type="button" onClick={() => file("result-inventory.json",
      JSON.stringify({ ...summary(data), comparison }, null, 2), "application/json")}>Download result inventory</button>
  </>;
}

export function ResultFolder({ running }: { running: boolean }) {
  const [data, load] = useState<Inventory>();
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  return <details className="result-folder">
    <summary>Simulation result folder</summary>
    <p>Choose a dedicated folder containing one .vtm with stationary ASCII grids or an empty .foam marker
      with simple uniform fields. Local inspection only. No project files are changed.</p>
    <fieldset disabled={busy || running}>
      <label>Result folder · 32 MB maximum
        <input type="file" {...{ webkitdirectory: "" }} onChange={async e => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (!files.length) return;
          load(undefined);
          lock(true);
          warn("");
          try { load(await inventory(files)); }
          catch (err) { warn(err instanceof Error ? err.message : "Could not inspect this folder."); }
          finally { lock(false); }
        }} />
      </label>
      {busy && <p>Checking files…</p>}
      {error && <p role="alert">{error}</p>}
      {data && <Inspection data={data} />}
    </fieldset>
  </details>;
}
