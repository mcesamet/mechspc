import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { parseProject, seal, sha256, unseal } from "../apps/web/app/archive.ts";
import { certificate, bindCalibration, propagate, review } from "../apps/web/app/instruments/calibration.ts";
import { interpolate } from "../apps/web/app/instruments/curve.ts";

const source = readFileSync("docs/examples/calibration-curve.json", "utf8");
const c = certificate(source);
const recording = JSON.parse(readFileSync("docs/examples/calibration-capture.json", "utf8"));
const capture = { recording, frozen_ms: 3, tolerance_us: 1000 };

function checkCurveVectors() {
  const rows = readFileSync("verification/curve.csv", "utf8").trim().split(/\r?\n/);
  assert.equal(rows.length, 5);
  for (const line of rows) {
    const [value, low, high, a, b, u, ua, ub, r, corrected, variance] =
      line.split(",").map(s => { const [n, d] = s.split("/"); return Number(n) / Number(d); });
    const ref = certificate(JSON.stringify({ ...c, minimum: low, maximum: high, knot_correlation: r,
      knots: [{ x: low, correction: a, u: ua }, { x: high, correction: b, u: ub }] }));
    const result = propagate(value, u, ref);
    for (const [x, y] of [[result.corrected, corrected], [result.variance, variance],
      [result.combined_u, Math.sqrt(variance)]]) assert.ok(Math.abs(x-y) <= 2e-13 * Math.abs(y), line);
  }
}

test("piecewise correction and covariance reproduce the exact rational suite", checkCurveVectors);
test("a knot or uncertain segment never produces an unqualified correction", () => {
  const result = review(capture, c, "matched");
  assert.equal(result.solver, "curve-1");
  assert.equal(result.rows[0].result.corrected, 299.75);
  assert.deepEqual(result.rows.map(r => r.status), ["applicable", "ambiguous-segment", "ambiguous-segment", "applicable"]);
  assert.equal(result.rows[3].result.upper_knot, 2);
  assert.equal(review(capture, c, "unchecked").evaluated, 0);
  for (const value of [279, 280.1, 320, 320.1, 331])
    assert.throws(() => interpolate(value, 0.3, c));
});

test("invalid knot ranges, reversals and singular covariance fail closed", () => {
  const [a, b, d] = c.knots;
  for (const patch of [{ minimum: 0 }, { correction: 0 }, { model: "additive" },
    { format: "mechspc.calibration/1" }, { reading_u: "excludes-correction" },
    { knot_correlation: -0.5 }, { knot_correlation: 1 }, { knots: [a] }, { knots: [a, a, d] },
    { knots: [a, { ...b, correction: -41 }, d] }, { knots: [a, { ...b, u: 0 }, d] },
    { knots: [a, { ...b, x: "320" }, d] }, { knots: [a, { ...b, unit: "K" }, d] }])
    assert.throws(() => certificate(JSON.stringify({ ...c, ...patch })));
});

test("curve transport retains the original bytes and requires local rechecking", async () => {
  const calibration = await bindCalibration(source, capture, sha256);
  const project = parseProject(await seal({ design: { name: "synthetic" }, capture, calibration }));
  const restored = await unseal(project);
  assert.equal(restored.calibration.source, source);
  assert.equal(review(restored.capture, certificate(restored.calibration.source), "unchecked").evaluated, 0);
});
