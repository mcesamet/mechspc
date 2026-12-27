import { useEffect, useState } from "react";
import { Download, Play } from "lucide-react";
import { Row } from "./design";
import { Context, fmt, file, post } from "./studyTools";

type Point = Omit<Row, "atomic_pct"> & { value: number };
type Output = { solver: string; points: Point[] };
const params = {
  delta_k: "Temperature change (K)",
  length_mm: "Length / thickness (mm)",
  outer_mm: "Outer diameter (mm)",
  start_c: "Starting temperature (°C)",
};
type Param = keyof typeof params;
const fields = {
  peak_um: "Peak drift (µm)",
  movement_um: "Axial drift (µm)",
  mass_g: "Mass (g)",
};
type Metric = keyof typeof fields;
function outcome(p: Point) {
  return p.exceeded.length
    ? "Over · " + p.exceeded.join(", ")
    : p.missing.length
      ? "Missing · " + p.missing.join(", ")
      : "Within limits";
}

export function Study({ design, apply }: Context) {
  const [param, choose] = useState<Param>("delta_k");
  const [metric, show] = useState<Metric>("movement_um");
  const [low, min] = useState("-80"),
    [high, max] = useState("80"),
    [count, size] = useState("33");
  const [data, store] = useState<Output | null>(null);
  const [selected, select] = useState(0);
  const [error, warn] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    store(null);
    warn("");
  }, [design]);
  function clear() {
    store(null);
    warn("");
  }
  function change(k: Param) {
    clear();
    choose(k);
    const x = design[k];
    const bounds =
      k === "delta_k"
        ? [-80, 80]
        : k === "start_c"
          ? [-30, 70]
          : k === "length_mm"
            ? [x * 0.5, x * 1.5]
            : [(design.inner_mm + x) / 2, x * 1.2];
    min(String(bounds[0]));
    max(String(bounds[1]));
    show(k === "outer_mm" ? "mass_g" : "movement_um");
  }
  async function run() {
    clear();
    setBusy(true);
    try {
      const out = await post<Output>("studies", {
        design,
        parameter: param,
        low: Number(low),
        high: Number(high),
        count: Number(count),
      });
      const closest = out.points.reduce(
        (best, p, i) =>
          Math.abs(p.value - design[param]) <
          Math.abs(out.points[best].value - design[param])
            ? i
            : best,
        0,
      );
      select(closest);
      store(out);
    } catch (e) {
      warn(String(e));
    } finally {
      setBusy(false);
    }
  }
  const points = data?.points ?? [];
  const selectedPoint = points[selected];
  const limit =
    metric === "mass_g" ? design.mass_limit_g : design.movement_limit_um;
  const values = points.flatMap((p) => p[metric] ?? []);
  const yMax = Math.max(...values, limit) * 1.08;
  const yMin =
    metric !== "movement_um" ? 0 : Math.min(...values, -limit) * 1.08;
  const x = (i: number) => 70 + (590 * i) / (points.length - 1);
  const y = (v: number) => 16 + (208 * (yMax - v)) / (yMax - yMin);
  function csv() {
    const text = [
      [
        param,
        "mass_g",
        "movement_um",
        "cost_usd",
        "missing",
        "exceeded",
        "drift_issue",
        "peak_um",
        "peak_c",
        "movement_u_um",
        "mean_cte",
        "diffusivity_m2_s",
        "diffusivity_u",
        "sensible_j_kg",
        "quote_status",
        "stack_d_um", "stack_spread_um", "bench_status",
        "humidity_pct", "tg_margin_k",
        "quantity", "purchased_packs", "cut_loss_mm", "unit_usd",
      ],
      ...points.map((p) => [
        p.value,
        p.mass_g,
        p.movement_um,
        p.cost_usd,
        p.missing.join("|"),
        p.exceeded.join("|"),
        p.drift_issue,
        p.peak_um,
        p.curve_result?.peak_c,
        p.movement_u_um,
        p.mean_cte,
        p.diffusivity_m2_s,
        p.curve_result?.diffusivity_u,
        p.curve_result?.sensible_j_kg,
        p.quote_status,
        p.stack?.lines[1].paraxial_um, p.stack?.spread_um, p.bench?.status,
        design.humidity_pct, p.identity_report?.tg_margin_k,
        design.quantity ?? 1,
        ...(p.procurement && !("issue" in p.procurement)
          ? [p.procurement.purchased_packs, p.procurement.cut_loss_mm, p.procurement.unit_usd]
          : ["", "", ""]),
      ]),
    ]
      .map((row) => row.join(","))
      .join("\r\n");
    file("mechspc-sweep.csv", text, "text/csv");
  }
  return (
    <div className="study">
      <form
        className="panel"
        onSubmit={(e) => {
          e.preventDefault();
          run();
        }}
      >
        <h2>Sweep settings</h2>
        <p>{design.stocks[design.selected].name} · one variable at a time</p>
        <fieldset disabled={busy}>
          <label>
            Variable
            <select
              value={param}
              onChange={(e) => change(e.target.value as Param)}
            >
              {Object.entries(params).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <div className="bounds">
            {(["Lower", "Upper"] as const).map((t, i) => (
              <label key={t}>
                {t}
                <input
                  type="number"
                  required
                  step="any"
                  value={i ? high : low}
                  onChange={(e) => {
                    clear();
                    (i ? max : min)(e.target.value);
                  }}
                />
              </label>
            ))}
          </div>
          <label>
            Samples (2–101)
            <input
              type="number"
              required
              min="2"
              max="101"
              value={count}
              onChange={(e) => {
                clear();
                size(e.target.value);
              }}
            />
          </label>
          <button className="primary submit">
            <Play />
            {busy ? "Running…" : "Run sweep"}
          </button>
        </fieldset>
        {error && <p role="alert">{error}</p>}
      </form>
      <section className="panel plot">
        <div className="line">
          <h2>Response curve</h2>
          <select
            aria-label="Plot metric"
            value={metric}
            onChange={(e) => show(e.target.value as Metric)}
          >
            {Object.entries(fields).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
        {!data || !selectedPoint ? (
          <p className="empty">
            Run a sweep to compare samples against your design limits.
          </p>
        ) : (
          <>
            <svg
              viewBox="0 0 700 266"
              aria-label={fields[metric] + " versus " + params[param]}
              role="img"
            >
              {[yMax, (yMax + yMin) / 2, yMin].map((v) => (
                <g key={v}>
                  <line
                    x1="70"
                    x2="660"
                    y1={y(v)}
                    y2={y(v)}
                    stroke="var(--border)"
                  />
                  <text x="62" y={y(v) + 4} textAnchor="end">
                    {Number(v.toPrecision(3))}
                  </text>
                </g>
              ))}
              {(metric !== "movement_um" ? [limit] : [limit, -limit]).map(
                (v) => (
                  <line
                    key={v}
                    x1="70"
                    x2="660"
                    y1={y(v)}
                    y2={y(v)}
                    stroke="var(--accent)"
                    strokeDasharray="6 5"
                  />
                ),
              )}
              {points.map((p, i) => {
                const v = p[metric],
                  prev = points[i - 1]?.[metric];
                return (
                  <g key={i} onClick={() => select(i)}>
                    {v !== null && prev != null && (
                      <line
                        x1={x(i - 1)}
                        y1={y(prev)}
                        x2={x(i)}
                        y2={y(v)}
                        stroke="var(--signal)"
                        strokeWidth="2.5"
                      />
                    )}
                    {v !== null && (
                      <circle
                        cx={x(i)}
                        cy={y(v)}
                        r={selected === i ? 6 : 3}
                        fill={
                          Math.abs(v) > limit
                            ? "var(--accent)"
                            : "var(--signal)"
                        }
                      />
                    )}
                    {(i === 0 || i === points.length - 1) && (
                      <text x={x(i)} y="251" textAnchor="middle">
                        {fmt(p.value)}
                      </text>
                    )}
                  </g>
                );
              })}
              <line
                x1={x(selected)}
                x2={x(selected)}
                y1="15"
                y2="226"
                stroke="currentColor"
                opacity=".6"
              />
            </svg>
            <div className="line">
              <small>{params[param]}</small>
              <small>
                Dashed limit · {fmt(limit)} {metric === "mass_g" ? "g" : "µm"}
              </small>
            </div>
            <input
              aria-label="Selected sample"
              type="range"
              min={0}
              max={points.length - 1}
              value={selected}
              onChange={(e) => select(+e.target.value)}
            />
            <div className="line">
              <div>
                <b>
                  Sample {selected + 1} · {fmt(selectedPoint.value)} →{" "}
                  {fmt(selectedPoint[metric])}
                </b>
                <p>
                  {outcome(selectedPoint)} {selectedPoint.drift_issue}
                </p>
              </div>
              <button
                onClick={() =>
                  apply({ ...design, [param]: selectedPoint.value })
                }
              >
                Apply sample
              </button>
            </div>
            <small>
              {
                points.filter((p) => !p.exceeded.length && !p.missing.length)
                  .length
              }{" "}
              of {points.length} samples meet all checks ·{" "}
              {points.length - values.length} unavailable on this curve. No
              interpolation across missing data.
            </small>
          </>
        )}
      </section>
      {data && (
        <section className="panel audit">
          <div className="line">
            <h2>Sample data</h2>
            <button onClick={csv}>
              <Download />
              Export CSV
            </button>
          </div>
          <div
            className="scroll"
            tabIndex={0}
            role="region"
            aria-label="Sample data table"
          >
            <table>
              <thead>
                <tr>
                  {[
                    params[param],
                    "Mass (g)",
                    "Drift (µm)",
                    "Cost ($)",
                    "Screen",
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {points.map((p, i) => (
                  <tr
                    key={i}
                    className={i === selected ? "selected" : ""}
                    onClick={() => select(i)}
                  >
                    <td>{fmt(p.value)}</td>
                    <td>{fmt(p.mass_g)}</td>
                    <td>{fmt(p.movement_um)}</td>
                    <td>{fmt(p.cost_usd)}</td>
                    <td>
                      {outcome(p)} {p.drift_issue}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
