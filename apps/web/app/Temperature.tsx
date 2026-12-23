import { useState } from "react";
import type { Stock, Row } from "./design";
import { fmt } from "./studyTools";

export type Sample = {
  temperature_c: number;
  cte_um_mk: number;
  cte_u: number | null;
  conductivity_w_mk: number | null;
  heat_capacity_j_kgk: number | null;
  conductivity_u: number | null;
  heat_capacity_u: number | null;
};
export type Curve = {
  reference: string;
  correlation: "shared" | "independent";
  points: Sample[];
};
export type CurveResult = {
  end_c: number;
  end_cte: number;
  peak_um: number;
  peak_c: number;
  conductivity_w_mk?: number;
  heat_capacity_j_kgk?: number;
  conductivity_u?: number | null;
  heat_capacity_u?: number | null;
  sensible_j_kg?: number;
  diffusivity_u?: number | null;
};
const sample = `-150,4,0.2,180,480,4,8
-40,8,0.3,155,670,3,9
20,10,0.4,140,750,3,10
40,20,0.5,120,800,2,12
60,10,0.4,100,850,2,12
120,12,0.5,95,900,2,14`;
function parse(text: string): Sample[] {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2 || lines.length > 100)
    throw Error("Enter 2–100 measurements.");
  let previous = -Infinity;
  let thermal: boolean | undefined;
  return lines.map((line, i) => {
    const values = line.split(",").map((v) => v.trim());
    function fail(reason: string): never {
      throw Error("Row " + (i + 1) + " · " + reason);
    }
    if (values.length < 2 || values.length > 7 || !values[0] || !values[1])
      fail("Enter temperature and CTE, with up to five optional columns.");
    const numbers = values.map((v) => {
      if (!v) return null;
      if (
        !/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(v) ||
        !Number.isFinite(Number(v))
      )
        fail("Use decimal numbers.");
      return Number(v);
    });
    const [t, a, u = null, k = null, cp = null, ku = null, cpu = null] =
      numbers;
    if (t == null || a == null) throw Error("Missing temperature or CTE");
    if (t <= previous || t < -273.15 || t > 10000)
      fail("Use increasing temperatures from −273.15 to 10,000 °C.");
    previous = t;
    if (Math.abs(a) > 10000) fail("CTE exceeds the supported range.");
    thermal ??= k != null;
    if (thermal !== (k != null) || thermal !== (cp != null))
      fail("Enter k and cp together for every row or leave them blank.");
    if (!thermal && (ku != null || cpu != null))
      fail("Supply k and cp before their uncertainties.");
    if ([k, cp].some((v) => v != null && (v < 1e-6 || v > 1e6)))
      fail("Use positive k and cp within 0.000001–1,000,000.");
    if (
      [u, ku, cpu].some((v) => v != null && (v < 0 || v > 1e6)) ||
      (u ?? 0) > 10000
    )
      fail("Check uncertainty values. Negative values are invalid.");
    return {
      temperature_c: t,
      cte_um_mk: a,
      cte_u: u,
      conductivity_w_mk: k,
      heat_capacity_j_kgk: cp,
      conductivity_u: ku,
      heat_capacity_u: cpu,
    };
  });
}

export function readCurve(form: FormData): Curve {
  return {
    reference: String(form.get("curve_reference")).trim(),
    correlation:
      form.get("correlation") === "shared" ? "shared" : "independent",
    points: parse(String(form.get("curve_data"))),
  };
}

function Plot({
  points,
  start,
  end,
}: {
  points: Sample[];
  start?: number;
  end?: number;
}) {
  const [key, choose] = useState<
    "cte_um_mk" | "conductivity_w_mk" | "heat_capacity_j_kgk"
  >("cte_um_mk");
  const metric = points[0][key] == null ? "cte_um_mk" : key;
  const values = points.map((p) => p[metric]!);
  const low = Math.min(...values),
    high = Math.max(...values);
  const left = points[0].temperature_c,
    right = points[points.length - 1].temperature_c;
  const x = (t: number) => 56 + (246 * (t - left)) / (right - left);
  const y = (v: number) =>
    high === low ? 64 : 110 - (90 * (v - low)) / (high - low);
  const label = {
    cte_um_mk: "CTE · µm/(m·K)",
    conductivity_w_mk: "Conductivity · W/(m·K)",
    heat_capacity_j_kgk: "Specific heat · J/(kg·K)",
  }[metric];
  return (
    <div className="material-tools curve-plot">
      {points[0].conductivity_w_mk != null ? (
        <select
          aria-label="Thermal plot property"
          value={metric}
          onChange={(e) => choose(e.target.value as typeof key)}
        >
          <option value="cte_um_mk">CTE · µm/(m·K)</option>
          <option value="conductivity_w_mk">Conductivity · W/(m·K)</option>
          <option value="heat_capacity_j_kgk">Specific heat · J/(kg·K)</option>
        </select>
      ) : (
        <b>{label}</b>
      )}
      <svg
        viewBox="0 0 316 141"
        role="img"
        aria-label={label + " versus temperature"}
      >
        {start != null &&
          end != null &&
          Math.min(start, end) >= left &&
          Math.max(start, end) <= right && (
            <rect
              fill="var(--accent)"
              opacity=".12"
              x={x(Math.min(start, end))}
              width={Math.abs(x(end) - x(start))}
              y="10"
              height="108"
            />
          )}
        {(low === high ? [low] : [low, high]).map((v) => (
          <g key={v}>
            <line x1="55" x2="302" y1={y(v)} y2={y(v)} stroke="var(--border)" />
            <text x="50" y={y(v) + 4} textAnchor="end">
              {Number(v.toPrecision(4))}
            </text>
          </g>
        ))}
        <text x="56" y="135">
          {left} °C
        </text>
        <text x="302" y="135" textAnchor="end">
          {right} °C
        </text>
        <polyline
          fill="none"
          stroke="var(--accent)"
          strokeWidth="2"
          points={points
            .map((p, i) => x(p.temperature_c) + "," + y(values[i]))
            .join(" ")}
        />
        {points.map((p, i) => (
          <circle
            key={i}
            cx={x(p.temperature_c)}
            cy={y(values[i])}
            r="3"
            fill="currentColor"
          >
            <title>
              {p.temperature_c} °C · {values[i]}
            </title>
          </circle>
        ))}
      </svg>
    </div>
  );
}

