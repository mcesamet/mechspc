import { useState, useRef, useEffect } from "react";
import type { Stock, Row } from "./design";
import { TraceSummary } from "./Traceability";
import { post } from "./studyTools";

const template = `name,density_g_cm3,cte_um_mk,price_usd,source,grade,condition,reference,supplier,lot,quote_date,quote_valid_until
Demo alloy,2.70,23,12,Illustrative values,Demo A,Annealed,Example p. 1,Sample mill,A1,2025-01-01,2025-01-31
Demo polymer,1.18,70,,Illustrative values,Demo B,As received,Example p. 2,,,,
`;

const offers = `name,density_g_cm3,cte_um_mk,price_usd,source,bar_length_mm,bar_outer_mm,bar_inner_mm,trim_mm,kerf_mm,minimum_packs,shipping_usd,setup_usd,machining_usd
Mill A,2.7,23,12,Example A,100,32,0,4,1,3,5,6,2
Mill B,2.7,23,15,Example B,160,32,0,4,1,1,8,10,3`;

export function ImportStock({
  existing,
  add,
}: {
  existing: string[];
  add: (items: Stock[]) => void;
}) {
  const [csv, set] = useState("");
  const [result, show] = useState<{ items: Stock[]; errors: string[] }>();
  const [busy, lock] = useState(false);
  function change(value: string) {
    set(value);
    show(undefined);
  }
  return (
    <div className="material-tools">
      <p>
        Paste comma-separated stock data or select a UTF-8 file. Use g/cm³,
        µm/(m·K) and USD. Empty prices stay unknown.
      </p>
      <button disabled={busy} onClick={() => change(template)}>
        Load example CSV
      </button>
      <button disabled={busy} onClick={() => change(offers)}>Load supplier example</button>
      <label>
        Choose CSV (100 KB maximum)
        <input
          type="file"
          accept=".csv,text/csv"
          disabled={busy}
          onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            change("");
            lock(true);
            try {
              if (file.size > 100000) throw Error("File exceeds 100 KB");
              change(
                new TextDecoder("utf-8", { fatal: true }).decode(
                  await file.arrayBuffer(),
                ),
              );
            } catch (error) {
              show({ items: [], errors: [String(error)] });
            } finally {
              lock(false);
            }
          }}
        />
      </label>
      <textarea
        aria-label="CSV data"
        disabled={busy}
        rows={6}
        value={csv}
        maxLength={100000}
        placeholder={template.split("\n")[0]}
        onChange={(e) => change(e.target.value)}
      />
      <button
        disabled={busy || !csv.trim()}
        onClick={async () => {
          lock(true);
          try {
            show(await post("catalog/preview", { text: csv, existing }));
          } catch (error) {
            show({ items: [], errors: [String(error)] });
          } finally {
            lock(false);
          }
        }}
      >
        Preview rows
      </button>
      {result && (
        <>
          {result.errors.map((error, i) => (
            <p role="alert" key={i}>
              {error}
            </p>
          ))}
          {result.items.map((s) => (
            <div className="grade" key={s.name}>
              <div>
                <b>{s.name}</b>
                <small>
                  {s.density_g_cm3} g/cm³ · CTE {s.cte_um_mk ?? "unknown"} ·{" "}
                  {s.price_usd == null ? "Unpriced" : "$" + s.price_usd}
                </small>
                <small>
                  {s.pack && <>Bar {s.pack.bar_length_mm} mm · minimum {s.pack.minimum_packs} packs · </>}
                  {s.source} · {s.provenance?.supplier ?? "No supplier"}
                </small>
              </div>
            </div>
          ))}
          <button
            className="primary submit"
            disabled={busy || !!result.errors.length || !result.items.length}
            onClick={() => add(result.items)}
          >
            Import {result.items.length} materials
          </button>
        </>
      )}
    </div>
  );
}

export function readSpecification(
  form: FormData,
): NonNullable<Stock["specification"]> {
  const low = form.getAll("low"),
    high = form.getAll("high");
  return {
    basis: form.get("basis") === "atomic" ? "atomic" : "mass",
    bands: form.getAll("component").map((value, i) => ({
      name: String(value).trim(),
      low: Number(low[i]),
      high: Number(high[i]),
    })),
    balance: String(form.get("balance") ?? "").trim() || null,
  };
}

