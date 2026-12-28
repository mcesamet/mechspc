import { useEffect, useState } from "react";
import { request, type Design } from "./design";

import { CalculationReview } from "./CalculationReview";
import { file } from "./studyTools";

type Audit = {
  lean_version: string;
  evidence_id: string;
  solver: string;
  checker_sha256: string;
  register_revision: string;
  relative_tolerance: number;
  status: "agree" | "partial" | "mismatch";
  checks: {
    quantity: string;
    actual: number;
    reference: number;
    exact: string;
    agrees: boolean;
  }[];
  skipped: string[];
};
type Input =
  | { design: Design; radio?: never; timing?: never }
  | { radio: object; design?: never; timing?: never }
  | { timing: { bound_us: number; tolerance_us: number }; design?: never; radio?: never };
type Snapshot = { created: string; input: object; verification: Audit };
const storageKey = "mechspc.radio.verification.v1";

function download(record: Snapshot) {
  const errors = record.verification.checks.map(({ quantity, actual, reference }) => ({
    quantity,
    absolute: Math.abs(actual - reference),
    relative: reference === 0 ? null : Math.abs((actual - reference) / reference),
  }));
  file("mechspc-verification.json", JSON.stringify({
    ...record, errors, experimental_validation: "unverified",
  }, null, 2), "application/json");
}

function RadioHistory({ record }: { record: Snapshot }) {
  const [history, update] = useState<Snapshot[]>([]);
  const [error, fail] = useState(false);
  useEffect(() => {
    try {
      const data = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
      if (!Array.isArray(data) || !data.every(item =>
        typeof item?.created === "string" && typeof item?.verification?.status === "string" &&
        typeof item.verification.register_revision === "string" &&
        Array.isArray(item.verification.checks) && item.verification.checks.every((c: Audit["checks"][number]) =>
          typeof c?.quantity === "string" && Number.isFinite(c.actual) && Number.isFinite(c.reference)) && item.input
      )) throw Error();
      update(data);
    } catch { fail(true); }
  }, []);
  function save() {
    try {
      const next = [record, ...history].slice(0, 20);
      localStorage.setItem(storageKey, JSON.stringify(next));
      update(next);
    } catch { fail(true); }
  }
  return <>
    <button disabled={error || history[0]?.created === record.created} onClick={save}>Save radio check</button>
    <p>{error ? "Browser history unavailable. Download a copy instead." :
      "The last 20 saved radio checks stay in this browser."}</p>
    {history.map(item => <p key={item.created}>
      <button onClick={() => download(item)}>Download {item.created}</button>{" "}
      {item.verification.status}
      {item.verification.register_revision !== record.verification.register_revision && " · older register"}
    </p>)}
  </>;
}

export function LeanCheck({ design, radio, timing }: Input) {
  const input = design ?? radio ?? timing!;
  const [response, set] = useState<{ input: object; record?: Snapshot; conflict?: boolean }>();
  const current = response?.input === input ? response : undefined;
  const record = current?.record;
  const audit = record?.verification;
  const failed = current && !audit;
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      request(timing ? "verify-timing" : radio ? "verify-radio" : "verify", input, ctrl.signal)
        .then((data: Audit) => {
          if (!ctrl.signal.aborted) set({ input, record: {
            created: new Date().toISOString(), input, verification: data,
          } });
        })
        .catch((error) => {
          if (!ctrl.signal.aborted) set({ input, conflict: error.message === "Equation revision conflict" });
        });
    }, 250);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [input, radio, timing]);
  return (
    <details open={timing ? true : undefined} className={radio ? "lean-check panel" : "lean-check"}>
      <summary>
        Lean ·{" "}
        {failed
          ? current.conflict ? "revision conflict" : "unavailable"
          : !audit
            ? "checking…"
            : audit.status === "mismatch"
              ? "calculation mismatch"
              : audit.checks.length +
                " checks agree" +
                (audit.skipped.length ? " · partial" : "")}
      </summary>
      {record && audit && <>
        <p><strong>Verification dashboard · Lean {audit.lean_version} · {audit.solver}</strong><br />
          {audit.checks.filter(c => c.agrees).length} agree · {audit.checks.filter(c => !c.agrees).length} differ · {audit.skipped.length} skipped
        </p>
        <p>Lean checks arithmetic under model assumptions. Unlisted quantities are unchecked. Experimental validation is pending.</p>
        <button onClick={() => download(record)}>Download verification</button>{" "}
        {radio && <RadioHistory record={record} />}
        {audit.evidence_id && <CalculationReview key={audit.evidence_id} id={audit.evidence_id} subject={input}
          eligible={audit.status === "agree" && (!timing || timing.bound_us <= timing.tolerance_us)} />}
      </>}
      {audit && (
        <p>
          Register {audit.register_revision.slice(0, 12)} · Relative tolerance {audit.relative_tolerance}
        </p>
      )}
      {audit?.status === "mismatch" && (
        <p role="alert">
          Review the differing quantities and units before using this result.
          Feasibility limits are evaluated separately.
        </p>
      )}
      {failed ? (
        <p>
          {current.conflict ? "Radio and checker revisions differ. Update both services and recalculate." :
            "Check the compiled Lean executable and API. No verification result is available."}
        </p>
      ) : (
        audit?.checks.map((c) => (
          <p key={c.quantity}>
            <strong>
              {c.agrees ? "Agrees" : "Mismatch"} · {c.quantity}
            </strong>
            <br />
            Solver {c.actual} · Lean {c.reference}
            <br />
            Absolute error {Math.abs(c.actual - c.reference).toExponential(4)} · Relative error {c.reference === 0 ? "undefined at zero" : Math.abs((c.actual - c.reference) / c.reference).toExponential(4)}
            <br />
            <small>{c.exact}</small>
          </p>
        ))
      )}
      {audit?.skipped.length ? (
        <p>Skipped · {audit.skipped.join(", ")}</p>
      ) : null}
      {timing ? <p>Exact integer comparisons cover the submitted UTC intervals, span and tolerance decision. A match can confirm an out-of-tolerance result. Clock sources, capture authenticity and sensor values require separate validation.</p> : radio ? <p>Submitted radio values are compared with rational calculations. Noise is converted from dBm to watts. Link margin, capacity and bit error rate remain unchecked.</p> : <p>
        Checks use a rational approximation of π, the interval mean CTE and
        endpoint thermal properties. Catalog windows also include three focus shifts and their F–C spread. These checks exclude source data,
        interpolation or peak drift.
      </p>}
    </details>
  );
}
