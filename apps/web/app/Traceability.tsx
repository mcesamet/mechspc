import { useState } from "react";
import type { Stock, Row } from "./design";

type Provenance = NonNullable<Stock["provenance"]>;
const properties = ["identity", "density", "expansion", "thermal", "optics", "composition"];

export function traceData(form: FormData) {
  const text = (key: string, i: number) => String(form.getAll(key)[i] ?? "").trim();
  const number = (key: string, i: number) => text(key, i) ? Number(text(key, i)) : null;
  return {
    processes: form.getAll("operation").map((_, i) => ({
      operation: text("operation", i), facility: text("facility", i),
      performed: text("performed", i), record: text("process_record", i),
      temperature_c: number("treatment_c", i), duration_min: number("treatment_min", i),
    })),
    certificates: form.getAll("cert_number").map((_, i) => ({
      number: text("cert_number", i), issuer: text("issuer", i),
      issued: text("issued", i), lot: text("cert_lot", i),
      property: text("cert_property", i), reference: text("cert_reference", i),
      sha256: text("cert_digest", i).toLowerCase() || null,
    })),
  };
}

export function TraceFields({ source }: { source?: Provenance | null }) {
  const [steps, change] = useState(source?.processes?.map((_, i) => i) ?? []);
  const [certs, update] = useState(source?.certificates?.map((_, i) => i) ?? []);
  const [next, advance] = useState(32);
  return <div className="material-tools">
    <h3>Manufacturing history</h3>
    <p>Use the supplier lot above. Enter operations in date order. For heat treatments enter both temperature and duration.</p>
    {steps.map((id, i) => {
      const s = source?.processes?.[id];
      return <fieldset className="trace-record" key={id}>
        <legend>Step {i + 1}</legend>
        <label>Operation<input required name="operation" maxLength={80} defaultValue={s?.operation} /></label>
        <label>Process date<input required type="date" name="performed" defaultValue={s?.performed} /></label>
        <label>Facility<input required name="facility" maxLength={80} defaultValue={s?.facility} /></label>
        <label>Process record<input required name="process_record" maxLength={80} defaultValue={s?.record} /></label>
        <label>Treatment temperature (°C)<input type="number" min="-273.15" step="any" name="treatment_c" defaultValue={s?.temperature_c ?? ""} /></label>
        <label>Duration (min)<input type="number" min="0" step="any" name="treatment_min" defaultValue={s?.duration_min ?? ""} /></label>
        <button type="button" onClick={() => change(steps.filter(k => k !== id))}>Remove step {i+1}</button>
      </fieldset>;
    })}
    <button type="button" disabled={steps.length >= 32} onClick={() => { change([...steps, next]); advance(next+1); }}>Add process step</button>
    <h3>Certificates</h3>
    <p>Reference a document you retain. Its contents and issuer are not verified here.</p>
    {certs.map((id, i) => {
      const c = source?.certificates?.[id];
      return <fieldset className="trace-record" key={id}>
        <legend>Certificate {i+1}</legend>
        <label>Certificate number<input required name="cert_number" maxLength={80} defaultValue={c?.number} /></label>
        <label>Issuer<input required name="issuer" maxLength={80} defaultValue={c?.issuer} /></label>
        <label>Issue date<input type="date" required name="issued" defaultValue={c?.issued} /></label>
        <label>Lot on certificate<input required name="cert_lot" maxLength={80} defaultValue={c?.lot} /></label>
        <label>Property<select name="cert_property" defaultValue={c?.property}>
          {properties.map(k => <option key={k}>{k}</option>)}
        </select></label>
        <label>Document reference<input required name="cert_reference" maxLength={300} defaultValue={c?.reference} /></label>
        <label>SHA-256 (optional)<input name="cert_digest" pattern="[0-9a-fA-F]{64}" maxLength={64} defaultValue={c?.sha256 ?? ""} /></label>
        <button type="button" onClick={() => update(certs.filter(k => k !== id))}>Remove certificate {i+1}</button>
      </fieldset>;
    })}
    <button type="button" disabled={certs.length >= 32} onClick={() => { update([...certs, next]); advance(next+1); }}>Add certificate</button>
  </div>;
}

export function TraceSummary({ stock, row }: { stock: Stock; row?: Row }) {
  const p = stock.provenance;
  return <section className="trace-record">
    <h3>Property evidence</h3>
    {Object.entries(row?.evidence_profile ?? {}).map(([name, evidence]) =>
      <p key={name}><strong>{name}</strong> · {evidence.basis}
        {evidence.certificates.length > 0 && " · " + evidence.certificates.join(", ")}</p>)}
    <small>Evidence describes documentation. Check measurement conditions and document authenticity separately.</small>
    {p?.processes?.map((s, i) => <p key={i}>
      <strong>{s.performed} · {s.operation}</strong><br />{s.facility} · {s.record}
      {s.temperature_c != null && " · " + s.temperature_c + " °C for " + s.duration_min + " min"}
    </p>)}
    {p?.certificates?.map((c, i) => <p key={i}>
      <strong>{c.number} · {c.property}</strong><br />{c.issuer} · {c.issued} · Lot {c.lot}<br />
      {c.reference}{c.sha256 && <><br />SHA-256 · {c.sha256}</>}
    </p>)}
  </section>;
}
