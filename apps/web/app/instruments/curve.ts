// Piecewise linear corrections with fixed knot positions and equicorrelated ordinates.
export type Knot = { x: number; correction: number; u: number };
export type Curve = {
  format: "mechspc.calibration/2";
  model: "piecewise-linear";
  knots: Knot[];
  knot_correlation: number;
  reading_u: "independent-of-knots";
};

export function validateCurve(c: Curve & { minimum: number; maximum: number }) {
  const { knots, knot_correlation: r } = c;
  if (c.format !== "mechspc.calibration/2" || c.reading_u !== "independent-of-knots" ||
      !Array.isArray(knots) || knots.length < 2 || knots.length > 64 ||
      !Number.isFinite(r) || r <= -1 / (knots.length - 1) || r >= 1)
    throw Error("Unsupported knot count or covariance");
  for (const [i, k] of knots.entries()) {
    if (!k || typeof k !== "object" || Object.keys(k).length !== 3 ||
        !Number.isFinite(k.x) || !Number.isFinite(k.correction) || Math.abs(k.correction) > 1e6 ||
        k.x + k.correction < 0 || !Number.isFinite(k.u) || k.u < 1e-12 || k.u > 1e6)
      throw Error("Invalid calibration knot");
    if (i) {
      const a = knots[i - 1], dx = k.x - a.x;
      const slope = 1 + (k.correction - a.correction) / dx;
      if (dx < 1e-6 || slope < 1e-6 || slope > 1e6 || a.x + a.correction >= k.x + k.correction)
        throw Error("Expected separated knots and increasing corrected values");
    }
  }
  if (knots[0].x !== c.minimum || knots.at(-1)!.x !== c.maximum)
    throw Error("Knot endpoints differ from the declared range");
}

export function interval(value: number, u: number, knots: Knot[]) {
  return knots.findIndex((k, i) => i > 0 && value - knots[i-1].x >= u && k.x - value >= u);
}

export function interpolate(value: number, u: number, c: Curve) {
  const i = interval(value, u, c.knots);
  if (i < 1 || !Number.isFinite(u) || u <= 0) throw Error("Uncertainty crosses a knot or range boundary");
  const a = c.knots[i-1], b = c.knots[i], r = c.knot_correlation;
  const w = (value - a.x) / (b.x - a.x);
  const correction = (1 - w) * a.correction + w * b.correction;
  const slope = 1 + (b.correction - a.correction) / (b.x - a.x);
  const left = (1 - w) * a.u, right = w * b.u;
  const knotVariance = r < 0 ? (left - right) ** 2 + 2 * left * right * (1 + r)
    : left * left + right * right + 2 * r * left * right;
  const variance = (slope * u) ** 2 + knotVariance;
  return { corrected: value + correction, correction, variance, combined_u: Math.sqrt(variance),
    correction_u: Math.sqrt(knotVariance), upper_knot: i, fraction: w, slope };
}
