import { useState, useEffect } from "react";
import { request, type Design, type Row, type Stock } from "./design";
import { post, fmt, type Audit, type Context } from "./studyTools";

export function CameraResult({row}:{row?:Row}) {
  const bench = row?.bench;
  return <>
    {row?.stack && <section className="trace-record">
      <h3>Stack · F–C spread {fmt(row.stack.spread_um)} µm</h3>
      {row.stack.lines.map(line=><p key={line.wavelength_nm}>
        <strong>{line.wavelength_nm} nm</strong> · paraxial {fmt(line.paraxial_um)} ± {fmt(line.tolerance_um)} µm
        {" "}· marginal {fmt(line.marginal_um)} µm · Airy diameter {fmt(line.airy_diameter_um)} µm
      </p>)}
    </section>}
    {bench && <section className="trace-record">
      <h3>Bench · {bench.status}</h3>
      {bench.status==="compared" && <p>
        Corrected mean {fmt(bench.observed_um)} µm · prediction {fmt(bench.predicted_um)} µm · residual {fmt(bench.residual_um)} µm
        {" "}· measurement standard uncertainty {fmt(bench.instrument_u_um)} µm
      </p>}
    </section>}
  </>;
}

export function Camera({design,apply}:Context) {
  const stock=design.stocks[design.selected];
  const optical=design.shape==="window" && !!stock.optics;
  const [catalog,list]=useState<string[]>([]);
  const [count,resize]=useState(design.camera?.additional.length ?? 0);
  const [preview,show]=useState<Audit>();
  const [busy,lock]=useState(false);
  const [error,warn]=useState("");
  const [record,capture]=useState(false);
  useEffect(()=>{
    if (optical) request("catalog").then((items:Stock[])=>list(items.map(s=>s.name)))
      .catch(()=>warn("Glass catalog unavailable."));
  },[optical]);

  async function check(form:FormData) {
    lock(true); warn("");
    const number=(k:string)=>Number(form.get(k));
    const text=(k:string)=>String(form.get(k)??"").trim();
    try {
      const next:Design={...design};
      if (optical) next.camera={
        f_number:number("f_number"), tolerance_mm:number("tolerance"),
        additional:Array.from({length:count},(_,i)=>({
          glass:text("glass"+i), thickness_mm:number("t"+i), tolerance_mm:number("u"+i),
        })),
      };
      let result=await post<Audit>("inspect",next);
      if (record) {
        const readings=text("readings").split(/[,\n]/);
        if (readings.some(x=>!x.trim() || !Number.isFinite(Number(x)))) throw Error("Enter signed readings in µm separated by commas or new lines.");
        next.bench={stock:stock.name, binding:result.result.rows[design.selected].binding!,
          target:text("target") as "movement_um"|"focus_d_um",
          instrument:text("instrument"), calibration:text("calibration"), zero_um:number("zero"),
          scale:number("scale"), calibration_u_um:number("cal_u"), readings_um:readings.map(Number)};
        result=await post<Audit>("inspect",next);
      }
      show(result);
    } catch(e) {warn(String(e));} finally {lock(false);}
  }
  return <div className="material-tools exchange">
    <h3>{stock.name} · {design.length_mm} mm</h3>
    <form onChange={()=>{warn("");show(undefined);}} onSubmit={e=>{
      e.preventDefault(); void check(new FormData(e.currentTarget));
    }}>
      <fieldset className="order-inputs" disabled={busy}>
        {optical && <>
          <p>Primary window plus up to seven plane plates in air. Extra plates affect focus only. The mass, budget and thermal drift remain for the primary part.</p>
          <div className="order-grid">
            <label>F-number<input type="number" name="f_number" min=".5" max="256" step="any" required defaultValue={design.camera?.f_number??4}/></label>
            <label>Primary thickness tolerance (mm)<input type="number" name="tolerance" min="0" step="any" required defaultValue={design.camera?.tolerance_mm??0}/></label>
          </div>
          {Array.from({length:count},(_,i)=>{
            const plate=design.camera?.additional[i];
            return <section key={i} className="trace-record">
              <label>Additional glass {i+1}<select key={catalog.length} required name={"glass"+i} defaultValue={plate?.glass}>
                {catalog.map(g=><option key={g}>{g}</option>)}</select></label>
              <div className="order-grid">
                <label>Plate thickness (mm)<input required type="number" name={"t"+i} min=".000001" step="any" defaultValue={plate?.thickness_mm}/></label>
                <label>Plate tolerance (mm)<input required type="number" name={"u"+i} min="0" step="any" defaultValue={plate?.tolerance_mm??0}/></label>
              </div>
            </section>;
          })}
          <button type="button" disabled={!catalog.length || count>=7} onClick={()=>{show(undefined);resize(count+1);}}>Add plate</button>
          {count>0 && <button type="button" onClick={()=>{show(undefined);resize(count-1);}}>Remove last plate</button>}
        </>}
        {design.bench && <p>Stored run · {design.bench.stock} · {design.bench.instrument} · {design.bench.calibration}. Save a revision before replacing it.</p>}
        <label className="trace-toggle"><input type="checkbox" checked={record} onChange={e=>capture(e.target.checked)}/>Record bench readings</label>
        {record && <>
          <p>Use signed differences in µm from a calibrated setup. Corrected reading = (raw − zero) × scale. No automatic pass or fail.</p>
          <label>Measurement<select name="target">
            <option value="movement_um">Primary axial drift</option>
            {optical && <option value="focus_d_um">Stack d-line paraxial shift</option>}
          </select></label>
          <div className="order-grid">
            <label>Instrument<input name="instrument" required maxLength={80}/></label>
            <label>Calibration record<input name="calibration" required maxLength={80}/></label>
            <label>Zero offset (µm)<input required type="number" step="any" name="zero"/></label>
            <label>Scale factor<input required type="number" step="any" name="scale"/></label>
            <label>Calibration uncertainty (µm)<input required type="number" step="any" min="0" name="cal_u"/></label>
          </div>
          <label>Raw readings (µm)<textarea name="readings" rows={3} required maxLength={4000} placeholder="Two or more values, separated by commas"/></label>
        </>}
        <button type="submit">Preview analysis</button>
      </fieldset>
    </form>
    {error && <p role="alert">{error}</p>}
    {preview && <>
      <CameraResult row={preview.result.rows[design.selected]}/>
      <button onClick={()=>apply(preview.design)}>Apply analysis to draft</button>
    </>}
  </div>;
}