export function Intervals({ initial }: { initial: Stock["specification"] }) {
  const [rows, set] = useState(initial?.bands.map((_, i) => i) ?? [0]);
  const [next, advance] = useState(rows.length);
  const [version, bump] = useState(0);
  const [hint, preview] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    preview("");
    const form = box.current?.closest("form");
    if (!form) return;
    const data = new FormData(form);
    if (
      ["component", "low", "high"].some((key) =>
        data.getAll(key).some((v) => !String(v).trim()),
      )
    )
      return;
    const ctrl = new AbortController();
    const task = setTimeout(async () => {
      try {
        const bounds = await post<NonNullable<Row["composition_bounds"]>>(
          "catalog/bounds",
          readSpecification(data),
          ctrl.signal,
        );
        if (!ctrl.signal.aborted)
          preview(
            bounds
              .map((b) => b.name + " " + b.low + "–" + b.high + "%")
              .join(" · "),
          );
      } catch (error) {
        if (!ctrl.signal.aborted) preview(String(error));
      }
    }, 160);
    return () => {
      ctrl.abort();
      clearTimeout(task);
    };
  }, [rows, version]);
  return (
    <div
      ref={box}
      className="material-tools"
      onInput={() => bump((v) => v + 1)}
    >
      <label>
        Percentage basis
        <select name="basis" defaultValue={initial?.basis}>
          <option value="mass">Mass %</option>
          <option value="atomic">Atomic %</option>
        </select>
      </label>
      <p>
        Specify limits for each component. A balance element fills the remaining
        percentage.
      </p>
      {rows.map((i) => {
        const part = initial?.bands[i];
        return (
          <div className="mix" key={i}>
            <label>
              Element
              <input
                name="component"
                list="elements"
                required
                maxLength={80}
                defaultValue={part?.name}
              />
            </label>
            <label>
              Min %
              <input
                type="number"
                name="low"
                min="0"
                max="100"
                step="any"
                required
                defaultValue={part?.low}
              />
            </label>
            <label>
              Max %
              <input
                type="number"
                name="high"
                min="0"
                max="100"
                step="any"
                required
                defaultValue={part?.high}
              />
            </label>
            <button
              aria-label="Remove range"
              type="button"
              disabled={rows.length === 1}
              onClick={() => set(rows.filter((j) => j !== i))}
            >
              ×
            </button>
          </div>
        );
      })}
      <button
        type="button"
        disabled={rows.length >= 50}
        onClick={() => {
          set([...rows, next]);
          advance(next + 1);
        }}
      >
        Add range
      </button>
      <label>
        Balance element (optional)
        <input
          list="elements"
          name="balance"
          maxLength={80}
          defaultValue={initial?.balance ?? ""}
        />
      </label>
      <p aria-live="polite">{hint}</p>
    </div>
  );
}

export function readThermal(form: FormData, glass?: string): Stock["thermal"] {
  if (!form.has("has_thermal")) return null;
  const values = {
    conductivity_w_mk: Number(form.get("conductivity")),
    heat_capacity_j_kgk: Number(form.get("cp")),
    temperature_c: Number(form.get("thermal_c")),
    reference: String(form.get("thermal_ref") ?? "").trim(),
  };
  if (!glass) return values;
  const basis = form.get("basis") as NonNullable<Stock["thermal"]>["basis"];
  return { ...values, glass, basis };
}

export function ThermalFields({ initial, glass }: { initial: Stock["thermal"]; glass?: string }) {
  const [active, enable] = useState(Boolean(initial));
  return (
    <>
      <label className="trace-toggle">
        <input
          type="checkbox"
          name="has_thermal"
          checked={active}
          onChange={(e) => enable(e.target.checked)}
        />
        Add thermal properties
      </label>
      {active && (
        <fieldset className="trace-record">
          <legend>Thermal diffusivity</legend>
          {glass && <label>Thermal data source type
            <select name="basis" required defaultValue={initial?.basis ?? ""}>
              <option value="">Choose a source type</option>
              <option value="measurement">Measurement</option>
              <option value="datasheet">Datasheet</option>
              <option value="simulation">Simulation</option>
              <option value="model">Model</option>
              <option value="design">Design assumption</option>
              <option value="example">Synthetic example</option>
            </select>
          </label>}
          <p>
            Use density, conductivity and specific heat at the same temperature
            and in the same material condition.
          </p>
          <label>
            Conductivity (W/m·K)
            <input
              required
              name="conductivity"
              type="number"
              step="any"
              min="0.000001"
              max="1000000"
              defaultValue={initial?.conductivity_w_mk}
            />
          </label>
          <label>
            Specific heat (J/kg·K)
            <input
              required
              name="cp"
              type="number"
              step="any"
              min="0.000001"
              max="1000000"
              defaultValue={initial?.heat_capacity_j_kgk}
            />
          </label>
          <label>
            Reference temperature (°C)
            <input
              required
              name="thermal_c"
              type="number"
              step="any"
              min="-273.15"
              max="10000"
              defaultValue={initial?.temperature_c}
            />
          </label>
          <label>
            Thermal source
            <input
              required
              name="thermal_ref"
              pattern=".*\S.*"
              maxLength={80}
              defaultValue={initial?.reference}
            />
          </label>
        </fieldset>
      )}
    </>
  );
}

