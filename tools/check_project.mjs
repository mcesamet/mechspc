// Offline checksum and capture consistency check. No solver, device or network access.
import { compareEvent } from "./compare_event.mjs";
import { parseArgs } from "node:util";
import { certificate, documentLimit, documentMatches, review } from "../apps/web/app/instruments/calibration.ts";
import { readFileSync, statSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { maxBytes, parseProject, sha256, unseal } from "../apps/web/app/archive.ts";
import { attachment, Capture, timingSnapshot } from "../apps/web/app/instruments/acquisition.ts";
import { checkGridReference, gridLimit } from "../apps/web/app/fields/reference.ts";
import { checkStudy } from "../apps/web/app/instruments/openfoam.ts";

function read(path) {
  const stat = statSync(path);
  if (!stat.isFile() || stat.size > maxBytes) throw Error("Expected a project or report file up to 8 MB");
  return parseProject(new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path)));
}

async function inspect(path, verification, external, document, binding, reviewPath) {
  if (reviewPath && !document) throw Error("A saved review requires --certificate");
  if (binding && !document) throw Error("A binding requires --certificate");
  const envelope = read(path);
  const project = await unseal(envelope);
  if (!project) throw Error("Expected a version 2, 3, 4 or 5 .mechspc file");
  const report = { format: envelope.format, payload_sha256: envelope.sha256, sections: Object.keys(project) };
  if (project.calibration) {
    const { source, source_sha256, capture_sha256 } = project.calibration;
    const reference = certificate(source);
    if (document !== undefined) {
      const stat = statSync(document);
      if (!stat.isFile() || !stat.size || stat.size > documentLimit)
        throw Error("Calibration document size mismatch");
      const bytes = Uint8Array.from(readFileSync(document)).buffer;
      if (!await documentMatches(reference, bytes)) throw Error("Calibration document checksum mismatch");
      if (binding) {
        const info = statSync(binding);
        if (!info.isFile() || info.size > 16384) throw Error("Expected a binding up to 16 KiB");
        const text = new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(binding));
        report.comparison = await compareEvent(envelope, text, bytes);
      }
    }
    report.calibration = { reference, source_sha256, capture_sha256, traceability_verified: false,
      ...review(project.capture, reference, document === undefined ? "unchecked" : "matched") };
    if (reviewPath) {
      // Ignore property order and normalize undefined fields just as the JSON writer does.
      if (!isDeepStrictEqual(read(reviewPath), JSON.parse(JSON.stringify(report.calibration))))
        throw Error("Calibration review differs from the recomputed result");
      report.calibration_review_matches = true;
    }
  } else if (document !== undefined) throw Error("Project has no calibration reference");
  if (project.grid !== undefined) {
    const grid = checkGridReference(project.grid);
    report.grid = { ...grid, file_checked: false };
    // Only ever open a path supplied by the operator on the command line.
    if (external) {
      const stat = statSync(external);
      if (!stat.isFile() || stat.size > gridLimit || stat.size !== grid.bytes)
        throw Error("External grid size mismatch");
      const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(readFileSync(external));
      if (await sha256(text) !== grid.sha256) throw Error("External grid checksum mismatch");
      report.grid.file_checked = true;
    }
  } else if (external) throw Error("Project has no grid link");
  if (project.probes !== undefined) {
    const table = checkStudy(project.probes);
    const { sha256, field, unit, timeUnit, lengthUnit, probe, segment } = project.probes;
    report.probes = { sha256, field, unit, timeUnit, lengthUnit, probe, segment,
      rows: table.count, segments: table.segments.length, missingValues: table.missingValues,
      unavailable: table.probes.filter(p => p.missing).map(p => p.id) };
  }
  if (project.capture !== undefined) {
    const { recording, frozen_ms, tolerance_us } = attachment(project.capture);
    const run = new Capture();
    for (const packet of recording.packets) run.push(packet);
    const snapshot = timingSnapshot([...run.channels.values()], frozen_ms, tolerance_us, recording.expected_channels);
    const capture_sha256 = await sha256(JSON.stringify(recording));
    report.capture = { capture_sha256, packets: run.packets.length, channels: run.channels.size,
      invalid: run.rejected, late: run.late, bound_us: snapshot?.bound_us ?? null, tolerance_us };
    if (verification) {
      const saved = read(verification);
      if (!snapshot || !isDeepStrictEqual(saved.input, { ...snapshot, capture_sha256 }))
        throw Error("Timing inputs differ from the frozen project capture");
      report.timing_inputs_match = true;
    }
  } else if (verification) throw Error("Project has no capture to compare");
  return report;
}

try {
  const { values, positionals: args } = parseArgs({ allowPositionals: true, options: {
    review: { type: "string", multiple: true },
    binding: { type: "string", multiple: true },
    grid: { type: "string", multiple: true }, certificate: { type: "string", multiple: true },
  } });
  if (args.length < 1 || args.length > 2 || Object.values(values).some(a => a.length !== 1 || !a[0]))
    throw Error("Usage: node tools/check_project.mjs project.mechspc [verification.json] [--grid original.vtu] [--certificate document [--binding event.json] [--review calibration-review.json]]");
  console.log(JSON.stringify(await inspect(args[0], args[1], values.grid?.[0], values.certificate?.[0], values.binding?.[0], values.review?.[0]), null, 2));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
