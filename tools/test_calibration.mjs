import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { sha256, seal, unseal, parseProject } from "../apps/web/app/archive.ts";
import { bindCalibration, certificate, documentMatches, propagate, review } from "../apps/web/app/instruments/calibration.ts";

const read = name => readFileSync("docs/examples/" + name, "utf8");
const source = read("calibration-reference.json");
const c = certificate(source);
const recording = JSON.parse(read("calibration-capture.json"));
const capture = { recording, frozen_ms: 3, tolerance_us: 1000 };
const design = { name: "synthetic" };
const link = await bindCalibration(source, capture, sha256);
const data = { design, capture, calibration: link };
const original = JSON.stringify(capture);

function withReading(change) {
  const modified = structuredClone(capture);
  const packet = modified.recording.packets[0];
  packet.raw = JSON.stringify({ ...JSON.parse(packet.raw), ...change });
  return modified;
}

function checkCalibrationVectors() {
  const csv = readFileSync("verification/calibration.csv", "utf8").trim().split(/\r?\n/);
  assert.equal(csv.length, 5);
  for (const line of csv) {
    const [value, correction, u, uncertainty, k, correlation, corrected, variance] =
      line.split(",").map(s => { const [n, d] = s.split("/"); return Number(n) / Number(d); });
    const ref = certificate(JSON.stringify({ ...c, minimum: 250, correction, uncertainty,
      k, kind: k === 1 ? "standard" : "expanded", correlation }));
    const result = propagate(value, u, ref);
    for (const [x, y] of [[result.corrected, corrected], [result.variance, variance],
      [result.combined_u, Math.sqrt(variance)]])
      assert.ok(Math.abs(x - y) <= 2e-13 * Math.abs(y), line);
  }
}
test("production arithmetic matches exact Lean vectors", checkCalibrationVectors);

test("reference schema rejects ambiguous or unsupported evidence", () => {
  for (const patch of [
    { id: "" }, { laboratory: "x\n" }, { traceability: null }, { device: ["x"] },
    { format: "mechspc.calibration/2" }, { model: "gain" }, { quantity: "pressure" }, { unit: "C" },
    { unit: "K " }, { minimum: -1 }, { maximum: 280 }, { correction: -281 }, { kind: "standard" },
    { kind: "expanded", k: 1 }, { k: "2" }, { k: 0 }, { uncertainty: 0 }, { correlation: null },
    { correlation: 1 }, { correlation: -1 }, { correlation_basis: "" }, { reading_u: "total" },
    { document_sha256: "bad" }, { valid_from_us: c.valid_until_us }, { issued_us: c.valid_from_us + 1 },
    { valid_until_us: 1e16 }, { issued_us: 1.1 }, { path: "file:///test" }, { lab: undefined, id: undefined },
  ]) assert.throws(() => certificate(JSON.stringify({ ...c, ...patch })), JSON.stringify(patch));
  for (const raw of [source.replace("{", '{"\\u0069d":"x",'), source.replace("0.8", "1e999"),
    source + " ".repeat(16384), "null", "[]", "{}", "\ufeff" + source])
    assert.throws(() => certificate(raw));
});

test("calculation needs a matching document and never alters raw observations", async () => {
  const bytes = new TextEncoder().encode(read("synthetic-document.txt"));
  assert.equal(await documentMatches(c, bytes.buffer), true);
  bytes[0] ^= 1;
  assert.equal(await documentMatches(c, bytes.buffer), false);
  await assert.rejects(documentMatches(c, new ArrayBuffer(0)));
  for (const state of ["unchecked", "mismatch"]) {
    const r = review(capture, c, state);
    assert.equal(r.evaluated, 0);
    assert.ok(r.rows.every(row => row.result === undefined));
  }
  const r = review(capture, c, "matched");
  assert.equal(r.evaluated, 3);
  assert.equal(r.rows[0].result.corrected, 299.75);
  assert.equal(r.rows[0].result.combined_u, 0.5);
  assert.deepEqual(r.rows.map(p => p.status), ["applicable", "applicable", "applicable", "out-of-range"]);
  assert.equal(JSON.stringify(capture), original);
  assert.deepEqual(review(JSON.parse(original), c, "matched"), r);
});

test("entire clock interval must fit [from, until) regardless of receipt time", () => {
  const t = JSON.parse(recording.packets[0].raw).offset_us;
  for (const [from, until, expected] of [
    [-2, 3, "applicable"], [-1, 3, "ambiguous-time"], [-3, 2, "ambiguous-time"],
    [-4, -2, "expired"], [3, 10, "not-yet-valid"],
  ]) {
    const ref = { ...c, valid_from_us: t + from, valid_until_us: t + until };
    assert.equal(review(capture, ref, "matched").rows[0].status, expected);
  }
  for (const [change, status] of [
    [{ calibration: undefined }, "missing-label"], [{ calibration: "another" }, "mismatch"],
    [{ u: undefined }, "unsupported-reading-uncertainty"], [{ u: 0 }, "unsupported-reading-uncertainty"],
    [{ offset_us: undefined, uncertainty_us: undefined }, "unknown-time"],
  ]) {
    const row = review(withReading(change), c, "matched").rows[0];
    assert.equal(row.status, status);
    assert.equal(row.result, undefined);
  }
  assert.equal(review(capture, { ...c, channel: "other" }, "matched").issues[0], "missing-channel");
});

