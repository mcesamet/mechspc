import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import test from "node:test";
import { bindCalibration } from "../apps/web/app/instruments/calibration.ts";
import { parseProject, seal, sha256 } from "../apps/web/app/archive.ts";
import { compareEvent } from "./compare_event.mjs";

const base = "docs/examples/";
const read = name => readFileSync(base + name, "utf8");
const document = new TextEncoder().encode(read("synthetic-document.txt")).buffer;
const t = 1800000000000000;

async function example(change = () => {}) {
  const design = JSON.parse(read("camera-and-timing.mechspc")).payload.design;
  design.name = "Synthetic event arithmetic";
  const recording = JSON.parse(read("calibration-capture.json"));
  recording.packets.pop();
  for (const [i, packet] of recording.packets.entries()) {
    const r = JSON.parse(packet.raw);
    delete r.offset_us;
    delete r.uncertainty_us;
    r.value = 300 + i;
    r.sync = { method: "trigger", reference: "synthetic-clock", event: "step-1",
      anchor_us: 0, utc_us: t, rate_ppb: 0, residual_ppb: 0, uncertainty_us: 2, valid_for_us: 3000 };
    packet.raw = JSON.stringify(r);
  }
  const capture = { recording, frozen_ms: 2, tolerance_us: 100 };
  const probes = { producer: "Synthetic regression v1", region: "jacket", lengthUnit: "m",
    field: "T", timeUnit: "s", unit: "K", probe: 0, segment: 0,
    source: "# Probe 0 (0.005 0.005 0.005)\n# Time 0\n0 299.5\n0.001 300.75\n0.002 302\n" };
  change(capture, probes);
  probes.sha256 = await sha256(probes.source);
  const calibration = await bindCalibration(read("calibration-reference.json"), capture, sha256);
  const project = await seal({ design, capture, probes, calibration });
  const envelope = parseProject(project);
  const binding = { format: "mechspc.temperature-binding/1", project_sha256: envelope.sha256,
    model_revision: probes.producer, probe_sha256: probes.sha256, device: "synthetic-bench", channel: "jacket",
    region: "jacket", probe: 0, segment: 0, frame: "Synthetic local Cartesian XYZ", xyz_m: [0.005, 0.005, 0.005],
    conditions: "Synthetic three-point ramp, no physical apparatus", trigger: "step-1",
    reference: "synthetic-clock", event_utc_us: t, max_radius_us: 2, policy: "exact-complete" };
  return { project, envelope, binding };
}

const { project, envelope, binding } = await example();
const name = "synthetic-event.mechspc", sidecar = "synthetic-binding.json";
if (process.argv.includes("--write-examples")) {
  writeFileSync(base + name, project + "\n");
  writeFileSync(base + sidecar, JSON.stringify(binding, null, 2) + "\n");
}

test("reproduce portable synthetic project and signed event residuals offline", async () => {
  assert.equal(read(name).trim(), project);
  assert.deepEqual(JSON.parse(read(sidecar)), binding);
  const report = await compareEvent(envelope, JSON.stringify(binding), document);
  assert.deepEqual(report.rows.map(r => r.residual_K), [0.25, 0, -0.25]);
  assert.deepEqual(report.rows.map(r => r.measurement_u_K), [0.5, 0.5, 0.5]);
  assert.equal(report.physical_validation, false);
  const args = ["tools/check_project.mjs", base + name, "--binding", base + sidecar];
  assert.notEqual(spawnSync(process.execPath, args).status, 0);
  const result = spawnSync(process.execPath, [...args, "--certificate", base + "synthetic-document.txt"]);
  assert.equal(result.status, 0, result.stderr.toString());
  assert.deepEqual(JSON.parse(result.stdout).comparison, report);
});

test("no implicit mapping, unsupported resampling, missing provenance or stale revision", async () => {
  for (const patch of [
    { project_sha256: "a".repeat(64) }, { probe_sha256: "b".repeat(64) }, { model_revision: "other" },
    { region: "rotor" }, { device: "other" }, { channel: "bearing" }, { xyz_m: [0, 0, 0] },
    { conditions: "" }, { frame: "" }, { policy: "nearest" }, { event_utc_us: t + 1 }, { reference: "other" },
    { max_radius_us: 1 }, { max_radius_us: 1000 }, { trigger: "step-2" }, { path: "../model" },
  ]) await assert.rejects(compareEvent(envelope, JSON.stringify({ ...binding, ...patch }), document));
  await assert.rejects(compareEvent(envelope, JSON.stringify(binding), new ArrayBuffer(2)), /document/);
});

test("reject edited inputs even when regenerated with valid checksums", async () => {
  for (const change of [
    c => { c.recording.origin = "serial"; },
    c => { c.recording.packets.pop(); },
    c => { c.recording.packets[1].raw = c.recording.packets[1].raw.replace("step-1", "step-2"); },
    (_, p) => { p.unit = "°C"; },
    (_, p) => { p.timeUnit = "ms"; },
    (_, p) => { p.source = p.source.replace("0.001", "0.001001"); },
    (_, p) => { p.source = p.source.replace("0.001", "0.0010001"); },
    (_, p) => { p.source = p.source.replace("300.75", "-1e300"); },
  ]) {
    const modified = await example(change);
    await assert.rejects(compareEvent(modified.envelope, JSON.stringify(modified.binding), document));
  }
});