export function Evidence({
  stock,
  row,
  replace,
}: {
  stock: Stock;
  row?: Row;
  replace: (s: Stock) => void;
}) {
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  const token = useRef<HTMLInputElement>(null);
  const [log, showLog] = useState<{created: string; review: NonNullable<Stock["review"]>}[]>();
  function takeToken() {
    const value = token.current?.value.trim();
    if (token.current) token.current.value = "";
    return value;
  }
  const t = stock.thermal;
  return (
    <div className="material-tools">
      {stock.optics && <details>
        <summary>Supplemental thermal data for {stock.name}</summary>
        <form onSubmit={event => {
          event.preventDefault();
          const thermal = readThermal(new FormData(event.currentTarget), stock.name);
          replace({ ...stock, thermal });
        }}>
          <p>The glass catalog stays unchanged. These values and their source belong to this copy of {stock.name}.
            Clearing the checkbox and applying removes the supplement.</p>
          <ThermalFields initial={t} glass={stock.name} />
          <button>Apply thermal data</button>
        </form>
      </details>}
      {t && (
        <section className="trace-record">
          <h3>Thermal properties at {t.temperature_c} °C</h3>
          <p>
            {t.conductivity_w_mk} W/(m·K) · {t.heat_capacity_j_kgk} J/(kg·K)
          </p>
          <p>
            Diffusivity · {row?.diffusivity_m2_s?.toPrecision(5) ?? "—"} m²/s
          </p>
          {t.glass && <p>Supplemental {t.basis} · {t.glass}</p>}
          <p>{t.reference}</p>
        </section>
      )}
      <TraceSummary stock={stock} row={row} />
      {stock.provenance && (
        <details>
          <summary>Source review · {row?.review_status ?? "pending"}</summary>
          {stock.review && (
            <p>
              Recorded {stock.review.recorded} · {stock.review.author} reviewed
              by {stock.review.reviewer} · {stock.review.decision} ·{" "}
              {stock.review.notes}<br />
              {row?.review_authenticated ? "Authenticated reviewer" :
                stock.review.event_id ? "Authentication no longer current" : "Self-reported reviewer"}
            </p>
          )}
          <p>
            With reviewer authentication configured, enter your reviewer ID and token.
            Otherwise leave the token blank for a self-reported decision.
            Save a version to retain the reviewed stock.
          </p>
          <label>Reviewer token
            <input ref={token} type="password" autoComplete="off" />
          </label>
          <button type="button" disabled={busy} onClick={async () => {
            lock(true);
            warn("");
            showLog(undefined);
            try {
              showLog(await post<NonNullable<typeof log>>("catalog/reviews", stock, undefined, takeToken()));
            } catch (err) { warn(String(err)); } finally { lock(false); }
          }}>Load authenticated history</button>
          {log && <p>{log.length} decisions for these exact stock values · latest 50</p>}
          {log?.map(item => <p key={item.review.event_id}>
            {item.created} · {item.review.author} reviewed by {item.review.reviewer}
            {" · "}{item.review.decision} · {item.review.notes}
          </p>)}
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const decision = Object.fromEntries(
                new FormData(e.currentTarget),
              );
              lock(true);
              try {
                replace(
                  await post<Stock>("catalog/review", { stock, decision }, undefined, takeToken()),
                );
              } catch (err) {
                warn(String(err));
              } finally {
                lock(false);
              }
            }}
          >
            <label>
              Data author
              <input required name="author" maxLength={80} />
            </label>
            <label>
              Reviewer
              <input required name="reviewer" maxLength={80} />
            </label>
            <label>
              Decision
              <select name="decision" required defaultValue="">
                <option value="" disabled>
                  Choose decision
                </option>
                <option value="accepted">Accept</option>
                <option value="disputed">Dispute</option>
              </select>
            </label>
            <label>
              Review notes
              <input required name="notes" maxLength={400} />
            </label>
            {error && <p role="alert">{error}</p>}
            <button disabled={busy}>Record review</button>
          </form>
        </details>
      )}
    </div>
  );
}
