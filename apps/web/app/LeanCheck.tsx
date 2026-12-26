import { useEffect, useState } from "react";
import { request, type Design } from "./design";

type Audit = {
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
export function LeanCheck({ design }: { design: Design }) {
  const [response, set] = useState<{ design: Design; audit?: Audit }>();
  const current = response?.design === design ? response : undefined;
  const audit = current?.audit;
  const failed = current && !audit;
  useEffect(() => {
    const ctrl = new AbortController();
    const timer = setTimeout(
      () =>
        request("verify", design, ctrl.signal)
          .then((data) => {
            if (!ctrl.signal.aborted) set({ design, audit: data });
          })
          .catch(() => {
            if (!ctrl.signal.aborted) set({ design });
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
        endpoint thermal properties. Catalog windows also include three focus shifts and their F–C spread. These checks exclude source data,
        interpolation or peak drift.
      </p>
    </details>
  );
}
