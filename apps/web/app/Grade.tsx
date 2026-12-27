import { useState } from "react";
import { post, fmt, type Audit, type Context } from "./studyTools";
import type { PolymerEvidence, MaterialIdentity } from "./design";

const bounds = {
  lower_c: "Lower evidence limit (°C)", upper_c: "Upper evidence limit (°C)",
  min_rh_pct: "Minimum RH (%)", max_rh_pct: "Maximum RH (%)",
  tg_c: "Glass transition (°C)", tg_uncertainty_k: "Tg uncertainty (K)",
  degradation_c: "Degradation onset (°C), optional",
};

export function Grade({design, apply}: Context) {
  const stock = design.stocks[design.selected];
  const prior = stock.polymer;
  const [kind, choose] = useState(stock.identity?.kind ?? "");
  const [attach, enable] = useState(!!prior);
  const [preview, show] = useState<Audit>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");
  const row = preview?.result.rows[design.selected];
  const report = row?.identity_report;

  async function inspect(form: FormData) {
    const text = (key:string) => String(form.get(key) ?? "").trim();
    const identity = kind ? {
      kind: kind as MaterialIdentity["kind"], key:text("key"), formula:text("formula") || null,
    } : undefined;
    const polymer: PolymerEvidence | undefined = kind === "polymer" && attach ? {
      family: text("key"), grade:text("grade"), method:text("method"), conditions:text("conditions"),
      reference:text("reference"), basis:text("basis") as PolymerEvidence["basis"],
      lower_c:Number(text("lower_c")), upper_c:Number(text("upper_c")),
      min_rh_pct:Number(text("min_rh_pct")), max_rh_pct:Number(text("max_rh_pct")),
      tg_c:Number(text("tg_c")), tg_uncertainty_k:Number(text("tg_uncertainty_k")),
      degradation_c:text("degradation_c") ? Number(text("degradation_c")) : null,
    } : undefined;
    if (polymer && prior && (polymer.family !== prior.family || polymer.grade !== prior.grade)) {
      warn("Use a separate stock for another grade or detach the existing evidence before relinking.");
      return;
    }
    if (polymer && prior?.basis === "model" && polymer.basis !== "model" && polymer.reference === prior.reference) {
      warn("Replace the model label with the original source reference after checking the extraction.");
      return;
    }
    const next = { ...design, humidity_pct:text("humidity") ? Number(text("humidity")) : null,
      stocks: design.stocks.map((s,i) => i === design.selected ? {...s, identity, polymer} : s) };
    lock(true);
    try { show(await post<Audit>("inspect", next)); }
    catch (e) { warn(String(e)); }
    finally { lock(false); }
  }

  return <div className="material-tools exchange">
    <h3>{stock.name}</h3>
    <p>Use the exact code from Material library → Browse chemical references. A family or formula alone cannot establish grade properties. Check retained measurements before applying.</p>
    <form onChange={() => { show(undefined); warn(""); }} onSubmit={e => {
      e.preventDefault(); void inspect(new FormData(e.currentTarget));
    }}>
      <fieldset className="order-inputs" disabled={busy}>
        <label>Operating relative humidity (%) · entire design
          <input type="number" min="0" max="100" step="any" name="humidity" defaultValue={design.humidity_pct ?? ""}/>
        </label>
        <label>Catalog link<select value={kind} onChange={e => choose(e.target.value)}>
          <option value="">No link</option><option value="polymer">Polymer family</option>
          <option value="chemical">Chemical</option>
        </select></label>
        {kind && <div key={kind} className="order-grid">
          <label>{kind === "polymer" ? "Family code" : "CAS number"}
            <input name="key" maxLength={80} required defaultValue={stock.identity?.kind === kind ? stock.identity.key : ""}/>
          </label>
          <label>Catalog formula (optional)<input name="formula" maxLength={80}
            defaultValue={stock.identity?.kind === kind ? stock.identity.formula ?? "" : ""}/></label>
        </div>}
        {kind === "polymer" && <>
          <label className="trace-toggle"><input type="checkbox" checked={attach}
            onChange={e => enable(e.target.checked)}/>Attach grade evidence</label>
          {attach && <>
            <p>Use one grade and one set of test conditions. Leave the profile unattached if required bounds or uncertainty are unknown.</p>
            <label>Evidence basis<select name="basis" required defaultValue={prior?.basis ?? ""}>
              <option value="">Choose source</option><option value="measurement">Measurement</option>
              <option value="datasheet">Datasheet</option><option value="model">Unverified model extraction</option>
            </select></label>
            {prior?.basis === "model" && <p>Verify every field against the original and replace the citation before changing the evidence basis.</p>}
            <div className="order-grid">
              {(["grade","reference","method","conditions"] as const).map(k =>
                <label key={k}>{{ grade:"Grade", reference:"Source reference", method:"Test method", conditions:"Test conditions" }[k]}
                  <input name={k} required maxLength={80} defaultValue={prior?.[k] ?? (k === "grade" ? stock.provenance?.grade : "")}/>
                </label>)}
              {(Object.keys(bounds) as (keyof typeof bounds)[]).map(k =>
                <label key={k}>{bounds[k]}<input name={k} type="number" step="any" required={k !== "degradation_c"}
                  defaultValue={prior?.[k] ?? ""}/></label>)}
            </div>
          </>}
        </>}
        {prior && !(kind === "polymer" && attach) && <p>Applying removes the attached grade evidence.</p>}
        <button type="submit">Preview identity</button>
      </fieldset>
    </form>
    {error && <p role="alert">{error}</p>}
    {preview && row && <section className="trace-record">
      <strong>{report ? [report.name, report.key, report.formula, report.grade].filter(Boolean).join(" · ") : "No catalog link"}</strong>
      {report?.tg_margin_k != null && <p>Tg margin · {fmt(report.tg_margin_k)} K · transition minus uncertainty and hottest temperature</p>}
      <p>{[...row.missing,...row.exceeded].join(" · ") || "Within entered limits"}</p>
      <button onClick={() => apply(preview.design)}>Apply identity to draft</button>
    </section>}
  </div>;
}
