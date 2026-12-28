"use client";
import { useEffect, useState } from "react";
import {
  Activity,
  BookOpen,
  Braces,
  ChevronRight,
  Download,
  Play,
  ScanLine,
  Terminal,
  ArrowUpRight,
  Network,
} from "lucide-react";
import { Design, Row, request } from "./design";
import { Research } from "./Research";
import { Study } from "./Study";
import Equations from "./Equations";
import { ArchitectureMap } from "./ArchitectureMap";

import { Audit, Context, file, fmt, post } from "./studyTools";
const views = [
  ["Feasibility", ScanLine],
  ["Parameter sweep", Activity],
  ["API console", Braces],
  ["Research", BookOpen],
  ["Equations", Braces],
  ["Architecture", Network],
] as const;
function verdict(row: Row) {
  return row.exceeded.length
    ? "Over limit"
    : row.missing.length
      ? "Incomplete"
      : "Within limits";
}
function AuditTable({ data, apply }: { data: Audit; apply: Context["apply"] }) {
  const {
    design: d,
    result: { rows },
  } = data;
  const eligible = rows.filter((r) => !r.exceeded.length && !r.missing.length);
  const frontier = eligible.filter((r) => !r.dominated_by.length);
  const units = ["g", "µm", "$"];
  const limits = [d.mass_limit_g, d.movement_limit_um, d.budget_usd];
  return (
    <>
      <div className="stats">
        {[
          ["Candidates", rows.length, "Materials in this design"],
          ["Within limits", eligible.length, "Complete data and no violations"],
          ["Pareto front", frontier.length, "No better eligible alternative"],
          [
            "Missing inputs",
            rows.filter((r) => r.missing.length).length,
            "Candidates with missing inputs",
          ],
        ].map(([label, count, note]) => (
          <div className="panel" key={label}>
            <small>{label}</small>
            <strong>{count}</strong>
            <small>{note}</small>
          </div>
        ))}
      </div>
      <section className="panel audit">
        <div className="line">
          <h2>Constraint margins</h2>
          <button
            onClick={() =>
              file(
                "feasibility.json",
                JSON.stringify(data, null, 2),
                "application/json",
              )
            }
          >
            <Download />
            Report
          </button>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Candidate",
                  "Mass · g",
                  "Drift · µm",
                  "Cost · USD",
                  "Decision",
                  "Trade-off",
                  "",
                ].map((t) => (
                  <th key={t}>{t || "Action"}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i}>
                  <td>
                    <b>{d.stocks[i].name}</b>
                    <small>
                      {d.stocks[i].optics?.vendor ??
                        (d.stocks[i].source.startsWith("Illustrative")
                          ? "Illustrative"
                          : "User input")}
                    </small>
                  </td>
                  {row.margins.map((m, k) => (
                    <td key={k} title={"Limit " + limits[k] + " " + units[k]}>
                      <b
                        className={
                          m === null ? "" : m < 0 ? "negative" : "positive"
                        }
                      >
                        {m !== null && m > 0 ? "+" : ""}
                        {fmt(m)}
                      </b>
                      <div className="marginbar">
                        <i
                          style={{
                            width:
                              Math.min(
                                50,
                                (Math.abs(m ?? 0) * 50) / limits[k],
                              ) + "%",
                          }}
                          className={m !== null && m < 0 ? "deficit" : ""}
                        />
                      </div>
                    </td>
                  ))}
                  <td>
                    <span
                      className={
                        "status " +
                        (row.exceeded.length
                          ? "over"
                          : row.missing.length
                            ? "unknown"
                            : "")
                      }
                    >
                      {verdict(row)}
                    </span>
                    <small>
                      {[
                        row.exceeded.length
                          ? "Over · " + row.exceeded.join(", ")
                          : "",
                        row.missing.length
                          ? "Missing · " + row.missing.join(", ")
                          : "",
                        row.drift_issue,
                      ]
                        .filter(Boolean)
                        .join(" / ")}
                    </small>
                  </td>
                  <td>
                    {row.exceeded.length || row.missing.length
                      ? "Excluded"
                      : row.dominated_by.length
                        ? "Dominated by " +
                          row.dominated_by
                            .map((j) => d.stocks[j].name)
                            .join(", ")
                        : "Pareto front"}
                  </td>
                  <td>
                    <button onClick={() => apply({ ...d, selected: i })}>
                      Inspect
                      <ChevronRight />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <footer>
          Margin = limit minus demand. Drift uses peak absolute movement for
          measured curves and absolute end movement otherwise. Bars show margin
          as a share of each limit, capped at ±100%.
        </footer>
      </section>
      <div className="notes">
        <section className="panel">
          <h2>How to read the Pareto front</h2>
          <p>
            A candidate is dominated if another eligible option has no greater
            mass, absolute drift or cost and improves at least one. Identical
            candidates tie. The comparison applies only to this finite list.
          </p>
        </section>
        <section className="panel">
          <h2>Scope of this screen</h2>
          <p>
            Required data and three limits determine eligibility. Optical
            quality, strength, material certification and supplier availability
            remain separate checks. Illustrative inputs can pass the numerical
            screen.
          </p>
        </section>
      </div>
    </>
  );
}

