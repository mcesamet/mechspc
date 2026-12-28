import type { Curve, CurveResult } from "./Temperature";
export type Component = { name: string; mass_pct: number; molar_g_mol: number };
export type Measurement = {
  citation: string;
  method: string;
  conditions: string;
  license: string;
  direction: string | null;
  standard_uncertainty: number | null;
};
type Band = { name: string; low: number; high: number };
export type Pack = {
  bar_length_mm: number;
  bar_outer_mm: number;
  bar_inner_mm: number;
  trim_mm: number;
  kerf_mm: number;
  minimum_packs: number;
  shipping_usd: number;
  setup_usd: number;
  machining_usd: number;
};
export type MaterialIdentity = { kind:"polymer"|"chemical"; key:string; formula?:string|null };
export type PolymerEvidence = {
  family:string; grade:string; basis:"measurement"|"datasheet"|"model";
  reference:string; method:string; conditions:string; lower_c:number; upper_c:number;
  min_rh_pct:number; max_rh_pct:number; tg_c:number; tg_uncertainty_k:number; degradation_c?:number|null;
};
export type Reading = {
  quantity:"density"|"cte"; value:number; unit:string; uncertainty?:number|null;
  source:string; revision:string; issued?:string|null; method:string; conditions:string; license:string;
};
export type Stock = {
  readings?: Reading[];
  selections?: {quantity:string; index:number; rationale:string; snapshot:string}[];
  identity?: MaterialIdentity | null;
  polymer?: PolymerEvidence | null;
  pack?: Pack | null;
  curve?: Curve | null;
  library_origin?: { id: string; version: number } | null;
  specification?: {
    basis: "mass" | "atomic";
    bands: Band[];
    balance: string | null;
  } | null;
  thermal?: {
    conductivity_w_mk: number;
    heat_capacity_j_kgk: number;
    temperature_c: number;
    reference: string;
    glass?: string;
    basis?: "datasheet" | "measurement" | "simulation" | "model" | "design" | "example";
  } | null;
  review?: {
    event_id?: string;
    author: string;
    reviewer: string;
    decision: "accepted" | "disputed";
    notes: string;
    recorded: string;
    snapshot: string;
  } | null;
  provenance?: {
    processes?: { performed: string; operation: string; facility: string; record: string;
      temperature_c: number | null; duration_min: number | null }[];
    certificates?: { number: string; issuer: string; issued: string; lot: string;
      property: string; reference: string; sha256: string | null }[];
    density?: Measurement | null;
    expansion?: Measurement | null;
    grade: string;
    condition: string;
    reference: string;
    supplier: string | null;
    lot: string | null;
    quote_valid_until?: string | null;
    quote_date: string | null;
  } | null;
  min_c?: number | null;
  max_c?: number | null;
  end_cte?: number | null;
  optics?: { vendor: string; n_f: number; n_d: number; n_c: number } | null;
  name: string;
  density_g_cm3: number;
  cte_um_mk: number | null;
  price_usd: number | null;
  source: string;
  composition: Component[];
};
export const example = {
  purchase_date: null as string | null,
  require_review: false,
  name: "Camera spacer",
  start_c: 20,
  shape: "spacer" as "spacer" | "window",
  outer_mm: 30,
  inner_mm: 24,
  length_mm: 20,
  delta_k: 40,
  mass_limit_g: 16,
  movement_limit_um: 25,
  budget_usd: 50,
  shared_usd: 24,
  selected: 0,
  stocks: [
    ["Aluminum alloy", 2.7, 23, 12],
    ["Polymer", 1.18, 70, 5],
    ["Steel", 7.9, 17, 9],
  ].map(
    ([name, density_g_cm3, cte_um_mk, price_usd]) =>
      ({
        name,
        density_g_cm3,
        cte_um_mk,
        price_usd,
        source: "Illustrative stock · Camera reference case",
        composition: [],
      }) as Stock,
  ),
};
export type Design = typeof example & {
  camera?: {f_number:number; tolerance_mm:number; additional:{glass:string;thickness_mm:number;tolerance_mm:number}[]} | null;
  bench?: {stock:string;binding:string;target:"movement_um"|"focus_d_um";instrument:string;calibration:string;
    zero_um:number;scale:number;calibration_u_um:number;readings_um:number[]} | null;
  humidity_pct?: number | null;
  quantity?: number;
  last_lab_import?: string | null;
  source_link?: { application: string; document: string; revision?: string | null; sha256?: string | null } | null;
};
export type Row = {
  binding?:string;
  stack?: {spread_um:number;lines:{wavelength_nm:number;paraxial_um:number;marginal_um:number;tolerance_um:number;airy_diameter_um:number}[]} | null;
  bench?: {status:"stale"|"prediction unavailable"} | {status:"compared";observed_um:number;predicted_um:number;residual_um:number;instrument_u_um:number} | null;
  source_comparison?: {quantity:string;flags:string[];resolved:boolean;snapshot:string;
    values:{index:number;value:number;uncertainty:number|null}[]}[];
  identity_report?: { key:string; name:string; formula:string|null; grade?:string; tg_margin_k?:number } | null;
  curve_result?: CurveResult | null;
  peak_um: number | null;
  evidence_profile?: Record<string, {basis: string; certificates: string[]}>;
  review_authenticated?: boolean;
  review_status?: "accepted" | "unreviewed" | "disputed" | "stale";
  composition_bounds?: Band[];
  diffusivity_m2_s?: number | null;
  optical?: {
    shifts_um: number[];
    spread_um: number;
    reflectance_pct: number;
    abbe: number;
  } | null;
  mean_cte?: number | null;
  drift_issue?: string | null;
  mass_u_g?: number | null;
  movement_u_um?: number | null;
  mass_g: number;
  movement_um: number | null;
  procurement?: { issue: string } | {
    parts_per_pack: number; opened_packs: number; purchased_packs: number;
    unopened_packs: number; usable_per_pack_mm: number; cut_loss_mm: number;
    remnant_mm: number; utilization_pct: number; material_usd?: number;
    machining_total_usd?: number; unit_usd?: number;
  } | null;
  quote_status?: string;
  cost_usd: number | null;
  exceeded: string[];
  missing: string[];
  atomic_pct: Record<string, number>;
};
export type Result = {
  volume_mm3: number;
  rows: Row[];
  solver: string;
  equation_register?: { revision: string };
};
export type Revision = {
  verification?: { status: "agree" | "partial" | "mismatch" | "unavailable" };
  id: string;
  created: string;
  design: Design;
  result: Result;
};
export async function request(
  path: string,
  design?: object,
  signal?: AbortSignal,
) {
  const res = await fetch("/api/" + path, {
    cache: "no-store",
    signal,
    ...(design
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(design),
        }
      : {}),
  });
  if (!res.ok) {
    const error = await res.json().catch(() => null);
    if (res.status === 409) throw Error("Equation revision conflict");
    const issue = error?.detail?.[0];
    throw Error(
      issue?.msg?.replace("Value error, ", "") ||
        "Calculation service unavailable",
    );
  }
  return res.json();
}
