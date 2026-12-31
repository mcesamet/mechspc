"use client";
import { Camera, CameraResult } from "./Camera";
import { Grade } from "./Grade";
import { ProjectFiles } from "./ProjectFiles";
import { Procurement } from "./Procurement";
import { Exchange } from "./Exchange";
import { TraceFields, traceData } from "./Traceability";
import type { Calibration } from "./instruments/calibration";
import type { Attachment } from "./instruments/acquisition";
import type { GridReference } from "./fields/reference";
import type { ProbeStudy } from "./instruments/openfoam";
import { LeanCheck } from "./LeanCheck";
import { useEffect, useState, useRef } from "react";
import {
  History,
  FolderOpen,
  Download,
  Bookmark,
  ChevronRight,
  Pencil,
  SlidersHorizontal,
  Activity,
  Layers3,
  Plus,
  CircleCheck,
  AlertTriangle,
  Info,
  X,
  RotateCcw,
  FlaskConical,
  Weight,
  MoveVertical,
  Wallet,
  ChevronDown,
} from "lucide-react";
import {
  readSpecification,
  readThermal,
  Evidence,
  ImportStock,
  Intervals,
  ThermalFields,
} from "./Materials";
import { CurvePanel, CurveEditor, readCurve } from "./Temperature";
import { StockLibrary } from "./StockLibrary";
import { Library, Spectrum } from "./Library";
import elements from "./elements.json";
import { Theme } from "./Theme";
import Radio, { type Scenario } from "./Radio";
import { missionDraft, type MissionDraft } from "./Mission";
import Instruments from "./instruments/Instruments";
import { RadioTower } from "lucide-react";
import Developer from "./Developer";
import { CodeXml, Box } from "lucide-react";
import Viewport from "./Viewport";
import {
  example,
  request,
  Design,
  Row,
  Result,
  Revision,
  Stock,
  Component,
} from "./design";

function Status({ row }: { row?: Row }) {
  if (!row) return <span>—</span>;
  const issue =
    row.drift_issue === "Outside CTE range"
      ? row.drift_issue
      : row.exceeded.length
        ? row.exceeded.join(", ") + " too high"
        : row.missing.length
          ? "Incomplete"
          : "Within limits";
  return (
    <span
      className={
        "status " +
        (row.exceeded.length ? "over" : row.missing.length ? "unknown" : "")
      }
    >
      {row.exceeded.length ? (
        <AlertTriangle />
      ) : row.missing.length ? (
        <Info />
      ) : (
        <CircleCheck />
      )}
      {issue}
    </span>
  );
}

function number(n: number | null | undefined, digits = 2) {
  if (n == null) return "—";
  return n !== 0 && Math.abs(n) < 10 ** -digits
    ? n.toExponential(2)
    : n.toFixed(digits);
}

function Metric({
  title,
  value,
  unit,
  limit,
  icon,
}: {
  title: string;
  value?: number | null;
  unit: string;
  limit: number;
  icon: React.ReactNode;
}) {
  const ratio = value == null ? 0 : Math.abs(value) / limit;
  return (
    <div className={"metric " + (ratio > 1 ? "excess" : "")}>
      <div className="line">
        <span>
          {icon}
          {title}
        </span>
        <small>Limit {unit === "$" ? "$" + limit : limit + " " + unit}</small>
      </div>
      <strong>
        {value == null
          ? "—"
          : unit === "$"
            ? "$" + number(value)
            : number(value, unit === "g" ? 2 : Math.abs(value) < 1 ? 3 : 1)}
      </strong>{" "}
      {unit !== "$" && <em>{unit}</em>}
      <div className="track">
        <div style={{ width: Math.min(100, ratio * 100) + "%" }} />
      </div>
    </div>
  );
}

const properties = [
  ["density", "Density", "g/cm³"],
  ["expansion", "Expansion", "µm/(m·K)"],
] as const;

function MeasurementFields({
  initial,
  curved,
}: {
  initial?: Stock;
  curved: boolean;
}) {
  return properties.map(([key, label, unit]) => {
    const value = initial?.provenance?.[key];
    return (
      <details key={key}>
        <summary>
          {label} evidence <ChevronDown />
        </summary>
        <p>Optional. Supply all starred fields when recording a measurement.</p>
        {(
          [
            ["citation", "Source, revision and page *"],
            ["method", "Measurement method *"],
            ["conditions", "Test conditions *"],
            ["license", "License or usage terms *"],
            ["direction", "Material direction"],
          ] as const
        ).map(([field, title]) => (
          <label key={field}>
            {title}
            <input
              name={key + "_" + field}
              maxLength={80}
              defaultValue={value?.[field] ?? ""}
            />
          </label>
        ))}
        <label>
          Standard uncertainty ({unit})
          <input
            disabled={curved && key === "expansion"}
            name={key + "_u"}
            type="number"
            min="0"
            step="any"
            defaultValue={value?.standard_uncertainty ?? ""}
          />
        </label>
        {key === "expansion" && (
          <p>
            Use this field for constant CTE, or supply uncertainty per point for
            a curve.
          </p>
        )}
      </details>
    );
  });
}

