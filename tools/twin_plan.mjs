// Produce a portable, deterministic schedule or check a returned solver report.
// This command cannot launch a model. All file names come from the operator.
import { readFileSync, statSync, writeFileSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { maxBytes, parseProject, sha256 } from "../apps/web/app/archive.ts";
import { documentLimit } from "../apps/web/app/instruments/calibration.ts";
import { compareEvent } from "./compare_event.mjs";

function read(path, limit) {
  const stat = statSync(path);
  if (!stat.isFile() || stat.size > limit) throw Error("Invalid file or length");
  const raw = readFileSync(path);
  if (raw.length !== stat.size) throw Error("File changed");
  return raw;
}

const text = (path, limit) => new TextDecoder("utf-8", { fatal: true }).decode(read(path, limit));

async function makePlan(project, binding, certificate) {
  const source = text(binding, 16384);
  const comparison = await compareEvent(parseProject(text(project, maxBytes)), source,
    Uint8Array.from(read(certificate, documentLimit)).buffer);
  const { rows, binding: b, capture_sha256, reference_sha256, document_sha256 } = comparison;
  const { project_sha256, probe_sha256, event_utc_us } = b;
  const step_us = 500, max_gap_us = 1004;
  const samples = rows.map(({ seq, utc_us, radius_us, corrected_K, measurement_u_K }, i) => {
    const t_us = utc_us - event_utc_us, prev = rows[i - 1];
    if (t_us % step_us || t_us > 500000 || radius_us > 2 ||
        (prev && (prev.seq + 1 !== seq || utc_us - prev.utc_us + radius_us + prev.radius_us > max_gap_us)))
      throw Error("Input outside the synthetic gain clock contract");
    return { seq, t_us, radius_us, corrected_K, measurement_u_K };
  });
  const pins = JSON.parse(readFileSync(new URL("../verification/fmi.json", import.meta.url)));
  const { sha256: archive_sha256, binary_sha256, xml_sha256, guid, model } = pins.find(p => p.file === "Gain.fmu");
  return { format: "mechspc.twin-plan/1", synthetic: true, project_sha256, capture_sha256,
    reference_sha256, document_sha256, probe_sha256, binding_sha256: await sha256(source),
    archive_sha256, binary_sha256, xml_sha256, guid, model, policy: "nominal-left-hold", event_utc_us, step_us, max_gap_us,
    offset_K: 300, scale_K: 1, samples };
}

function verify(plan, digest, report) {
  // Reconstruct the zero-order hold using a search at each time rather than expanding runs.
  const values = [], sequences = [], bounds = [];
  for (let t = 0; t < plan.samples.at(-1).t_us; t += plan.step_us) {
    const row = plan.samples.findLast(s => s.t_us <= t);
    values.push((row.corrected_K - plan.offset_K) / plan.scale_K);
    sequences.push(row.seq);
    bounds.push(2.5 * row.measurement_u_K / plan.scale_K);
  }
  const expected = [values[0], ...values].map(x => 2.5 * x);
  const observed = report.run?.observed;
  if (!Array.isArray(observed) || observed.length !== expected.length ||
      observed.some((x, i) => typeof x !== "number" || Math.abs(x - expected[i]) > 1e-10))
    throw Error("Incorrect model output");
  const { archive_sha256, binary_sha256, xml_sha256, guid, model, step_us } = plan;
  const run = {
    continuous: null, format: "mechspc.fmi-run/1", profile: "Gain.fmu", model,
    archive_sha256, binary_sha256, xml_sha256, output: "y", reset_equal: true,
    request: { guid, count: values.length, step_us, input: 0, output: 1, integer: false,
      parameters: [[2, 2.5]], values },
    times_us: expected.map((_, i) => i * step_us), reference: expected, observed,
    missing_port_units: ["u", "y"], tolerance: 1e-10,
    max_abs_error: Math.max(...observed.map((x, i) => Math.abs(x - expected[i]))),
  };
  if (!isDeepStrictEqual(report, { format: "mechspc.twin-replay/1", plan_sha256: digest,
    interval_seq: sequences, output_u: [bounds[0], ...bounds], physical_validation: false, run }))
    throw Error("Replay does not match the regenerated plan, clock or reference");
  return { plan_sha256: digest, observations: expected.length, numerical_match: true, physical_validation: false };
}

try {
  const [project, binding, document, mode, path, ...extra] = process.argv.slice(2);
  if (!path || extra.length || !["--write", "--verify"].includes(mode))
    throw Error("Usage: node tools/twin_plan.mjs project binding document (--write plan | --verify report)");
  const plan = await makePlan(project, binding, document);
  const payload = JSON.stringify(plan) + "\n";
  const digest = await sha256(payload);
  if (mode === "--write") {
    writeFileSync(path, payload, { flag: "wx" });
    console.log(digest);
  } else {
    console.log(JSON.stringify(verify(plan, digest, parseProject(text(path, 512000)))));
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
