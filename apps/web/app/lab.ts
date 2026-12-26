import type { Design } from "./design";

type Sample = { quantity:string; value:number; unit:string; component?:string; molar_g_mol?:number };

export function labData(design: Design) {
  const stock = design.stocks[design.selected];
  const samples: Sample[] = [{ quantity:"density", value:stock.density_g_cm3, unit:"g/cm3" },
    { quantity:"temperature_change", value:design.delta_k, unit:"K" }];
  if (stock.cte_um_mk != null && stock.end_cte == null)
    samples.push({ quantity:"cte", value:stock.cte_um_mk, unit:"um/m/K" });
  const t = stock.thermal;
  if (t) samples.push({ quantity:"temperature", value:t.temperature_c, unit:"degC" },
    { quantity:"conductivity", value:t.conductivity_w_mk, unit:"W/m/K" },
    { quantity:"specific_heat", value:t.heat_capacity_j_kgk, unit:"J/kg/K" });
  for (const c of stock.composition ?? []) samples.push({ quantity:"mass_fraction", value:c.mass_pct,
    unit:"%", component:c.name, molar_g_mol:c.molar_g_mol });
  return { format:"mechspc.lab/1", kind:"design", source:"mechspc", stock:stock.name, samples };
}

export function labCSV(data: ReturnType<typeof labData>) {
  function cell(s: string) {
    if (/^\s*[=+@-]|[\r\n\t]/.test(s)) throw Error("Unsafe spreadsheet label. Use lab JSON.");
    return '"' + s.replaceAll('"','""') + '"';
  }
  return ["kind,source,stock,quantity,value,unit,component,molar_g_mol",
    ...data.samples.map(s => [data.kind,data.source,cell(data.stock),s.quantity,s.value,s.unit,
      cell(s.component ?? ""),s.molar_g_mol ?? ""].join(","))].join("\r\n");
}