function Mixture({
  onAdd,
  names,
  initial,
}: {
  initial?: Stock;
  onAdd: (s: Stock) => void;
  names: string[];
}) {
  const [curved, enableCurve] = useState(Boolean(initial?.curve));
  const [ranges, setRanges] = useState(Boolean(initial?.specification));
  const [record, setRecord] = useState(Boolean(initial?.provenance));
  const [mix, update] = useState<Component[]>(initial?.composition ?? []);
  const [error, setError] = useState("");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const text = (key: string) => String(form.get(key) ?? "").trim();
        function measurement(key: string) {
          const get = (field: string) => text(key + "_" + field);
          const fields = [
            "citation",
            "method",
            "conditions",
            "license",
            "direction",
            "u",
          ];
          if (!fields.some(get)) return null;
          return {
            citation: get("citation"),
            method: get("method"),
            conditions: get("conditions"),
            license: get("license"),
            direction: get("direction") || null,
            standard_uncertainty: get("u") ? Number(get("u")) : null,
          };
        }
        let curve = null;
        if (curved) {
          try {
            curve = readCurve(form);
          } catch (error) {
            return setError((error as Error).message);
          }
        }
        const stock: Stock = {
          curve,
          thermal: readThermal(form),
          readings: initial?.readings,
          selections: initial?.selections,
          identity: initial?.identity,
          polymer: initial?.polymer,
          pack: initial?.pack,
          review: initial?.review,
          library_origin: initial?.library_origin,
          specification: ranges ? readSpecification(form) : null,
          name: text("name"),
          density_g_cm3: Number(text("density")),
          cte_um_mk: text("cte") ? Number(text("cte")) : null,
          price_usd: text("price") ? Number(text("price")) : null,
          min_c: text("min") ? Number(text("min")) : null,
          max_c: text("max") ? Number(text("max")) : null,
          end_cte: text("end") ? Number(text("end")) : null,
          source: text("source"),
          provenance: record
            ? {
                ...traceData(form),
                density: measurement("density"),
                expansion: measurement("expansion"),
                grade: text("grade"),
                condition: text("condition"),
                reference: text("reference"),
                supplier: text("supplier") || null,
                lot: text("lot") || null,
                quote_date: text("quote_date") || null,
                quote_valid_until: text("quote_valid_until") || null,
              }
            : null,
          composition: ranges ? [] : mix,
        };
        if (names.some((n) => n.toLowerCase() === stock.name.toLowerCase()))
          return setError("Choose a unique material name");
        request("compare", { ...example, stocks: [stock] })
          .then(() => onAdd(stock))
          .catch((e) => setError(e.message));
      }}
    >
      <p>
        Use values for a specific grade. Leave unknown price or expansion blank.
      </p>
      <label>
        Material name
        <input
          required
          maxLength={80}
          defaultValue={initial?.name}
          name="name"
          placeholder="Grade and condition"
        />
      </label>
      <label>
        Density (g/cm³)
        <input
          required
          type="number"
          name="density"
          defaultValue={initial?.density_g_cm3}
          step="any"
          min="0.000001"
        />
      </label>
      <label className="trace-toggle">
        <input
          type="checkbox"
          checked={curved}
          onChange={(e) => enableCurve(e.target.checked)}
        />
        Use temperature curve
      </label>
      {curved ? (
        <CurveEditor initial={initial?.curve} />
      ) : (
        <>
          <label>
            Expansion (µm/m·K)
            <input
              type="number"
              name="cte"
              defaultValue={initial?.cte_um_mk ?? ""}
              step="any"
            />
          </label>
          <details>
            <summary>
              Temperature range & linear CTE <ChevronDown />
            </summary>
            <p>
              Enter both bounds to limit validity. For a linear curve, use the
              expansion field above for the lower bound and enter the upper
              coefficient here.
            </p>
            <label>
              Minimum (°C)
              <input
                name="min"
                type="number"
                step="any"
                defaultValue={initial?.min_c ?? ""}
              />
            </label>
            <label>
              Maximum (°C)
              <input
                name="max"
                type="number"
                step="any"
                defaultValue={initial?.max_c ?? ""}
              />
            </label>
            <label>
              Upper CTE (µm/m·K)
              <input
                name="end"
                type="number"
                step="any"
                defaultValue={initial?.end_cte ?? ""}
              />
            </label>
          </details>
        </>
      )}
      <label>
        Stock price ($)
        <input
          type="number"
          name="price"
          defaultValue={initial?.price_usd ?? ""}
          min="0"
          step="any"
        />
      </label>
      <label>
        Source and test conditions
        <input
          name="source"
          required={record}
          defaultValue={initial?.source}
          maxLength={300}
          placeholder="Datasheet, temperature range, quote date"
        />
      </label>
      <label className="trace-toggle">
        <input
          type="checkbox"
          checked={record}
          disabled={Boolean(initial?.review)}
          onChange={(e) => setRecord(e.target.checked)}
        />
        Include a traceable stock record
      </label>
      {record && (
        <fieldset className="trace-record">
          <legend>Material identity</legend>
          <p>
            Enter the source above. A lot needs a supplier. A dated quote also
            needs a price.
          </p>
          {(
            [
              ["grade", "Commercial grade", true],
              ["condition", "Treatment or condition", true],
              ["reference", "Document revision and page", true],
              ["supplier", "Supplier", false],
              ["lot", "Batch or lot", false],
              ["quote_date", "Quote date", false],
              ["quote_valid_until", "Valid through", false],
            ] as const
          ).map(([key, title, required]) => (
            <label key={key}>
              {title}
              {required ? " *" : ""}
              <input
                name={key}
                type={key.startsWith("quote_") ? "date" : "text"}
                required={required}
                maxLength={80}
                defaultValue={initial?.provenance?.[key] ?? ""}
              />
            </label>
          ))}
          <TraceFields source={initial?.provenance} />
          <MeasurementFields initial={initial} curved={curved} />
        </fieldset>
      )}
      {!curved && <ThermalFields initial={initial?.thermal} />}
      <h3>Composition</h3>
      <label className="trace-toggle">
        <input
          type="checkbox"
          checked={ranges}
          onChange={(e) => setRanges(e.target.checked)}
        />
        Use composition ranges
      </label>
      {!ranges && (
        <p>
          Choose an element symbol to fill its standard molar mass. Adjust for
          your sample if needed.
        </p>
      )}
      <datalist id="elements">
        {Object.keys(elements).map((symbol) => (
          <option key={symbol} value={symbol} />
        ))}
      </datalist>
      {ranges ? (
        <Intervals initial={initial?.specification} />
      ) : (
        <>
          {mix.map((item, i) => (
            <div className="mix" key={i}>
              {(["name", "mass_pct", "molar_g_mol"] as const).map((key, k) => (
                <label key={key}>
                  {["Element", "Mass %", "g/mol"][k]}
                  <input
                    required
                    type={k ? "number" : "text"}
                    step="any"
                    list={k ? undefined : "elements"}
                    value={item[key]}
                    onChange={(e) =>
                      update(
                        mix.map((m, j) =>
                          i === j
                            ? {
                                ...m,
                                ...(!k &&
                                Object.hasOwn(elements, e.target.value)
                                  ? {
                                      molar_g_mol:
                                        elements[
                                          e.target
                                            .value as keyof typeof elements
                                        ],
                                    }
                                  : {}),
                                [key]: k
                                  ? e.target.value === ""
                                    ? ""
                                    : Number(e.target.value)
                                  : e.target.value,
                              }
                            : m,
                        ),
                      )
                    }
                  />
                </label>
              ))}
              <button
                type="button"
                title="Remove"
                onClick={() => update(mix.filter((_, j) => i !== j))}
              >
                <X />
              </button>
            </div>
          ))}
          <button
            type="button"
            onClick={() =>
              update([...mix, { name: "", mass_pct: 0, molar_g_mol: 0 }])
            }
          >
            <Plus />
            Add element
          </button>
        </>
      )}
      {initial?.review && (
        <p>
          Editing reviewed values makes the source review stale until checked
          again.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <button className="primary submit">
        {initial ? "Update material" : "Add to comparison"}
      </button>
    </form>
  );
}

