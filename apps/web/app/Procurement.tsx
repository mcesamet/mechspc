import { useState } from "react";
import type { Design, Pack, Row, Stock } from "./design";
import { post, fmt, type Audit, type Context } from "./studyTools";

const fields = {
  bar_length_mm: "Bar length (mm)",
  bar_outer_mm: "Stock diameter (mm)",
  bar_inner_mm: "Stock bore (mm)",
  trim_mm: "Total trim per opened pack (mm)",
  kerf_mm: "Cut allowance per part (mm)",
  minimum_packs: "Minimum packs",
  shipping_usd: "Shipping per order ($)",
  setup_usd: "Setup per order ($)",
  machining_usd: "Machining per part ($)",
} satisfies Record<keyof Pack, string>;

const keys = Object.keys(fields) as (keyof Pack)[];
const usd = (value: number) => value.toLocaleString("en-US", {
  style: "currency", currency: "USD", maximumFractionDigits: 6,
});

function Offer({ stock, row, shared }: { stock: Stock; row: Row; shared: number }) {
  const plan = row.procurement;
  const pack = stock.pack;
  return <section className="trace-record">
    <strong>{stock.name} · {row.cost_usd == null ? "Cost unknown" : usd(row.cost_usd)}</strong>
    <p>{stock.provenance?.supplier ?? stock.source} · {row.quote_status}</p>
    {pack && plan && !("issue" in plan) && <>
      <p>{plan.parts_per_pack} parts per pack · {plan.purchased_packs} purchased · {plan.unopened_packs} unopened</p>
      <p>{fmt(plan.usable_per_pack_mm)} mm usable per pack · {fmt(plan.cut_loss_mm)} mm lost to cuts and trim · {fmt(plan.remnant_mm)} mm left in opened packs</p>
      <p>Finished volume · {fmt(plan.utilization_pct)}% of purchased stock</p>
      {plan.unit_usd != null && <p>Stock {usd(plan.material_usd!)} + machining {usd(plan.machining_total_usd!)} + shipping {usd(pack.shipping_usd)} + setup {usd(pack.setup_usd)} + shared {usd(shared)} · <strong>{usd(plan.unit_usd)} per part</strong></p>}
    </>}
    {!plan && <p>Single pack estimate without yield or order charges.</p>}
    {!!row.missing.length && <p>Check · {row.missing.join(", ")}</p>}
    {!!row.exceeded.length && <p>Over limit · {row.exceeded.join(", ")}</p>}
  </section>;
}

export function Procurement({ design, apply }: Context) {
  const [index, select] = useState(design.selected);
  const stock = design.stocks[index];
  const [enabled, enable] = useState(!!stock.pack);
  const [preview, show] = useState<Audit>();
  const [busy, lock] = useState(false);
  const [error, warn] = useState("");

  async function check(form: FormData) {
    const pack = enabled ? Object.fromEntries(keys.map(k => [k, Number(form.get(k))])) as Pack : undefined;
    const next: Design = {
      ...design, quantity: Number(form.get("quantity")), selected: index,
      stocks: design.stocks.map((s,i) => i !== index ? s : {
        ...s, pack, price_usd: form.get("price") ? Number(form.get("price")) : null,
      }),
    };
    lock(true);
    try { show(await post<Audit>("inspect", next)); }
    catch (e) { warn(String(e)); }
    finally { lock(false); }
  }

  return <div className="material-tools exchange">
    <p>Compare independent orders for {design.length_mm} mm parts. The budget covers the batch. Mass and drift limits apply to each part.</p>
    <form onChange={() => { show(undefined); warn(""); }} onSubmit={e => {
      e.preventDefault();
      void check(new FormData(e.currentTarget));
    }}>
      <fieldset disabled={busy} className="order-inputs">
        <label>Batch quantity<input name="quantity" type="number" min="1" max="1000000" required defaultValue={design.quantity ?? 1}/></label>
        <label>Offer to edit<select value={index} onChange={e => {
          const next = Number(e.target.value);
          select(next); enable(!!design.stocks[next].pack);
        }}>{design.stocks.map((s,i) => <option key={i} value={i}>{s.name}</option>)}</select></label>
        <p>Changing offers discards pending edits to the previous offer. Applying selects the edited stock. Changed terms require fresh review.</p>
        <div key={index}>
          <label>Pack price ($)<input type="number" name="price" min="0" max="10000000" step="any" defaultValue={stock.price_usd ?? ""}/></label>
          <label className="trace-toggle"><input type="checkbox" checked={enabled} onChange={e => enable(e.target.checked)}/>Use pack terms</label>
          {enabled ? <>
            <p>One round bar or tube per pack. Enter zero for a solid bore or a waived charge. Include facing and saw loss in the cut allowance.</p>
            <div className="order-grid">{keys.map(k => <label key={k}>{fields[k]}
              <input type="number" required name={k} defaultValue={stock.pack?.[k] ?? ""}
                min={k === "minimum_packs" ? 1 : ["bar_length_mm","bar_outer_mm"].includes(k) ? 0.000001 : 0}
                max={k.endsWith("_usd") ? 10000000 : 1000000} step={k === "minimum_packs" ? 1 : "any"}/>
            </label>)}</div>
          </> : <p>Without pack terms only a single-part order has an estimate. Applying removes any existing pack terms for this offer.</p>}
        </div>
        <button type="submit">Preview order</button>
      </fieldset>
    </form>
    {error && <p role="alert">{error}</p>}
    {preview && <>
      <h3>Order comparison · {preview.design.quantity ?? 1} parts</h3>
      {preview.result.rows.map((row,i) => <Offer key={i} stock={preview.design.stocks[i]} row={row} shared={design.shared_usd}/>)}
      <button onClick={() => apply(preview.design)}>Apply order to draft</button>
    </>}
  </div>;
}
