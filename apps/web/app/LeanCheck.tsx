import { useEffect, useState } from "react";
import { request, type Design } from "./design";

type Audit = {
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
export function LeanCheck({ design }: { design: Design }) {
  const [audit, set] = useState<Audit>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(
      () =>
        request("verify", design, ctrl.signal)
          .then((data) => {
            if (!ctrl.signal.aborted) set(data);
          })
          .catch(() => {
            if (!ctrl.signal.aborted) fail(true);
          }),
      250,
    );
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [design]);
  return (
    <details className="lean-check">
      <summary>
        Lean ·{" "}
        {failed
          ? "unavailable"
          : !audit
            ? "checking…"
            : audit.status === "mismatch"
              ? "calculation mismatch"
              : audit.checks.length +
                " checks agree" +
                (audit.skipped.length ? " · partial" : "")}
      </summary>
      {failed ? (
        <p>
          Check the compiled Lean executable and API. No verification result is
          available.
        </p>
      ) : (
        audit?.checks.map((c) => (
          <p key={c.quantity}>
            <strong>
              {c.agrees ? "Agrees" : "Mismatch"} · {c.quantity}
            </strong>
            <br />
            Solver {c.actual.toPrecision(9)} · Lean {c.reference.toPrecision(9)}
            <br />
            <small>{c.exact}</small>
          </p>
        ))
      )}
      {audit?.skipped.length ? (
        <p>Skipped · {audit.skipped.join(", ")}</p>
      ) : null}
      <p>
        Checks use a rational approximation of π, the interval mean CTE and
        endpoint thermal properties. They do not verify source data,
        interpolation or peak drift.
      </p>
    </details>
  );
}