export default function Page() {
  const [view, setView] = useState<"workbench" | "radio" | "developer" | "instruments">(
    "workbench",
  );
  const [d, set] = useState<Design>(example);
  const [calibration, setCalibration] = useState<Calibration>();
  const [attached, attach] = useState<Attachment>();
  const [probes, attachProbes] = useState<ProbeStudy>();
  const [grid, linkGrid] = useState<GridReference>();
  const [radio, setRadio] = useState<Scenario>();
  const [mission, editMission] = useState<MissionDraft>();
  const [generation, resetViews] = useState(0);
  const dimensions = useRef<
    Partial<Record<Design["shape"], { inner_mm: number; length_mm: number }>>
  >({});
  function changeShape(shape: Design["shape"]) {
    dimensions.current[d.shape] = {
      inner_mm: d.inner_mm,
      length_mm: d.length_mm,
    };
    return {
      shape,
      camera: undefined,
      ...(dimensions.current[shape] ?? {
        inner_mm: shape === "window" ? 0 : d.outer_mm * 0.8,
        length_mm: shape === "window" ? 2 : 20,
      }),
      name: ["Camera spacer", "Camera window"].includes(d.name)
        ? "Camera " + shape
        : d.name,
    };
  }
  const [calculation, calculate] = useState<{
    design: Design;
    result?: Result;
    error?: string;
  }>();
  const [modal, open] = useState("");
  const [registerRevision, setRegisterRevision] = useState<string>();
  const [history, list] = useState<Revision[]>([]);
  const [message, notice] = useState("");
  const [busy, pending] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const update = (change: Partial<Design>) => {
    set({ ...d, ...change });
    notice("");
  };
  const result = calculation?.design === d ? calculation.result : undefined;
  const error = calculation?.design === d ? calculation.error : undefined;
  const stock = d.stocks[d.selected],
    row = result?.rows[d.selected];
  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(
      () =>
        request("compare", d, controller.signal)
          .then((result) => calculate({ design: d, result }))
          .catch((e) => {
            if (!controller.signal.aborted)
              calculate({ design: d, error: e.message });
          }),
      120,
    );
    return () => {
      clearTimeout(timeout);
      controller.abort();
    };
  }, [d]);
  useEffect(() => {
    if (modal) dialog.current?.showModal();
    else dialog.current?.close();
  }, [modal]);
  async function save() {
    pending(true);
    try {
      await request("revisions", d);
      notice("Revision saved");
    } catch (e) {
      notice(String(e));
    } finally {
      pending(false);
    }
  }
  async function revisions() {
    try {
      const [saved, register] = await Promise.all([
        request("revisions"),
        request("equations").catch(() => undefined),
      ]);
      setRegisterRevision(register?.revision);
      list(saved);
      open("Saved revisions");
    } catch {
      notice("Could not retrieve history");
    }
  }
  function download(data: object) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    link.download = "mechspc-design.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  function field(
    key: Exclude<
      keyof Design,
      | "camera"
      | "bench"
      | "humidity_pct"
      | "quantity"
      | "source_link"
      | "last_lab_import"
      | "purchase_date"
      | "require_review"
      | "name"
      | "stocks"
      | "selected"
      | "shape"
    >,
    label: string,
    unit: string,
  ) {
    return (
      <label className="field">
        {label}
        <span>
          <input
            aria-label={label}
            type="number"
            step="any"
            value={Number.isFinite(d[key]) ? d[key] : ""}
            onChange={(e) => update({ [key]: e.target.valueAsNumber })}
          />
          {unit}
        </span>
      </label>
    );
  }
  return (
    <>
      <header>
        <nav>
          <div className="logo">
            <svg viewBox="0 0 42 36" width="38">
              <path
                fill="currentColor"
                d="M0 30 14 5h8L8 30zm12 0L26 5h8L20 30zm12 0 9-16 8 16z"
              />
            </svg>
            mechspc
          </div>
          <span className="divider" />
          <div className="workspace-nav">
            <button
              aria-pressed={view === "workbench"}
              onClick={() => setView("workbench")}
            >
              <Box />
              Workbench
            </button>
            <button
              aria-pressed={view === "radio"}
              onClick={() => setView("radio")}
            >
              <RadioTower />
              Radio & power
            </button>
            <button
              aria-pressed={view === "instruments"}
              onClick={() => setView("instruments")}
            >
              <Activity />
              Instruments
            </button>
            <button
              aria-pressed={view === "developer"}
              onClick={() => setView("developer")}
            >
              <CodeXml />
              Developer
            </button>
          </div>
          <div className="right">
            <Theme />
            <button className="plain projects-toggle" title="Project files" aria-label="Project files"
              onClick={() => open("Project files")}><FolderOpen />Project files</button>
            {view !== "radio" && view !== "instruments" && (
              <>
                <button className="plain" onClick={revisions}>
                  <History />
                  History
                </button>
                <button
                  className="primary"
                  disabled={!result || busy}
                  onClick={save}
                >
                  <Bookmark />
                  {busy ? "Saving…" : "Save revision"}
                </button>
              </>
            )}
          </div>
        </nav>
      </header>
      <main>
        {view === "instruments" ? <Instruments key={generation} attached={attached} onAttach={a => { attach(a); setCalibration(undefined); }}
          calibration={calibration} onCalibration={setCalibration}
          probes={probes} onProbes={attachProbes} grid={grid} onGrid={linkGrid} /> : view === "radio" ? (
          <Radio key={generation} design={d} scenario={radio} restoreLocal={generation === 0} update={setRadio}
            mission={mission} editMission={editMission}
            apply={next=>{dimensions.current={};set(next);}}/>
        ) : view === "developer" ? (
          <Developer
            design={d}
            error={error}
            apply={(design) => {
              dimensions.current = {};
              set(design);
              notice("Draft updated");
              setView("workbench");
            }}
          />
        ) : (
          <>
            <div className="intro">
              <div>
                <div className="crumb">
                  Workbench <ChevronRight /> Optical assemblies
                </div>
                <h1>
                  {d.name}
                  <button
                    className="plain"
                    title="Rename design"
                    onClick={() => open("Rename design")}
                  >
                    <Pencil />
                  </button>
                </h1>
              </div>
              <div className="actions">
                <span role="status">{message}</span>
                <button onClick={() => open("Exchange")}>Exchange</button>
                <button
                  title="Reset to example"
                  onClick={() => open("Reset design")}
                >
                  <RotateCcw />
                  Reset
                </button>
                <button
                  disabled={!result}
                  onClick={() => download({ design: d, result })}
                >
                  <Download />
                  Export JSON
                </button>
              </div>
            </div>
            <section className="grid">
              <div className="panel params">
                <h2>
                  <SlidersHorizontal />
                  Parameters
                </h2>
                <div className="mode">
                  {(["spacer", "window"] as const).map((shape) => (
                    <button
                      key={shape}
                      aria-pressed={d.shape === shape}
                      onClick={() => {
                        if (shape !== d.shape) update(changeShape(shape));
                      }}
                    >
                      {shape === "window" ? "Window" : "Spacer"}
                    </button>
                  ))}
                </div>
                {field("outer_mm", "Outer diameter", "mm")}
                {d.shape === "spacer" &&
                  field("inner_mm", "Inner diameter", "mm")}
                {field(
                  "length_mm",
                  d.shape === "window" ? "Thickness" : "Length",
                  "mm",
                )}
                <h3>Environment</h3>
                {field("start_c", "Start temperature", "°C")}
                {field("delta_k", "Temperature change", "K")}
                <div className="thermal">
                  End temperature ·{" "}
                  {Number.isFinite(d.start_c + d.delta_k)
                    ? number(d.start_c + d.delta_k, 1)
                    : "—"}{" "}
                  °C
                </div>
                <details>
                  <summary>
                    Design limits & costs <ChevronDown />
                  </summary>
                  {field("mass_limit_g", "Mass limit", "g")}
                  {field("movement_limit_um", "Drift limit", "µm")}
                  {field("budget_usd", "Budget", "$")}
                  {field("shared_usd", "Shared costs", "$")}
                  <label className="field">
                    Purchase date
                    <input
                      type="date"
                      aria-label="Purchase date"
                      value={d.purchase_date ?? ""}
                      onChange={(e) =>
                        update({ purchase_date: e.target.value || null })
                      }
                    />
                  </label>
                  <p>
                    Set a date to require valid supplier quotes. Leave blank for
                    estimates. Quotes with an expiry always need a purchase
                    date.
                  </p>
                  <label className="review-switch">
                    <input
                      type="checkbox"
                      checked={d.require_review ?? false}
                      onChange={(e) =>
                        update({ require_review: e.target.checked })
                      }
                    />
                    Require accepted source review
                  </label>
                </details>
              </div>
              <Viewport
                outer={d.outer_mm}
                inner={d.inner_mm}
                length={d.length_mm}
                material={d.selected}
                glass={!!stock.optics}
              />
              <div className="panel results">
                <h2>
                  <Activity />
                  Analysis
                </h2>
                <div className="line material">
                  <b>{stock.name}</b>
                  <Status row={row} />
                </div>
                {row?.identity_report && <small className="gap">
                  {row.identity_report.key} · {row.identity_report.name} {row.identity_report.grade}
                  {row.identity_report.tg_margin_k != null && <> · Tg margin {number(row.identity_report.tg_margin_k)} K</>}
                </small>}
                <button className="link" onClick={()=>open("Camera and bench")}>Camera and bench</button>
                <CameraResult row={row}/>
                {!stock.optics && <button className="link" onClick={() => open("Identity and grade")}>Identity and grade</button>}
                {row?.diffusivity_m2_s != null && (
                  <small className="gap">
                    Thermal diffusivity · {row.diffusivity_m2_s.toPrecision(4)}{" "}
                    m²/s at{" "}
                    {row.curve_result?.end_c ?? stock.thermal?.temperature_c} °C
                    {stock.thermal?.glass && <> · supplemental {stock.thermal.basis}</>}
                  </small>
                )}
                {row && (row.mass_u_g != null || row.movement_u_um != null) && (
                  <small className="gap">
                    Material uncertainty (1σ) · Mass{" "}
                    {row.mass_u_g == null
                      ? "unknown"
                      : row.mass_u_g.toPrecision(4) + " g"}{" "}
                    · Drift{" "}
                    {row.movement_u_um == null
                      ? "unknown"
                      : row.movement_u_um.toPrecision(4) + " µm"}
                  </small>
                )}
                {row?.missing.length ? (
                  <small className="gap">
                    Missing · {row.missing.join(", ")}{" "}
                    {stock.optics && row.missing.includes("Cost") && (
                      <button onClick={() => open("Material evidence")}>
                        Set price
                      </button>
                    )}
                  </small>
                ) : null}
                {error ? (
                  <p role="alert">{error}</p>
                ) : (
                  <>
                    <Metric
                      title="Mass"
                      icon={<Weight />}
                      value={row?.mass_g}
                      unit="g"
                      limit={d.mass_limit_g}
                    />
                    <Metric
                      title="Axial drift"
                      icon={<MoveVertical />}
                      value={row?.movement_um}
                      unit="µm"
                      limit={d.movement_limit_um}
                    />
                    {row?.curve_result && (
                      <small className="gap">
                        Peak drift · {number(row.peak_um, 3)} µm at{" "}
                        {row.curve_result.peak_c.toPrecision(5)} °C
                      </small>
                    )}
                    <Metric
                      title={(d.quantity ?? 1) > 1 ? "Batch cost · " + d.quantity + " parts" : "Build cost"}
                      icon={<Wallet />}
                      value={row?.cost_usd}
                      unit="$"
                      limit={d.budget_usd}
                    />
                  </>
                )}
                <button
                  className="link"
                  onClick={() => open("Calculation details")}
                >
                  <Info />
                  Calculation details
                  <ChevronRight />
                </button>
                {row && <LeanCheck design={d} />}
              </div>
            </section>
            {stock.curve && (
              <CurvePanel
                stock={stock}
                row={row}
                start={d.start_c}
                end={d.start_c + d.delta_k}
              />
            )}
            {d.shape === "window" && <Spectrum stock={stock} row={row} />}
            <section className="panel compare">
              <div className="line">
                <h2>
                  <Layers3 />
                  Material comparison
                </h2>
                <div className="actions">
                  <button onClick={() => open("Procurement")}>Procurement</button>
                  <button onClick={() => open("Material library")}>
                    Material library
                  </button>
                  <button
                    disabled={d.stocks.length >= 30}
                    onClick={() => open("Import CSV")}
                  >
                    Import CSV
                  </button>
                  <button
                    disabled={d.stocks.length >= 30}
                    onClick={() => open("Glass library")}
                  >
                    <FlaskConical />
                    Glass library
                  </button>
                  <button
                    disabled={d.stocks.length >= 30}
                    onClick={() => open("Add material")}
                  >
                    <Plus />
                    Add material
                  </button>
                </div>
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "Material",
                        "Density (g/cm³)",
                        "CTE (µm/m·K)",
                        "Mass (g)",
                        "Drift (µm)",
                        ...(d.shape === "window" ? ["F–C (µm)"] : []),
                        "Build cost",
                        "Status",
                        "",
                      ].map((t) => (
                        <th key={t}>{t || "Evidence"}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {d.stocks.map((item, i) => {
                      const current = result?.rows[i];
                      return (
                        <tr
                          key={item.name}
                          onClick={() => update({ selected: i })}
                          className={i === d.selected ? "selected" : ""}
                        >
                          <td>
                            <label>
                              <input
                                type="radio"
                                checked={i === d.selected}
                                name="material"
                                onChange={() => update({ selected: i })}
                              />
                              <i className={"sample s" + i} />
                              {item.name}
                            </label>
                          </td>
                          <td>{number(item.density_g_cm3)}</td>
                          <td>
                            {item.curve || item.end_cte != null
                              ? number(current?.mean_cte)
                              : (item.cte_um_mk ?? "—")}
                          </td>
                          <td>{number(current?.mass_g)}</td>
                          <td>
                            {number(
                              current?.movement_um,
                              d.shape === "window" ? 3 : 1,
                            )}
                          </td>
                          {d.shape === "window" && (
                            <td>{number(current?.optical?.spread_um)}</td>
                          )}
                          <td>
                            {current?.cost_usd != null
                              ? "$" + number(current.cost_usd)
                              : "—"}
                            <div>{current?.quote_status}</div>
                            {current?.procurement && <div>{"issue" in current.procurement
                              ? current.procurement.issue : current.procurement.purchased_packs + " packs"}</div>}
                          </td>
                          <td>
                            <Status row={current} />
                          </td>
                          <td>
                            <button
                              className="plain"
                              title={"Inspect " + item.name}
                              onClick={() => open("Material evidence")}
                            >
                              <FlaskConical />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <footer>
                <Info />
                Illustrative data and unverified inputs. For preliminary design
                only.
              </footer>
            </section>
          </>
        )}{" "}
      </main>
      <dialog ref={dialog} onCancel={() => open("")}>
        <div className="line">
          <h2>{modal}</h2>
          <button title="Close" onClick={() => open("")}>
            <X />
          </button>
        </div>
        {modal === "Project files" && <ProjectFiles design={d} radio={radio} mission={mission} attached={attached} calibration={calibration} probes={probes} grid={grid}
          apply={project => {
            if (project.design) { dimensions.current = {}; set(project.design); }
            if (project.design || project.radio) setRadio(project.radio);
            if (project.design) editMission(project.mission ? missionDraft(project.mission) : undefined);
            if (project.design || project.capture) { attach(project.capture); setCalibration(project.calibration); }
            if (project.design) { attachProbes(project.probes); linkGrid(project.grid); }
            resetViews(g => g + 1);
            setView(project.calibration || project.probes || project.grid ? "instruments" : project.mission || (project.radio && !project.design) ? "radio"
              : project.design ? "workbench" : "instruments");
            notice("Project inputs loaded");
            open("");
          }} />}
        {modal === "Camera and bench" && (
          <Camera design={d} apply={next=>{set(next);notice("Analysis applied to draft");open("");}}/>
        )}
        {modal === "Identity and grade" && (
          <Grade design={d} apply={next => { set(next); notice("Identity applied to draft"); open(""); }} />
        )}
        {modal === "Procurement" && (
          <Procurement design={d} apply={next => { set(next); notice("Order applied to draft"); open(""); }} />
        )}
        {modal === "Exchange" && (
          <Exchange design={d} row={row} apply={next => {
            dimensions.current = {};
            set(next);
            open("");
            notice("Imported into draft");
          }} />
        )}
        {modal === "Add material" && (
          <Mixture
            names={d.stocks.map((s) => s.name)}
            onAdd={(s) => {
              update({ stocks: [...d.stocks, s], selected: d.stocks.length });
              open("");
            }}
          />
        )}
        {modal === "Edit material" && (
          <Mixture
            initial={stock}
            names={d.stocks
              .filter((_, i) => i !== d.selected)
              .map((s) => s.name)}
            onAdd={(s) => {
              update({
                stocks: d.stocks.map((item, i) =>
                  i === d.selected ? s : item,
                ),
              });
              open("");
            }}
          />
        )}
        {modal === "Material library" && (
          <StockLibrary
            design={d}
            apply={(next, message) => {
              set(next);
              notice(message);
              open("");
            }}
          />
        )}
        {modal === "Import CSV" && (
          <ImportStock
            existing={d.stocks.map((s) => s.name)}
            add={(items) => {
              update({
                stocks: [...d.stocks, ...items],
                selected: d.stocks.length,
              });
              open("");
            }}
          />
        )}
        {modal === "Glass library" && (
          <Library
            names={d.stocks.map((s) => s.name.toLowerCase())}
            add={(item, windowMode) => {
              update({
                stocks: [...d.stocks, item],
                selected: d.stocks.length,
                ...(windowMode
                  ? { ...changeShape("window"), length_mm: 2 }
                  : {}),
              });
              open("");
            }}
          />
        )}
        {modal === "Material evidence" && (
          <>
            <h3>{stock.name}</h3>
            {stock.library_origin && (
              <p>
                Based on library version {stock.library_origin.version}. Draft
                edits stay local until saved.
              </p>
            )}
            <button onClick={() => open("Material library")}>
              Open material library
            </button>
            <p>{stock.source || "No source supplied"}</p>
            {stock.provenance && (
              <section className="trace-record">
                <h3>Builder-supplied record</h3>
                <p>
                  {stock.provenance.grade} · {stock.provenance.condition}
                </p>
                <p>Reference · {stock.provenance.reference}</p>
                {stock.provenance.supplier && (
                  <p>Supplier · {stock.provenance.supplier}</p>
                )}
                {stock.provenance.lot && <p>Lot · {stock.provenance.lot}</p>}
                {stock.provenance.quote_date && (
                  <p>
                    Quote · {stock.provenance.quote_date}
                    {stock.provenance.quote_valid_until &&
                      " through " + stock.provenance.quote_valid_until}
                  </p>
                )}
                {properties.map(([key, title, unit]) => {
                  const evidence = stock.provenance?.[key];
                  return (
                    evidence && (
                      <div key={key}>
                        <h3>{title} evidence</h3>
                        <p>
                          {evidence.citation} · {evidence.method}
                        </p>
                        <p>
                          {evidence.conditions} ·{" "}
                          {evidence.direction ?? "Direction unspecified"}
                        </p>
                        <p>Usage · {evidence.license}</p>
                        <p>
                          Standard uncertainty ·{" "}
                          {evidence.standard_uncertainty == null
                            ? "Unknown"
                            : evidence.standard_uncertainty + " " + unit}
                        </p>
                      </div>
                    )
                  );
                })}
              </section>
            )}
            <p>
              Density {stock.density_g_cm3} g/cm³ · CTE{" "}
              {stock.curve ? "measured curve" : (stock.cte_um_mk ?? "unknown")}{" "}
              µm/(m·K) · Stock{" "}
              {stock.price_usd == null ? "unpriced" : "$" + stock.price_usd}
            </p>
            <p>
              {stock.curve ? (
                <>
                  {stock.curve.points.length} measurements ·{" "}
                  {stock.curve.reference}
                </>
              ) : stock.min_c == null ? (
                "No validated temperature range supplied."
              ) : (
                <>
                  CTE range {stock.min_c} to {stock.max_c} °C.{" "}
                  {stock.end_cte != null
                    ? "Linear to " + stock.end_cte + " µm/(m·K)."
                    : "Constant mean coefficient."}
                </>
              )}{" "}
              {row?.drift_issue}
            </p>
            {stock.optics && (
              <>
                <p>
                  F {stock.optics.n_f} · d {stock.optics.n_d} · C{" "}
                  {stock.optics.n_c}
                </p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const price = new FormData(e.currentTarget).get("quote");
                    update({
                      stocks: d.stocks.map((s, i) =>
                        i === d.selected
                          ? { ...s, price_usd: price ? Number(price) : null }
                          : s,
                      ),
                    });
                    open("");
                  }}
                >
                  <label>
                    Local stock price ($)
                    <input
                      type="number"
                      name="quote"
                      step="any"
                      min="0"
                      max="10000000"
                      defaultValue={stock.price_usd ?? ""}
                    />
                  </label>
                  <button>Update price</button>
                </form>
              </>
            )}
            <Evidence
              stock={stock}
              row={row}
              replace={(item) => {
                update({
                  stocks: d.stocks.map((s, i) => (i === d.selected ? item : s)),
                });
                open("");
              }}
            />
            <h3>Composition</h3>
            {stock.specification ? (
              <>
                <p>
                  Feasible {stock.specification.basis} percentages · total 100%.
                  Limits are coupled.
                </p>
                {row?.composition_bounds?.map((b) => (
                  <p key={b.name}>
                    {b.name}
                    {b.name === stock.specification?.balance
                      ? " (balance)"
                      : ""}{" "}
                    · {b.low}–{b.high}%
                  </p>
                ))}
              </>
            ) : stock.composition.length ? (
              stock.composition.map((c) => (
                <p key={c.name}>
                  {c.name} · {c.mass_pct}% mass ·{" "}
                  {number(row?.atomic_pct[c.name])}% atomic
                </p>
              ))
            ) : (
              <p>No elemental composition supplied.</p>
            )}
            <p>
              Properties are unverified. Confirm grade, temperature range and
              measurement conditions independently.
            </p>
            {!stock.optics &&
              stock.source !== "Illustrative stock · Camera reference case" && (
                <button onClick={() => open("Edit material")}>
                  Edit material
                </button>
              )}
          </>
        )}
        {modal === "Calculation details" && (
          <>
            <p>
              Uniform temperature and free expansion. Measured curves integrate
              piecewise-linear CTE. Drift limits include intermediate peaks for
              these curves. Linear CTE curves use the interval midpoint
              coefficient. Catalog values are constant means over their stated
              range.
            </p>
            <h3>Volume · {number(result?.volume_mm3)} mm³</h3>
            <p>
              π × (outer diameter² − inner diameter², zero bore for windows) ×
              length / 4. Multiply by density and divide by 1,000 for grams.
            </p>
            <h3>Axial drift</h3>
            <p>
              Length × coefficient of thermal expansion (CTE) × temperature
              change / 1,000. The limit applies to absolute movement in
              micrometers.
            </p>
            <h3>Procurement · {d.quantity ?? 1} parts</h3>
            <p>
              Whole packs plus shipping, setup, machining per part and ${d.shared_usd} shared once.
              Without pack terms, one part assumes one pack plus shared costs.
              Open Procurement to compare offers. Limits use unrounded inputs.
              Missing data prevents a complete assessment.
            </p>
          </>
        )}
        {modal === "Saved revisions" && (
          <>
            {!history.length && (
              <p>Save your first revision to return to it here.</p>
            )}
            {history.map((r) => (
              <div className="revision" key={r.id}>
                <button
                  onClick={() => {
                    dimensions.current = {};
                    set({ ...example, ...r.design });
                    notice("Revision loaded");
                    open("");
                  }}
                >
                  {r.design.name} · {r.design.stocks[r.design.selected].name}
                  <small>{new Date(r.created).toLocaleString()}</small>
                  <small>Saved Lean check · {r.verification?.status ?? "unrecorded"}</small>
                  <small>
                    {!r.result.equation_register?.revision
                      ? "Equation revision unknown"
                      : !registerRevision
                        ? "Equation register unavailable"
                        : r.result.equation_register.revision === registerRevision
                          ? "Current equation revision"
                          : "Stale equation revision · load to recalculate"}
                  </small>
                </button>
                <button title="Download original" onClick={() => download(r)}>
                  <Download />
                </button>
              </div>
            ))}
          </>
        )}
        {modal === "Reset design" && (
          <>
            <p>
              Replace the current draft with the original example? Saved
              revisions will remain available.
            </p>
            <button
              onClick={() => {
                dimensions.current = {};
                set(example);
                notice("");
                open("");
              }}
            >
              Reset to example
            </button>
          </>
        )}
        {modal === "Rename design" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const name = String(
                new FormData(e.currentTarget).get("name"),
              ).trim();
              if (name) {
                update({ name });
                open("");
              }
            }}
          >
            <input
              aria-label="Design name"
              required
              maxLength={80}
              name="name"
              defaultValue={d.name}
            />
            <button className="submit primary">Rename</button>
          </form>
        )}
      </dialog>
    </>
  );
}