test("incomplete or dirty sessions withhold the entire calculation", () => {
  for (const [issue, change] of [
    ["incomplete-channel-set", r => Object.assign(r, { origin: "gateway", expected_channels: 2 })],
    ["sequence-gaps", r => r.packets.splice(1, 1)],
    ["late-or-duplicate", r => r.packets.push(r.packets.at(-1))],
    ["invalid-packets", r => { r.packets[1].raw = "invalid"; }],
  ]) {
    const copy = structuredClone(capture);
    change(copy.recording);
    const result = review(copy, c, "matched");
    assert.ok(result.issues.includes(issue));
    assert.equal(result.evaluated, 0);
  }
});

test("full-capacity review is bounded and cannot reuse altered frozen evidence", async () => {
  const first = JSON.parse(recording.packets[0].raw);
  const packets = Array.from({ length: 5000 }, (_, i) => ({
    raw: JSON.stringify({ ...first, seq: i, t_us: i }), received_us: first.offset_us + i, elapsed_ms: 0,
  }));
  const full = { ...capture, recording: { ...recording, packets } };
  assert.equal(review(full, c, "matched").evaluated, 5000);
  const bound = await bindCalibration(source, full, sha256);
  const text = await seal({ design, capture: full, calibration: bound });
  assert.deepEqual((await unseal(parseProject(text))).calibration, bound);
  packets.push(packets.at(-1));
  assert.throws(() => review(full, c, "matched"));
});

test("mismatched units and expired sync never yield corrected values", () => {
  const alternate = structuredClone(capture);
  for (const packet of alternate.recording.packets) {
    const point = JSON.parse(packet.raw);
    packet.raw = JSON.stringify({ ...point, unit: "°C" });
  }
  assert.ok(review(alternate, c, "matched").rows.every(r => r.status === "mismatch" && !r.result));
  const expired = withReading({ offset_us: undefined, uncertainty_us: undefined, t_us: 10,
    sync: { method: "ptp", reference: "example", anchor_us: 0, utc_us: c.valid_from_us,
      rate_ppb: 0, residual_ppb: 0, uncertainty_us: 1, valid_for_us: 9 } });
  assert.equal(review(expired, c, "matched").rows[0].status, "unknown-time");
});

test("v5 binds both inputs even after the envelope is resealed", async () => {
  const doc = parseProject(await seal(data));
  assert.equal(doc.format, "mechspc.project/5");
  assert.deepEqual(await unseal(doc), data);
  await assert.rejects(unseal({ ...doc, format: "mechspc.project/4" }), /envelope/);
  await assert.rejects(seal({ design, calibration: link }), /frozen capture/);
  assert.equal(parseProject(await seal({ design, capture })).format, "mechspc.project/2");
  for (const payload of [
    { ...data, capture: withReading({ value: 301 }) },
    { ...data, calibration: { ...link, source: source + " " } },
    { ...data, calibration: { ...link, matched: true } },
  ]) {
    const sha = await sha256(JSON.stringify(payload));
    await assert.rejects(unseal({ ...doc, payload, sha256: sha }), /checksum|digests/);
  }
});

test("offline verifier requires operator-selected bytes, reports the same rows", async t => {
  const dir = mkdtempSync(join(tmpdir(), "mechspc-cal-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const path = join(dir, "test.mechspc");
  writeFileSync(path, await seal(data));
  const cli = (...args) => spawnSync(process.execPath, ["tools/check_project.mjs", path, ...args], { encoding: "utf8" });
  assert.equal(JSON.parse(cli().stdout).calibration.evaluated, 0);
  assert.match(cli("--certificate", path).stderr, /checksum/);
  const result = cli("--certificate", "docs/examples/synthetic-document.txt");
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.calibration.traceability_verified, false);
  const saved = join(dir, "review.json");
  const compare = () => cli("--certificate", "docs/examples/synthetic-document.txt", "--review", saved);
  writeFileSync(saved, JSON.stringify(report.calibration));
  assert.equal(JSON.parse(compare().stdout).calibration_review_matches, true);
  const altered = structuredClone(report.calibration);
  altered.rows[0].result.corrected += 1;
  writeFileSync(saved, JSON.stringify(altered));
  assert.match(compare().stderr, /review differs/);
  assert.equal(report.capture.capture_sha256, link.capture_sha256);
  assert.deepEqual(report.calibration.rows, JSON.parse(JSON.stringify(review(capture, c, "matched").rows)));
});
