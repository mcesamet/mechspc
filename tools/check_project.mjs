// Offline checksum and capture consistency check. No solver, device or network access.
import { readFileSync, statSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { maxBytes, parseProject, sha256, unseal } from "../apps/web/app/archive.ts";
import { attachment, Capture, timingSnapshot } from "../apps/web/app/instruments/acquisition.ts";
import { checkStudy } from "../apps/web/app/instruments/openfoam.ts";

function read(path) {
  const stat = statSync(path);
  if (!stat.isFile() || stat.size > maxBytes) throw Error("Expected a project or report file up to 8 MB");
  return parseProject(new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path)));
}

async function inspect(path, verification) {
  const envelope = read(path);
  const project = await unseal(envelope);
  if (!project) throw Error("Expected a version 2 or 3 .mechspc file");
  const report = { format: envelope.format, payload_sha256: envelope.sha256, sections: Object.keys(project) };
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
  if (process.argv.length < 3 || process.argv.length > 4)
    throw Error("Usage: node tools/check_project.mjs project.mechspc [verification.json]");
  console.log(JSON.stringify(await inspect(...process.argv.slice(2)), null, 2));
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
