import type { Stock, Row } from "./design";

export function Sources({stock,row,select,busy,reset}:{reset:()=>void;stock:Stock;row?:Row;select:(text:string)=>void;busy:boolean}) {
  if (!row?.source_comparison?.length) return null;
  return <details><summary>Compare sources · {stock.name}</summary>
    <p>Inspect the original conditions, rights and uncertainty. A selection changes one draft value and replaces its previous measurement citation. The other readings remain available.</p>
    {row.source_comparison.map(group=>{
      const density = group.quantity==="density";
      const unit = density ? "g/cm³" : "µm/(m·K)";
      const previous = stock.selections?.find(x=>x.quantity===group.quantity);
      return <section key={group.quantity}>
        <h3>{density?"Density":"Linear expansion"} · current {density?stock.density_g_cm3:stock.cte_um_mk ?? "unknown"} {unit}</h3>
        <p>{group.flags.join(" · ") || "No difference flagged"}</p>
        {previous && <p>{group.resolved?"Selected":"Stale"} · record {previous.index+1} · {previous.rationale}</p>}
        {group.values.map(v=>{
          const item=stock.readings![v.index];
          return <form key={v.index} className="trace-record" onSubmit={e=>{
            e.preventDefault();
            const rationale = new FormData(e.currentTarget).get("rationale");
            select(JSON.stringify({stock:stock.name,quantity:group.quantity,index:v.index,snapshot:group.snapshot,rationale}));
          }}>
            <strong>Record {v.index+1} · {v.value} {v.uncertainty == null ? "(uncertainty unknown)" : "± "+v.uncertainty} {unit}</strong>
            <p>{item.value} {item.unit} · {item.method} · {item.conditions}</p>
            <p>{item.source} · {item.revision} · {item.issued} · {item.license}</p>
            <label>Reason for selecting record {v.index+1}<input name="rationale" onChange={reset} required maxLength={300} disabled={busy}/></label>
            <button disabled={busy}>Preview record {v.index+1}</button>
          </form>;
        })}
      </section>;
    })}
  </details>;
}
