import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { edges, lanes } from "./architecture";

const docs = "https://github.com/mcesamet/mechspc/blob/main/docs/";
const nodes = lanes.flatMap(lane => [...lane.nodes]);
const name = (id: string) => nodes.find(node => node[0] === id)![1];

export function ArchitectureMap() {
  const [selected, select] = useState<string>("06");
  function inspect(key: string) {
    select(key);
    if (window.matchMedia("(max-width: 720px)").matches)
      document.getElementById("component-detail")?.focus();
  }
  const [id, title, , , text, reference] = nodes.find(node => node[0] === selected)!;
  const adjacent = edges.filter(([from, to]) => from === id || to === id);
  return <section className="architecture">
    <div className="line">
      <h2>System architecture</h2>
      <a href={docs + "ARCHITECTURE.md"} target="_blank" rel="noreferrer">Full diagram <ArrowUpRight /></a>
    </div>
    <p>Choose a component to trace its connections. Outlined components exchange data with the selection.</p>
    <div className="architecture-layout">
      <div>
        {lanes.map(lane => <section key={lane.title}>
          <h3>{lane.title}</h3>
          <div className="architecture-nodes">
            {lane.nodes.map(([key, label, a, b]) => <button key={key}
              aria-pressed={id === key} aria-controls="component-detail"
              data-connected={adjacent.some(([from,to]) => from === key || to === key)}
              onClick={() => inspect(key)}>
              <span style={{color:lane.color,background:lane.tint}}>{key}</span>
              <strong>{label}</strong>
              <small>{a}<br />{b}</small>
            </button>)}
          </div>
        </section>)}
      </div>
      <article className="panel" id="component-detail" tabIndex={-1} aria-live="polite">
        <small>Component {id} / {nodes.length}</small>
        <h2>{title}</h2>
        <p>{text}</p>
        <a href={docs + reference} target="_blank" rel="noreferrer">Read the guide <ArrowUpRight /></a>
        <h3>Connections</h3>
        {adjacent.map(([from,to,action]) => {
          const next = from === id ? to : from;
          return <button key={action} onClick={() => select(next)}>
            <strong>{from === id ? "To" : "From"} {name(next)}</strong><small>{action}</small>
          </button>;
        })}
      </article>
    </div>
  </section>;
}
