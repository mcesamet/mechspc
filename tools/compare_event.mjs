// The replay entry point only accepts simulated data. Bench review selects an explicit origin.
// The caller supplies every file. No model is loaded or executed.
import { Capture } from "../apps/web/app/instruments/acquisition.ts";
import { checkStudy } from "../apps/web/app/instruments/openfoam.ts";
import { certificate, documentMatches, review } from "../apps/web/app/instruments/calibration.ts";
import { parseProject, unseal } from "../apps/web/app/archive.ts";

const keys = ("format project_sha256 model_revision probe_sha256 device channel region probe segment " +
  "frame xyz_m conditions trigger reference event_utc_us max_radius_us policy").split(" ");

function label(s) {
  return typeof s === "string" && s.trim() === s && s.length > 0 && s.length <= 160 &&
    !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(s);
}

export async function compareEvent(envelope, bindingText, document) {
  return compareBoundSeries(envelope, bindingText, document, "simulated");
}

export async function compareBoundSeries(envelope, bindingText, document, origin) {
  const project = await unseal(envelope);
  if (!project?.calibration || !project.capture || !project.probes ||
      !["simulated", "serial", "gateway"].includes(origin) || project.capture.recording.origin !== origin)
    throw Error("Expected a calibrated project with the planned origin and temperature history");
  if (new TextEncoder().encode(bindingText).length > 16384) throw Error("Oversized binding");
  const b = parseProject(bindingText);
  if (Object.keys(b).length !== keys.length || !keys.every(k => Object.hasOwn(b, k)) ||
      b.format !== "mechspc.temperature-binding/1" || b.policy !== "exact-complete" ||
      ![b.model_revision, b.frame, b.conditions, b.trigger, b.reference].every(label) ||
      !Number.isSafeInteger(b.event_utc_us) || b.event_utc_us < 0 ||
      !Number.isSafeInteger(b.max_radius_us) || b.max_radius_us < 0 ||
      b.max_radius_us > project.capture.tolerance_us)
    throw Error("Invalid binding or unsupported timing policy");
  const { probes, capture, calibration } = project;
  const c = certificate(calibration.source);
  if (b.model_revision !== probes.producer || b.project_sha256 !== envelope.sha256 || b.probe_sha256 !== probes.sha256 ||
      b.channel !== c.channel || b.device !== c.device || b.region !== probes.region ||
      b.probe !== probes.probe || b.segment !== probes.segment || probes.unit !== "K" ||
      probes.timeUnit !== "s" || probes.lengthUnit !== "m")
    throw Error("Binding revision, source, identity or units differ");
  const table = checkStudy(probes);
  const xyz = table.probes[b.probe].xyz;
  if (!Array.isArray(b.xyz_m) || b.xyz_m.length !== 3 || !xyz.every((x, i) => x === b.xyz_m[i]))
    throw Error("Probe and declared sensor coordinates differ");
  if (!await documentMatches(c, document)) throw Error("Calibration document mismatch");
  const checked = review(capture, c, "matched");
  const run = new Capture();
  for (const packet of capture.recording.packets) run.push(packet);
  const history = run.channels.get(JSON.stringify([c.device, c.channel]))?.history;
  const samples = table.segments[b.segment];
  if (!history || checked.issues.length || checked.evaluated !== history.length ||
      history.length !== samples.length || samples.length < 2 || samples[0].time !== 0)
    throw Error("Incomplete calibrated history or missing event origin");
  let previousUpper = -1;
  const rows = samples.map(({ time, values }, i) => {
    const p = history[i], sync = p.sync;
    if (sync?.method !== "trigger" || sync.reference !== b.reference || sync.event !== b.trigger ||
        sync.utc_us !== b.event_utc_us || sync.anchor_us !== history[0].t_us ||
        p.uncertainty_us > b.max_radius_us)
      throw Error("Missing or incompatible trigger evidence");
    const us = Math.round(time * 1e6);
    const target = b.event_utc_us + us;
    if (!Number.isSafeInteger(us) || time !== us / 1e6 || !Number.isSafeInteger(target) ||
        target !== p.utc_us || p.utc_us - p.uncertainty_us <= previousUpper)
      throw Error("Expected separated exact microsecond matches");
    previousUpper = p.utc_us + p.uncertainty_us;
    const model = values[b.probe];
    if (model === null) throw Error("Missing model sample");
    const { corrected, combined_u } = checked.rows[i].result;
    return { seq: p.seq, simulation_s: time, utc_us: target, radius_us: p.uncertainty_us,
      reported_K: p.value, corrected_K: corrected, measurement_u_K: combined_u,
      model_K: model, residual_K: corrected - model };
  });
  return { format: "mechspc.event-comparison/1", synthetic: origin === "simulated", physical_validation: false,
    binding: b, producer: probes.producer, capture_sha256: calibration.capture_sha256,
    reference_sha256: calibration.source_sha256, document_sha256: c.document_sha256, rows };
}
