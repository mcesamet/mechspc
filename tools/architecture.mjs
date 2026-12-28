// Regenerate with Node 24 from the repository root.
import { writeFileSync } from "node:fs";
import { edges, lanes } from "../apps/web/app/architecture.ts";
const nodes = lanes.flatMap(lane => lane.nodes);
const ids = new Set(nodes.map(node => node[0]));
if (ids.size !== nodes.length || edges.some(([a,b]) => !ids.has(a) || !ids.has(b) || a === b) ||
    nodes.some(([id]) => !edges.some(([a,b]) => a === id || b === id)))
  throw Error("Inconsistent architecture connections");
const esc = (s) => s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const type = (x, y, s, size, weight = 400, color = "#112a3f", attr = "") =>
  '<text x="'+x+'" y="'+y+'" font-size="'+size+'" font-weight="'+weight+'" fill="'+color+'" '+attr+'>'+esc(s)+'</text>';
const out = [
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1560 1060" width="1560" height="1060" font-family="Arial, Liberation Sans, sans-serif" role="img" aria-labelledby="title desc">',
  '<title id="title">MECHSPC system architecture</title>',
  '<desc id="desc">Three paths for measurements, design and calculation checks, plus four optional interfaces. Follow the arrows from left to right.</desc>',
  '<rect width="1560" height="1060" fill="#f5f8fb" rx="20"/>',
  '<rect x="48" y="46" width="9" height="61" fill="#087769" rx="4"/>',
  type(80,69,"MECHSPC",22,700,"#087769",'letter-spacing="3"'),
  type(78,112,"System architecture",41,700),
  type(1508,75,"ENGINEERING WORKBENCH",15,700,"#415b6d",'text-anchor="end" letter-spacing="2"'),
  type(1508,104,"Arrows show data flow. Cards in the last row work independently.",18,400,"#415b6d",'text-anchor="end"'),
];
lanes.forEach(({title, sub, nodes, color, tint},i)=>{
  const y=178+i*207;
  out.push(type(48,y-5,title,22,700,color),type(1510,y-5,sub,17,500,"#425c6f",'text-anchor="end"'));
  nodes.forEach(([id,label,a,b,detail],j)=>{
    const x=48+j*376;
    out.push('<g id="component-'+id+'"><title>'+esc(detail)+'</title>',
      '<rect x="'+x+'" y="'+(y+13)+'" width="334" height="135" rx="13" fill="#fff" stroke="#cbd9e3" stroke-width="1.5"/>',
      '<rect x="'+(x+18)+'" y="'+(y+31)+'" width="35" height="29" rx="7" fill="'+tint+'"/>',
      type(x+26,y+51,id,17,700,color),
      type(x+64,y+53,label,23,700),
      type(x+20,y+91,a,19,500,"#294458"),
      type(x+20,y+121,b,18,400,"#496376"),'</g>');
    if (i !== 3 && j !== 3) out.push('<path stroke="'+color+'" fill="none" stroke-width="2.5" d="M'+(x+341)+' '+(y+80)+'h27m-9 -7 9 7-9 7"/>');
  });
});
out.push('<path d="M967 535v59m-7-9 7 9 7-9" stroke="#6447aa" stroke-width="2.5" fill="none"/>',
  '<path stroke="#cbd9e3" d="M48 974h1464"/>',
  type(48,1013,"Trust boundary",19,700),
  type(209,1013,"Lean checks selected arithmetic. Measurement quality, engineering review and hardware qualification require separate evidence.",18,400,"#415b6d"),
  '</svg>');
writeFileSync("docs/architecture.svg",out.join("\n")+"\n");

// Optionally create an interactive, self-contained copy for offline review.
if (process.argv[2] === "--html" && process.argv[3]) {
  const data = JSON.stringify({nodes,edges}).replaceAll("<", "\\u003c");
  writeFileSync(process.argv[3], `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>MECHSPC · Explore the system</title>
<style>
* {box-sizing:border-box}body{margin:0;background:#e9eff4;color:#112a3f;font:15px/1.5 system-ui,sans-serif}
header,main{max-width:1820px;margin:auto;padding:16px 2.7vw}
header{display:flex;justify-content:space-between;flex-wrap:wrap;font-weight:600}
main{padding-top:0;display:grid;grid-template-columns:minmax(0,1fr) minmax(290px,22%);gap:20px;align-items:start}
section{overflow:auto}svg{display:block;width:100%;height:auto;min-width:900px}
article{padding:22px;border:1px solid #cfdae5;border-radius:14px;background:white}
small{font-weight:bold;color:#087769;text-transform:uppercase;letter-spacing:.09em}
h2,h3{margin:6px 0 10px}h3{font-size:15px;margin-top:25px}p{margin-top:6px}a{color:#2059aa}
button {cursor:pointer;display:block;width:100%;background:white;border:0;border-top:1px solid #d5dfe9;
 padding:10px 0;text-align:left;color:inherit;font:inherit;font-size:14px}
button b{display:block}button:hover{background:#f1f8fc}g{cursor:pointer;outline:none}
g:hover>rect:first-of-type,g:focus-visible>rect:first-of-type{stroke-width:4;stroke:#cf5c23}
g.neighbor>rect:first-of-type{stroke:#087769;stroke-width:2.5}
g[aria-pressed=true]>rect:first-of-type{fill:#effcf9;stroke:#087769;stroke-width:5}
@media(max-width:1200px){main{grid-template-columns:100%}svg{min-width:850px}article{max-width:900px}}
@media print{main{display:block}svg{min-width:0}header,article{display:none}}
</style></head><body>
<header><span>Explore the system</span><span>Choose any component. Green outlines show its direct connections.</span></header>
<main><section aria-label="Architecture map">${out.join("\n")}</section>
<article aria-live="polite"><small></small><h2></h2><p></p>
<a target="_blank" rel="noreferrer">Read the guide on GitHub ↗</a><h3>Connections</h3><div></div></article></main>
<script>
const {nodes,edges} = ${data};
const graph = document.querySelector("svg");
graph.setAttribute("role","group");
const node = id => nodes.find(n => n[0] === id);
const card = id => document.getElementById("component-" + id);
const detail = tag => document.querySelector("article " + tag);
function choose(id) {
  const [,name,,,text,doc] = node(id);
  for (const [key] of nodes) {
    card(key).setAttribute("aria-pressed", key === id);
    card(key).classList.remove("neighbor");
  }
  detail("small").textContent = "Component " + id + " / " + nodes.length;
  detail("h2").textContent = name;
  detail("p").textContent = text;
  detail("a").href = "https://github.com/mcesamet/mechspc/blob/main/docs/" + doc;
  detail("div").replaceChildren();
  for(const [from,to,label] of edges) {
    if (from !== id && to !== id) continue;
    const next = from === id ? to : from;
    card(next).classList.add("neighbor");
    const action = document.createElement("button"), heading = document.createElement("b");
    heading.textContent = (from === id ? "To " : "From ") + node(next)[1];
    action.append(heading, label);
    action.onclick = () => { choose(next); card(next).focus(); };
    detail("div").append(action);
  }
}
for (const [id,label] of nodes) {
  const item = card(id);
  item.setAttribute("tabindex", "0"); item.setAttribute("role","button"); item.setAttribute("aria-label",label);
  item.onclick = () => choose(id);
  item.onkeydown = e => {
    if (e.key === "Enter" || e.key === " ") {e.preventDefault();choose(id)}
  };
}
choose("06");
</script></body></html>\n`);
}
