import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { parseProject, sha256, seal } from "../apps/web/app/archive.ts";
import { bindCalibration } from "../apps/web/app/instruments/calibration.ts";
import { compareEvent } from "./compare_event.mjs";
import { assess, parsePlan } from "./bench_review.mjs";

const read = file => readFileSync("docs/examples/" + file, "utf8");
const plan = read("bench-plan.json"), observation = read("bench-observation.json");
const binding = read("synthetic-binding.json"), project = parseProject(read("synthetic-event.mechspc"));
const document = new TextEncoder().encode(read("synthetic-document.txt")).buffer;

async function run(patch = {}, setup = {}) {
  const source = JSON.stringify({ ...parsePlan(plan), ...patch });
  const record = JSON.stringify({ ...JSON.parse(observation), ...setup });
  return assess(source, await sha256(source), record, project, binding, document);
}

test("nominal comparisons keep shared uncertainty and bound clock and placement effects", async () => {
  const expected = "1af55f972a441cb7258e70ffced966fa7fb9ad726e908e65e55846680f3f126d";
  const result = await assess(plan, expected, observation, project, binding, document);
  assert.equal(result.bias_K, 0);
  assert.equal(result.peak_K, 0.25);
  assert.ok(Math.abs(result.absolute_bias_interval_K[1] - 1.256) < 1e-12);
  assert.ok(Math.abs(result.peak_interval_K[1] - 1.506) < 1e-12);
  assert.equal(result.physical_validation, false);
  assert.equal(result.outcome, "inside");
  assert.equal((await run({ bias_limit_K: 0.2 })).outcome, "inconclusive");
  await assert.rejects(assess(plan + " ", expected, observation, project, binding, document), /changed/);
});

test("solver failures and off-design tests retain diagnostics and block a decision", async () => {
  const result = await run({}, { converged: false, ambient_K: 290, torque_Nm: 4, speed_rpm: 0, xyz_m: [1, 2, 3] });
  assert.equal(result.outcome, "blocked");
  assert.deepEqual(result.blockers, ["solver-unconverged", "sensor-placement", "ambient", "speed", "torque"]);
  assert.equal(result.comparison.rows.length, 3);
  for (const change of [{ count: 5 }, { reference: "other" }, { rate_K_s: -1 }, { bias_limit_K: null },
    { duration_us: 999 }, { model_bound_K: Infinity }, { origin: "serial" }, { gradient_K_m: false }, { extra: 1 }])
    await assert.rejects(run(change));
  for (const change of [{ frame: "other" }, { converged: 1 }, { project_sha256: "stale" }])
    await assert.rejects(run({}, change));
});

test("synthetic packets relabelled for adapter regression stay outside the simulator and physical approval", async () => {
  for (const origin of ["serial", "gateway"]) {
    const payload = structuredClone(project.payload);
    payload.capture.recording.origin = origin;
    payload.calibration = await bindCalibration(payload.calibration.source, payload.capture, sha256);
    payload.probes.source = payload.probes.source.replace("299.5", "310.5");
    payload.probes.sha256 = await sha256(payload.probes.source);
    const env = parseProject(await seal(payload));
    const obs = JSON.stringify({ ...JSON.parse(observation), project_sha256: env.sha256 });
    const changed = { project_sha256: env.sha256, probe_sha256: payload.probes.sha256 };
    const sidecar = JSON.stringify({ ...JSON.parse(binding), ...changed });
    const pre = JSON.stringify({ ...parsePlan(plan), origin, probe_sha256: payload.probes.sha256 });
    const result = await assess(pre, await sha256(pre), obs, env, sidecar, document);
    assert.equal(result.outcome, "outside");
    assert.equal(result.physical_validation, false);
    await assert.rejects(compareEvent(env, sidecar, document));
  }
});
