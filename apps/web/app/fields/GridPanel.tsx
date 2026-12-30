import { memo, useMemo, useState } from "react";
import { sha256 } from "../archive";
import { file, fmt } from "../studyTools";
import { checkGridReference, gridLimit, type GridReference } from "./reference";
import { parseGrid, writeGrid, type Field, type Grid } from "./vtk";
import { Surface } from "./Surface";
import "./fields.css";

type Source = { grid: Grid; sha256: string; bytes: number; text: string; initial: number };
type Link = { linked?: GridReference; onLink: (ref?: GridReference) => void };
const association = (a: Pick<Field, "association">) => a.association === "CellData" ? "Cell" : "Point";
const dimension = (a: Field) => a.components === 1 ? "scalar" : "vector";
const matches = (f: Field, link?: GridReference) =>
  f.association === link?.association && f.name === link?.name;

function FieldView({ grid, field, unit }: { grid: Grid; field: Field; unit?: string }) {
  const [component, choose] = useState(-1);
  const [angle, rotate] = useState(0);
  const [index, inspect] = useState(0);
  const { values, low, high } = useMemo(() => {
    const { values: raw, components } = field;
    const values = components === 1 ? raw : Array.from({ length: raw.length / 3 }, (_, i) =>
      component === -1 ? Math.hypot(raw[3*i], raw[3*i+1], raw[3*i+2]) : raw[3*i+component]);
    let low = 0, high = 0;
    values.forEach((v, i) => {
      if (v < values[low]) low = i;
      if (v > values[high]) high = i;
    });
    return { values, low, high };
  }, [field, component]);
  const points = field.association === "PointData";
  const triple = (data: number[]) => data.slice(3*index, 3*index+3).map(fmt).join(", ");
  const item = association(field) + " " + index;
  const display = fmt(values[index]) + (unit ? " " + unit : "");
  return <div className="grid-preview">
    <figure>
      <Surface grid={grid} points={points} values={values} angle={angle} min={values[low]} max={values[high]}
        selected={index} inspect={inspect} />
      <figcaption>
        <span>{fmt(values[low])}</span>
        <span className="grid-scale" data-constant={values[low] === values[high]} />
        <span>{fmt(values[high])} {unit}</span>
      </figcaption>
    </figure>
    <div className="grid-readout">
      <div className="dev-actions">
        <button type="button" onClick={() => rotate(a => a - 30)}>Rotate left</button>
        <button type="button" onClick={() => rotate(a => a + 30)}>Rotate right</button>
      </div>
      {field.components === 3 && <label>Vector component
        <select value={component} onChange={e => choose(Number(e.target.value))}>
          <option value="-1">Magnitude</option>
          {["X", "Y", "Z"].map((axis, i) => <option key={axis} value={i}>{axis}</option>)}
        </select>
      </label>}
      <div className="trace-inspector">
        <strong title={String(values[index])}>{item} · {display}</strong>
        {field.components === 3 && <div>XYZ vector · ({triple(field.values)})</div>}
        <div>{points ? "XYZ position · (" + triple(grid.points.values) + ")" :
          "Point IDs · " + grid.cells[index].join(", ")}</div>
        {values.length > 1 && <>
          <input aria-label="Field tuple" aria-valuetext={item + " · " + display} type="range"
            min={0} max={values.length-1} value={index} onChange={e => inspect(Number(e.target.value))}/>
          <div className="dev-actions">
            <button type="button" onClick={() => inspect(low)}>Field minimum</button>
            <button type="button" onClick={() => inspect(high)}>Field maximum</button>
          </div>
        </>}
      </div>
      <small>Select a {points ? "point" : "cell"} on the surface or use the slider to inspect interior values.</small>
    </div>
  </div>;
}

