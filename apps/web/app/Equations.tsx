import { useEffect, useState } from "react";
import { request } from "./design";

type Register = {
  revision: string;
  variables: Record<string, { name: string; si: string; limits: string }>;
  constants: Record<string, [string, string]>;
  evidence: Record<string, string | number>;
  equations: {
    id: string;
    name: string;
    version: number;
    domain: string;
    owner_role: string;
    reviewer: string | null;
    review_record: string | null;
    expression_si: string;
    inputs: string[];
    output: { field: string; unit: string; si: string };
    assumptions: string;
    implementation: string;
    solver: string;
    reference: string;
    definition: string;
    theorem: string;
    fixture?: string;
    fixture_column: number;
  }[];
};

export default function Equations() {
  const [data, setData] = useState<Register>();
  const [query, search] = useState("");
  const [error, fail] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    request("equations", undefined, controller.signal)
      .then(setData)
      .catch(() => {
        if (!controller.signal.aborted) fail(true);
      });
    return () => controller.abort();
  }, []);

  if (error) return <p role="alert">Equation register unavailable. Reopen this tab to retry.</p>;
  if (!data) return <p role="status">Loading equations…</p>;
  const matches = data.equations.filter((e) =>
    [e.name, e.domain, e.id, e.output.field, e.theorem]
      .join(" ").toLowerCase().includes(query.trim().toLowerCase()),
  );
  const evidence = data.evidence;
  return (
    <section className="panel equations">
      <div className="line">
        <h2>Equation register</h2>
        <a href="/api/equations" download="equations.json">Download JSON</a>
      </div>
      <p>Revision <code title={data.revision}>{data.revision.slice(0, 12)}</code> · {String(evidence.review)}</p>
      <p>{evidence.formal} · {evidence.numerical} · Relative tolerance {evidence.relative_tolerance}, exact at zero</p>
      <p>{evidence.experimental}. {evidence.uncertainty}</p>
      <p>SI constants · {Object.entries(data.constants).map(([key, [value, unit]]) =>
        key + " = " + value + " " + unit).join(" · ")}</p>
      <input type="search" aria-label="Search equations" placeholder="Name, domain, field or theorem"
        value={query} onChange={(event) => search(event.target.value)} />
      <p role="status">{matches.length} of {data.equations.length} equations</p>
      {matches.map((e) => (
        <details key={e.id}>
          <summary>{e.name} · {e.domain}</summary>
          <code>{e.id} v{e.version} · {e.solver}</code>
          <p><strong>{e.expression_si}</strong> [{e.output.si}] → {e.output.field} (fixture in {e.output.unit})</p>
          <p>{e.assumptions}</p>
          <p>Owner role · {e.owner_role}<br />
            Independent review · {e.reviewer ? e.reviewer + " · " + e.review_record : "Unassigned"}
          </p>
          <ul>{e.inputs.map((key) => {
            const v = data.variables[key];
            return <li key={key}><code>{key}</code> · {v.name} [{v.si}] · {v.limits}</li>;
          })}</ul>
          <p>Lean · Physics.{e.definition} · Physics.{e.theorem}</p>
          <p>Reference · {e.reference} · {e.fixture ?? evidence.fixture} column {e.fixture_column}</p>
          <code>{e.implementation}</code>
        </details>
      ))}
    </section>
  );
}
