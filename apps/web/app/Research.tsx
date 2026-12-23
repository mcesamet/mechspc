import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import checks from "./referenceChecks.json";
import survey from "./survey.json";

export function Research() {
  const [term, search] = useState("");
  const [level, filter] = useState("All");
  const shown = survey.filter(
    (item) =>
      (level === "All" || item.effort === level) &&
      Object.values(item)
        .join(" ")
        .toLowerCase()
        .includes(term.toLowerCase().trim()),
  );
  return (
    <section className="panel research">
      <div className="line">
        <h2>
          Engineering methods · {shown.length} of {survey.length}
        </h2>
        <div className="dev-actions">
          <input
            type="search"
            aria-label="Search research"
            placeholder="Search terms or projects"
            value={term}
            onChange={(e) => search(e.target.value)}
          />
          <select
            aria-label="Integration effort"
            value={level}
            onChange={(e) => filter(e.target.value)}
          >
            {["All", "Low", "Medium", "High"].map((v) => (
              <option key={v} value={v}>
                {v} effort
              </option>
            ))}
          </select>
        </div>
      </div>
      <p>
        The optional scientific worker runs a numerical check for each package.
        Shown below are saved results for the reference spacer and standalone
        benchmarks. Effort estimates cover further integration. Low · 1–3 days,
        medium · 1–3 weeks, high · 4+ weeks.
      </p>
      <div className="methods">
        {shown.map((item) => (
          <article key={item.url}>
            <div className="line">
              <small>{item.area}</small>
              <span className="status unknown">{item.effort} effort</span>
            </div>
            <h3>{item.name}</h3>
            <p>{item.goal}</p>
            <p>
              <b>Next validation</b> · {item.test}
            </p>
            {Object.entries(checks)
              .filter(
                ([name]) => name.toLowerCase() === item.project.toLowerCase(),
              )
              .map(([name, check]) => (
                <p key={name}>
                  <b>Reference run</b> · {check.metric} ={" "}
                  {Number(check.value.toPrecision(6))}
                </p>
              ))}
            <a href={item.url} target="_blank" rel="noreferrer">
              {item.project} {item.version} <ArrowUpRight />
            </a>
          </article>
        ))}
      </div>
      {!shown.length && (
        <p>No matching methods. Try another term or effort level.</p>
      )}
    </section>
  );
}