function GridStudy({ opened, linked, onLink }: Link & { opened: Source }) {
  const { grid } = opened;
  const [index, choose] = useState(opened.initial);
  const [editing, edit] = useState(false);
  const [error, warn] = useState("");
  const current = grid.fields[index];
  const unit = matches(current, linked) ? linked?.unit : undefined;
  const time = grid.stamp?.values[0] ?? null;
  const region = grid.region || linked?.region;
  return <>
    <div className="grid-heading">
      <div>
        <strong>{grid.points.values.length / 3} points · {grid.cells.length} cells · {grid.fields.length} arrays</strong>
        <p>{region || "Region unspecified"} · {time === null ? "No time stamp" : "Time " + fmt(time) + " " + (linked?.timeUnit ?? "")} · SHA-256 {opened.sha256.slice(0, 12)}…</p>
      </div>
      <label>Field array
        <select value={index} onChange={e => { choose(Number(e.target.value)); warn(""); }}>
          {grid.fields.map((a, i) => <option key={i} value={i}>
            {association(a)} · {a.name} · {dimension(a)} ({a.type})
          </option>)}
        </select>
      </label>
    </div>
    <FieldView key={index} grid={grid} field={current} unit={unit} />
    <p>Bounds {linked?.lengthUnit} · {grid.bounds.map(([a,b], i) =>
      "XYZ"[i] + " " + fmt(a) + " to " + fmt(b)).join(" · ")}</p>
    {!unit && <p>Values are in source units. {linked ? "This selection is a preview. Edit the grid link to save it." : "Check the case before assigning units or using these values."}</p>}
    <div className="dev-actions">
      <button type="button" onClick={() => {
        try {
          file("fields.vtu", writeGrid(grid), "application/xml");
          warn("");
        } catch (e) { warn(e instanceof Error ? e.message : "Could not write the grid."); }
      }}>Export for ParaView</button>
      <button type="button" onClick={() => file("original.vtu", opened.text, "application/xml")}>Export original grid</button>
      <button type="button" onClick={() => edit(!editing)} aria-expanded={editing}>
        {editing ? "Cancel link edit" : linked ? "Edit grid link" : "Link grid to project"}
      </button>
    </div>
    {editing && <form className="grid-form" onSubmit={e => {
      e.preventDefault();
      const form = new FormData(e.currentTarget);
      const value = (key: string) => String(form.get(key) || "").trim();
      try {
        onLink(checkGridReference({
          format: "vtk.vtu/1", sha256: opened.sha256, bytes: opened.bytes, producer: value("producer"),
          region: grid.region || value("region"), lengthUnit: value("length") as GridReference["lengthUnit"],
          time, timeUnit: time === null ? null : value("time") as GridReference["timeUnit"],
          association: current.association, name: current.name, unit: value("unit"),
        }));
        edit(false);
        warn("");
      } catch (e) { warn(e instanceof Error ? e.message : "Check the grid details."); }
    }}>
      <p>Link the exact original file. Keep a separate copy. Only the checksum, size and field details are saved.</p>
      <div className="instrument-controls">
        <label>Grid producer and version<input name="producer" required maxLength={80} defaultValue={linked?.producer} /></label>
        <label>Grid region<input name="region" required maxLength={80} defaultValue={region} readOnly={!!grid.region} /></label>
        <label>Grid coordinate unit<select name="length" required defaultValue={linked?.lengthUnit ?? ""}>
          <option value="">Choose unit</option><option>m</option><option>mm</option><option>cm</option>
        </select></label>
        {time !== null && <label>Grid time unit<select name="time" required defaultValue={linked?.timeUnit ?? ""}>
          <option value="">Choose unit</option><option>s</option><option>ms</option>
        </select></label>}
        <label key={index}>Unit of {association(current).toLowerCase()} {current.name}
          <input name="unit" required defaultValue={unit} maxLength={80} placeholder="e.g. K or m/s" />
        </label>
      </div>
      <label className="grid-confirm"><input key={index} type="checkbox" required />I checked that the mesh is stationary and confirmed the units.</label>
      <button type="submit">Save grid link</button>
    </form>}
    {error && <p role="alert">{error}</p>}
  </>;
}

export const GridPanel = memo(function GridPanel({ linked, onLink, running }: Link & {running: boolean}) {
  const [opened, load] = useState<Source>();
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  async function read(input: File) {
    lock(true);
    warn("");
    try {
      if (!/\.vtu$/i.test(input.name) || input.size > gridLimit)
        throw Error("Select a .vtu grid up to 8 MB.");
      const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await input.arrayBuffer());
      const digest = await sha256(text);
      if (linked && (digest !== linked.sha256 || input.size !== linked.bytes))
        throw Error("Grid checksum mismatch. Choose the original file or detach the link to inspect a different grid.");
      const grid = parseGrid(text);
      const initial = linked ? grid.fields.findIndex(f => matches(f, linked)) : 0;
      if (initial < 0 || (linked && ((grid.region && linked.region !== grid.region) ||
        linked.time !== (grid.stamp?.values[0] ?? null))))
        throw Error("The linked field, region or time does not match this grid.");
      load({ text, sha256: digest, grid, initial, bytes: input.size });
    } catch (e) {
      warn(e instanceof TypeError ? "Expected UTF-8 XML." : e instanceof Error ? e.message : "Could not open grid.");
    } finally { lock(false); }
  }
  return <details className="field-study" open={!!linked}>
    <summary>VTK and ParaView fields{linked && (opened ? " · verified file" : " · file needed")}</summary>
    <p>Inspect a single stationary .vtu grid with inline ASCII arrays. A single time step cannot establish mesh motion.</p>
    <fieldset disabled={busy || running}>
      {linked && <div className="grid-link">
        <div><strong>{linked.producer} · {linked.region} · {association(linked)} {linked.name} ({linked.unit})</strong>
          <p>{opened ? "Original grid matched." : "Select the original grid to verify it."} SHA-256 {linked.sha256.slice(0, 12)}…</p></div>
        <button type="button" onClick={() => { onLink(undefined); warn(""); }}>Detach grid link</button>
      </div>}
      <label>VTK grid · up to 8 MB
        <input type="file" accept=".vtu" onChange={e => {
          const input = e.target.files?.[0];
          e.target.value = "";
          if (input) void read(input);
        }} />
      </label>
      {error && <p role="alert">{error}</p>}
      {opened && <GridStudy key={opened.sha256} opened={opened} linked={linked} onLink={onLink} />}
    </fieldset>
    {running && <p>Stop acquisition to open or edit a grid.</p>}
  </details>;
});