function Console({ design, apply }: Context) {
  const [text, setText] = useState(JSON.stringify(design, null, 2));
  const [validated, setValidated] = useState<{
    text: string;
    data: Audit;
  } | null>(null);
  const [status, setStatus] = useState("");
  const [running, run] = useState(false);
  const preview = validated?.text === text ? validated.data : null;
  function edit(t: string) {
    setText(t);
    setStatus("");
    setValidated(null);
  }
  async function validate() {
    run(true);
    setStatus("");
    setValidated(null);
    try {
      if (text.length > 1000000) throw Error("Maximum input size is 1 MB");
      const raw = JSON.parse(text);
      const data = await post<Audit>("inspect", raw?.design ?? raw);
      setValidated({ text, data });
    } catch (e) {
      setStatus(String(e));
    } finally {
      run(false);
    }
  }
  return (
    <>
      <section className="panel console">
        <div className="line">
          <h2>
            <Terminal />
            POST /api/inspect
          </h2>
          <div className="dev-actions">
            <button
              disabled={running}
              onClick={() => edit(JSON.stringify(design, null, 2))}
            >
              Reset input
            </button>
            <button className="primary" disabled={running} onClick={validate}>
              <Play />
              {running ? "Checking…" : "Validate & run"}
            </button>
          </div>
        </div>
        <p>
          Paste design JSON or a previous export. The solver recalculates
          results. Apply a validated draft to replace your current workbench
          inputs.
        </p>
        <div className="editors">
          <label>
            Request
            <textarea
              aria-label="Request JSON"
              spellCheck={false}
              disabled={running}
              value={text}
              onChange={(e) => edit(e.target.value)}
            />
          </label>
          <label>
            Response
            <textarea
              aria-label="Response JSON"
              readOnly
              value={preview ? JSON.stringify(preview.result, null, 2) : status}
              placeholder="Run a request to inspect calculated values."
            />
          </label>
        </div>
        <div className="line">
          <span role={status ? "alert" : undefined}>
            {status ||
              (preview
                ? "Validated · " + preview.result.solver
                : "No changes applied")}
          </span>
          <button
            disabled={!preview}
            onClick={() => preview && apply(preview.design)}
          >
            Apply to workbench
            <ChevronRight />
          </button>
        </div>
      </section>
      <section className="panel endpoints">
        <div className="line">
          <h2>API reference</h2>
          <a href="/api/schema" target="_blank" rel="noreferrer">
            OpenAPI schema <ArrowUpRight />
          </a>
        </div>
        {[
          "GET /api/health|Service and database health",
          "GET /api/equations|Equation register and verification references",
          "POST /api/verify|Selected design checks in Lean",
          "POST /api/verify-radio|Selected radio checks in Lean",
          "POST /api/verify-timing|Frozen interval checks in Lean",
          "GET /api/calculation-reviews/{evidence_id}|Recent arithmetic decisions",
          "POST /api/calculation-reviews|Authenticated approval or withdrawal",
          "POST /api/radio|Rust telemetry model (separate service)",
          "GET /api/radio/health|Rust service readiness",
          "GET /api/catalog|Glass reference records",
          "POST /api/compare|Calculate one design",
          "POST /api/inspect|Validate and evaluate margins",
          "POST /api/studies|Sweep a single parameter",
          "GET /api/revisions|Latest 50 saved snapshots",
          "POST /api/revisions|Persist a new revision",
        ].map((entry) => {
          const [path, desc] = entry.split("|");
          return (
            <div key={path}>
              <code>{path}</code>
              <span>{desc}</span>
            </div>
          );
        })}
      </section>
    </>
  );
}

export default function Developer({
  design,
  apply,
  error,
}: Context & { error?: string }) {
  const [tab, select] = useState(0);
  const [health, setHealth] = useState("Checking API");
  const [audit, setAudit] = useState<{
    design: Design;
    data?: Audit;
    error?: string;
  }>();
  useEffect(() => {
    const ctrl = new AbortController();
    async function ping() {
      try {
        const h = await request("health", undefined, ctrl.signal);
        setHealth(h.ready ? "API online" : "API offline");
      } catch {
        if (!ctrl.signal.aborted) setHealth("API offline");
      }
    }
    ping();
    const interval = setInterval(ping, 30000);
    return () => {
      clearInterval(interval);
      ctrl.abort();
    };
  }, []);
  useEffect(() => {
    const ctrl = new AbortController();
    post<Audit>("inspect", design, ctrl.signal)
      .then((data) => setAudit({ design, data }))
      .catch((e) => {
        if (!ctrl.signal.aborted) setAudit({ design, error: String(e) });
      });
    return () => ctrl.abort();
  }, [design, health]);
  const current = audit?.design === design ? audit : null;
  return (
    <div className="dev">
      <div className="intro">
        <div>
          <div className="crumb">
            Developer <ChevronRight />
            {design.name} · {design.stocks[design.selected].name}
          </div>
          <h1>Engineering console</h1>
        </div>
        <div className="health">
          <code>{current?.data?.result.solver}</code>
          <span className={"status " + (health === "API online" ? "" : "over")}>
            ● {health}
          </span>
        </div>
      </div>
      <div className="devnav">
        {views.map(([label, Icon], i) => (
          <button
            key={label}
            aria-pressed={i === tab}
            onClick={() => select(i)}
          >
            <Icon />
            {label}
          </button>
        ))}
      </div>
      {tab === 4 && <Equations />}
      {tab === 5 && <ArchitectureMap />}
      {tab < 2 && !current?.data && (
        <p role="alert">{error || current?.error || "Checking design…"}</p>
      )}
      {current?.data && (
        <>
          <div hidden={tab !== 0}>
            <AuditTable data={current.data} apply={apply} />
          </div>
          <div hidden={tab !== 1}>
            <Study design={design} apply={apply} />
          </div>
        </>
      )}
      <div hidden={tab !== 2}>
        <Console key={JSON.stringify(design)} design={design} apply={apply} />
      </div>
      <div hidden={tab !== 3}>
        <Research />
      </div>
    </div>
  );
}
