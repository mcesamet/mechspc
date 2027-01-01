import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { parseHistory, mapHistory } from "../apps/web/app/instruments/solverHistory.ts";

const example = name => readFileSync("docs/examples/" + name, "utf8");
test("SU2 inner iterations retain the signed residual on its source scale", () => {
  const table = parseHistory(example("su2-history.csv"));
  const mapped = mapHistory(table, "Inner_Iter", "rms[T]");
  assert.equal(mapped.axisUnit, "iteration");
  assert.equal(mapped.unit, "solver scale");
  assert.equal(mapped.rows.length, 78);
  assert.equal(mapped.rows.at(-1).value, -14.01849029);
  for (const axis of ["Time_Iter", "Outer_Iter"]) assert.throws(() => mapHistory(table, axis, "rms[T]"), /repeats/);
  const timeIndex = parseHistory("Time_Iter,rms[P]\n3,-1\n4,-2");
  assert.equal(mapHistory(timeIndex, "Time_Iter", "rms[P]").axisUnit, "iteration");
});

test("probe units, omission, missing data and padded quotes are explicit", () => {
  const raw = example("probe-history.csv").replace("Quality", '"Q, ""flag"""').trim().replaceAll("\n", "\r\n");
  const table = parseHistory("\uFEFF" + raw);
  const m = mapHistory(table, "Time [ms]", "Temperature [degC]");
  assert.deepEqual(m.omitted, ['Q, "flag"']);
  assert.deepEqual(m.rows.map(r => r.value), [300,300.5,null,301.5,302]);
  assert.equal(m.rows[1].position, 0.0005);
  assert.equal(m.missing, 1);
  assert.equal(m.rows[1].raw, 27.35);
  assert.throws(() => mapHistory(table, "Time [ms]", "p"), /Unknown/);
});

test("ambiguous, dangerous or oversized fields do not become values", () => {
  const sample = "Time [s],T (K)\n0,0\n1,1";
  for (const csv of ["Time,T\n0,3\n1,4", "Iteration,p\n1,0\n2,0", sample + ",2", sample + "\n\n",
    sample.replace("(K)", '(K)"'), sample.replace("Time", '"Time'), sample.replace("Time [s]", '"Time [s]" x'),
    "Time [s],T (K),T (K)\n0,3,4\n1,5,6", sample + "\n2," + "x".repeat(9000), sample.repeat(100000)])
    assert.throws(() => parseHistory(csv));
  for (const bad of ["1e500", "NaN", "Infinity", "1e-599", "0x10", "-3", "=1+2", "32 K"]) {
    const table = parseHistory(sample.replace("0,0", "0," + bad));
    assert.throws(() => mapHistory(table, "Time [s]", "T (K)"));
  }
  assert.throws(() => mapHistory(parseHistory("Iteration,rms[T]\n0.5,1\n1,0"), "Iteration", "rms[T]"));
});