export function CurveEditor({ initial }: { initial?: Curve | null }) {
  const [text, set] = useState(
    initial?.points
      .map((p) =>
        [
          p.temperature_c,
          p.cte_um_mk,
          p.cte_u,
          p.conductivity_w_mk,
          p.heat_capacity_j_kgk,
          p.conductivity_u,
          p.heat_capacity_u,
        ].join(","),
      )
      .join("\n") ?? "",
  );
  const [source, cite] = useState(initial?.reference ?? "");
  let points: Sample[] | undefined,
    problem = "";
  try {
    points = parse(text);
  } catch (e) {
    problem = (e as Error).message;
  }
  return (
    <fieldset className="trace-record material-tools">
      <legend>Temperature measurements</legend>
      <p>
        One row per temperature in ascending order. This replaces scalar
        expansion and single-point thermal properties.
      </p>
      <button
        type="button"
        disabled={!!text.trim()}
        onClick={() => {
          set(sample);
          cite("Illustrative thermal response · synthetic example");
        }}
      >
        Load example curve
      </button>
      <label>
        Curve source and conditions
        <input
          name="curve_reference"
          required
          maxLength={300}
          value={source}
          onChange={(e) => cite(e.target.value)}
        />
      </label>
      <label>
        °C, CTE, u(CTE), k, cp, u(k), u(cp)
        <textarea
          required
          name="curve_data"
          aria-label="Temperature measurements"
          rows={6}
          maxLength={30000}
          value={text}
          placeholder={"20,10,0.4\n60,12,0.6"}
          onChange={(e) => set(e.target.value)}
        />
      </label>
      <small>
        CTE in µm/(m·K), k in W/(m·K), cp in J/(kg·K). Only temperature and CTE
        are required. Leave unknown standard uncertainties blank.
      </small>
      <label>
        Errors across temperatures
        <select
          name="correlation"
          defaultValue={initial?.correlation ?? "independent"}
        >
          <option value="independent">Independent measurements</option>
          <option value="shared">Fully correlated per property</option>
        </select>
      </label>
      {points ? (
        <Plot points={points} />
      ) : (
        text && <p role="alert">{problem}</p>
      )}
    </fieldset>
  );
}

export function CurvePanel({
  stock,
  row,
  start,
  end,
}: {
  stock: Stock;
  row?: Row;
  start: number;
  end: number;
}) {
  const curve = stock.curve!;
  const result = row?.curve_result;
  return (
    <section className="panel curve-panel">
      <div>
        <h2>Temperature response</h2>
        <Plot points={curve.points} start={start} end={end} />
      </div>
      <div>
        <h3>
          {fmt(start)} °C → {fmt(end)} °C
        </h3>
        {result ? (
          <>
            <p>Mean CTE · {fmt(row?.mean_cte ?? null)} µm/(m·K)</p>
            <p>End CTE · {fmt(result.end_cte)} µm/(m·K)</p>
            <p>
              Peak absolute drift · {fmt(result.peak_um)} µm at{" "}
              {fmt(result.peak_c)} °C
            </p>
            {result.conductivity_w_mk != null && (
              <>
                <p>
                  End conductivity · {fmt(result.conductivity_w_mk)} W/(m·K)
                </p>
                <p>
                  End specific heat · {fmt(result.heat_capacity_j_kgk ?? null)}{" "}
                  J/(kg·K)
                </p>
                <p>
                  Specific energy change · {fmt(result.sensible_j_kg ?? null)}{" "}
                  J/kg
                </p>
                <p>
                  Diffusivity uncertainty ·{" "}
                  {result.diffusivity_u == null
                    ? "unknown"
                    : fmt(result.diffusivity_u) + " m²/s"}
                </p>
              </>
            )}
          </>
        ) : (
          <p>
            {row
              ? "Outside measured range. No extrapolation."
              : "Waiting for valid inputs…"}
          </p>
        )}
        <small>
          {curve.reference} ·{" "}
          {curve.correlation === "shared" ? "Fully correlated" : "Independent"}{" "}
          errors across temperatures
        </small>
      </div>
    </section>
  );
}
