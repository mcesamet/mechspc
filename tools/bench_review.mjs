// A review is a numerical diagnostic. It cannot approve a sensor, model or release.
import { isDeepStrictEqual } from "node:util";
import { parseProject, sha256 } from "../apps/web/app/archive.ts";
import { compareBoundSeries } from "./compare_event.mjs";

const identity = "model_revision probe_sha256 device channel region probe segment frame xyz_m conditions reference trigger max_radius_us".split(" ");
const budgets = "ambient_tolerance_K speed_tolerance_rpm torque_tolerance_Nm max_offset_m gradient_K_m rate_K_s lag_bound_s model_bound_K".split(" ");
const positive = "uncertainty_multiplier bias_limit_K peak_limit_K".split(" ");
const within = (x, lo, hi) => Number.isFinite(x) && x >= lo && x <= hi;
const xyz = a => Array.isArray(a) && a.length === 3 && a.every(x => within(x, -1e6, 1e6));
const label = s => typeof s === "string" && s.length > 0 && s.length <= 160 && s === s.trim() && !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(s);
const keys = (obj, names) => isDeepStrictEqual(Object.keys(obj).sort(), names.split(" ").sort());
const operating = x => within(x.ambient_K, 0, 1e6) && within(x.speed_rpm, -1e9, 1e9) && within(x.torque_Nm, -1e9, 1e9);

export function parsePlan(text) {
  const p = parseProject(text);
  if (!keys(p, "format origin case_id count duration_us ambient_K speed_rpm torque_Nm " +
      [...identity, ...budgets, ...positive].join(" ")) ||
      p.format !== "mechspc.bench-plan/1" || !["simulated", "serial", "gateway"].includes(p.origin) ||
      ![p.case_id, p.device, p.channel, p.frame, p.region, p.model_revision, p.conditions, p.trigger, p.reference].every(label) ||
      typeof p.probe_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(p.probe_sha256) ||
      ![p.probe, p.segment, p.count, p.duration_us, p.max_radius_us].every(x => Number.isSafeInteger(x) && x >= 0) ||
      p.count < 2 || p.count > 5000 || !p.duration_us || !xyz(p.xyz_m) || !operating(p) ||
      budgets.some(k => !within(p[k], 0, 1e9)) || positive.some(k => !within(p[k], 1e-12, 1e6)) ||
      !within(p.uncertainty_multiplier, 1, 100)) throw Error("Invalid bench plan");
  return p;
}

function summarize(rows, p, distance) {
  const mean = xs => xs.reduce((a, b) => a + b, 0) / xs.length;
  const residuals = rows.map(r => r.residual_K);
  const bias_K = mean(residuals);
  const guard = rows.map(r => p.uncertainty_multiplier * r.measurement_u_K +
    p.model_bound_K + p.gradient_K_m * distance + p.rate_K_s * (r.radius_us * 1e-6 + p.lag_bound_s));
  const magnitudes = residuals.map(Math.abs);
  const bias = [Math.max(0, Math.abs(bias_K) - mean(guard)), Math.abs(bias_K) + mean(guard)];
  const peak = [Math.max(0, ...magnitudes.map((v, i) => v - guard[i])),
    Math.max(...magnitudes.map((v, i) => v + guard[i]))];
  const outcome = bias[1] <= p.bias_limit_K && peak[1] <= p.peak_limit_K ? "inside" :
    bias[0] > p.bias_limit_K || peak[0] > p.peak_limit_K ? "outside" : "inconclusive";
  return { bias_K, peak_K: Math.max(...magnitudes), rms_K: Math.sqrt(mean(residuals.map(r => r*r))),
    guard_K: guard, absolute_bias_interval_K: bias, peak_interval_K: peak, outcome };
}

export async function assess(planText, expected, observationText, envelope, bindingText, document) {
  const p = parsePlan(planText), hash = await sha256(planText);
  if (hash !== expected) throw Error("The predeclared plan changed");
  const o = parseProject(observationText);
  if (!keys(o, "format case_id project_sha256 frame xyz_m ambient_K speed_rpm torque_Nm converged setup_record solver_record") ||
      o.format !== "mechspc.bench-observation/1" || o.case_id !== p.case_id || o.project_sha256 !== envelope.sha256 ||
      o.frame !== p.frame || !xyz(o.xyz_m) || !operating(o) || typeof o.converged !== "boolean" ||
      !label(o.setup_record) || !label(o.solver_record)) throw Error("Invalid or mismatched bench observation");
  const comparison = await compareBoundSeries(envelope, bindingText, document, p.origin);
  const { rows, binding } = comparison;
  if (!identity.every(k => isDeepStrictEqual(p[k], binding[k])) ||
      rows.length !== p.count || rows.at(-1).utc_us - rows[0].utc_us !== p.duration_us)
    throw Error("Study identity or sample window differs from the plan");
  const distance = Math.hypot(...o.xyz_m.map((x, i) => x - p.xyz_m[i]));
  const blockers = [];
  if (!o.converged) blockers.push("solver-unconverged");
  if (distance > p.max_offset_m) blockers.push("sensor-placement");
  if (Math.abs(p.ambient_K - o.ambient_K) > p.ambient_tolerance_K) blockers.push("ambient");
  if (Math.abs(p.speed_rpm - o.speed_rpm) > p.speed_tolerance_rpm) blockers.push("speed");
  if (Math.abs(p.torque_Nm - o.torque_Nm) > p.torque_tolerance_Nm) blockers.push("torque");
  const summary = summarize(rows, p, distance);
  return { format: "mechspc.bench-review/1", plan_sha256: hash, observation_sha256: await sha256(observationText),
    binding_sha256: await sha256(bindingText), plan: p, observation: o, comparison, sensor_offset_m: distance,
    blockers, ...summary, outcome: blockers.length ? "blocked" : summary.outcome, physical_validation: false };
}
