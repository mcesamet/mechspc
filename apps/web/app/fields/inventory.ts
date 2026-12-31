import { sha256 } from "../archive";
import { parseGrid, type Grid } from "./vtk";

type Block = { index: number; name: string };
type Reference = { chain: Block[]; path: string };
type Source = { path: string; bytes: number; sha256: string };
type Fluid = { time: string; pressure: number; pressureUnit: string; dimensions: string; velocity: number[] };
export type Inventory = {
  format: "mechspc.folder/1";
  sources: Source[];
  ignored: string[];
  parts: (Reference & Source & { grid: Grid })[];
  region?: "region0";
  samples: Fluid[];
};

function pathCheck(path: string) {
  if (path.length > 240 || path.split("/").some(s =>
    !/^[A-Za-z0-9_][A-Za-z0-9_. -]{0,95}$/.test(s) || /[. ]$/.test(s) ||
    /^(?:con|aux|nul|prn|com\d|lpt\d)(?:\.|$)/i.test(s)))
    throw Error("Unsafe or unsupported result path.");
}

// Resolve exact keys of already selected browser Files only. No path-based I/O.
function manifest(xml: string) {
  const body = xml.replace(/^\uFEFF?<\?xml\s+[^<>?]{1,160}\?>/, "");
  if (/[^\t\r\n\x20-\x7e]|<![^-]|<!-(?!-)|<\?|&|\]\]>/.test(body) ||
      body.split("<", 260).length >= 260) throw Error("Unsupported multiblock XML or excessive markup.");
  const doc = new DOMParser().parseFromString(body, "application/xml");
  const root = doc.documentElement;
  const tree = root.firstElementChild;
  if (doc.doctype || doc.querySelector("parsererror") || root.tagName !== "VTKFile" ||
      root.getAttribute("type") !== "vtkMultiBlockDataSet" || root.children.length !== 1 ||
      tree?.tagName !== "vtkMultiBlockDataSet") throw Error("Expected one VTK multiblock dataset.");
  function attributes(el: Element, allowed: string[]) {
    if (Array.from(el.attributes).some(a => !allowed.includes(a.name)) ||
        Array.from(el.childNodes).some(n => n.nodeType === Node.TEXT_NODE && n.textContent?.trim()))
      throw Error("Unexpected multiblock metadata.");
  }
  attributes(root, ["type", "version", "byte_order", "header_type"]);
  attributes(tree, []);
  const refs: Reference[] = [];
  function visit(parent: Element, chain: Block[]) {
    if (!parent.children.length || chain.length >= 8) throw Error("Empty or too deeply nested block.");
    const seen = new Set<number>();
    for (const el of Array.from(parent.children)) {
      const leaf = el.tagName === "DataSet";
      if (!leaf && el.tagName !== "Block") throw Error("Unsupported multiblock element.");
      attributes(el, leaf ? ["index", "name", "file"] : ["index", "name"]);
      const key = el.getAttribute("index") ?? "";
      const name = el.getAttribute("name") ?? "";
      if (!/^(?:0|[1-9]\d{0,5})$/.test(key) || seen.has(Number(key)) ||
          !name || name.length > 100 || name.trim() !== name) throw Error("Invalid block name or duplicate index.");
      seen.add(Number(key));
      const next = [...chain, { index: Number(key), name }];
      if (!leaf) { visit(el, next); continue; }
      const path = el.getAttribute("file") ?? "";
      pathCheck(path);
      if (!path.endsWith(".vtu") || el.children.length || refs.length >= 32 ||
          refs.some(r => r.path === path)) throw Error("Expected at most 32 distinct .vtu leaves.");
      refs.push({ chain: next, path });
    }
  }
  visit(tree, []);
  return refs;
}

function uniform(text: string, field: "p" | "U") {
  if (/[^\x09\x0a\x0d\x20-\x7e]|[#\x60$]|\/\*|\*\/|\/\//.test(text))
    throw Error("Only plain ASCII fields without directives or comments are supported.");
  const m = /^\s*FoamFile\s*\{([^{}]+)\}\s*dimensions\s*\[([^\]]+)\]\s*;\s*internalField\s+uniform\s+([^;]+);\s*boundaryField\s*\{\s*\}\s*$/.exec(text);
  if (!m) throw Error("Expected uniform p and U with an empty boundary section.");
  const header = m[1].trim().split(";").map(v => v.trim().replace(/\s+/g, " "));
  if (header.pop() !== "" || header.length !== 4 || !header.includes("object " + field) ||
      !header.includes("format ascii") || !header.includes("version 2.0") ||
      !header.includes(field === "U" ? "class volVectorField" : "class volScalarField"))
    throw Error("Unsupported OpenFOAM field header.");
  const dimensions = m[2].trim().replace(/\s+/g, " ");
  const unit = field === "U" ? dimensions === "0 1 -1 0 0 0 0" && "m/s" :
    dimensions === "1 -1 -2 0 0 0 0" ? "Pa" : dimensions === "0 2 -2 0 0 0 0" && "m²/s²";
  if (!unit) throw Error("Unsupported pressure or velocity dimensions.");
  const value = m[3].trim();
  if (field === "U" && !(value.startsWith("(") && value.endsWith(")"))) throw Error("Expected XYZ velocity.");
  const values = (field === "U" ? value.slice(1, -1).trim() : value).split(/\s+/).map(s => {
    const n = Number(s);
    if (s.length > 64 || !/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?$/.test(s) ||
        !Number.isFinite(n) || Math.abs(n) > 1e30 || (!n && /[1-9]/.test(s.split(/[Ee]/)[0])))
      throw Error("Invalid field value.");
    return n;
  });
  if (values.length !== (field === "U" ? 3 : 1)) throw Error("Wrong field component count.");
  return { values, dimensions, unit };
}

export async function inventory(selection: File[]): Promise<Inventory> {
  if (!selection.length || selection.length > 512) throw Error("Choose one folder containing at most 512 files.");
  const files = new Map<string, File>();
  const folded = new Set<string>();
  const root = selection[0].webkitRelativePath.split("/")[0] + "/";
  let total = 0;
  for (const input of selection) {
    const path = input.webkitRelativePath.slice(root.length);
    pathCheck(path);
    if (!input.webkitRelativePath.startsWith(root) || folded.has(path.toLowerCase()) ||
        (total += input.size) > 32000000) throw Error("Conflicting result paths or selection over 32 MB.");
    files.set(path, input);
    folded.add(path.toLowerCase());
  }
  const markers = [...files.keys()].filter(p => /\.(foam|vtm)$/i.test(p));
  if (markers.length !== 1 || markers[0].includes("/")) throw Error("Choose a folder with one root .foam or .vtm file.");
  const marker = markers[0];
  const sources: Source[] = [], parts: Inventory["parts"] = [], samples: Fluid[] = [];
  async function read(path: string, limit: number) {
    const f = files.get(path);
    if (!f || f.size > limit || (!f.size && limit)) throw Error("Missing, empty or oversized file: " + path);
    const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await f.arrayBuffer());
    const source = { path, bytes: f.size, sha256: await sha256(text) };
    sources.push(source);
    return { source, text };
  }
  if (marker.endsWith(".vtm")) {
    const refs = manifest((await read(marker, 128000)).text);
    for (const ref of refs) {
      const { text, source } = await read(ref.path, 8000000);
      parts.push({ ...ref, ...source, grid: parseGrid(text) });
    }
    if ([...files.keys()].some(p => /\.vtu$/i.test(p) && !refs.some(r => r.path === p)))
      throw Error("Unreferenced grid in the selected folder.");
  } else if (marker.endsWith(".foam")) {
    await read(marker, 0);
    for (const path of files.keys()) {
      if (/(^|\/)(dynamicMeshDict|pointDisplacement|cellDisplacement|pointMotionU|cellMotionU|meshPhi|meshVelocity|meshDisplacement)(\.|$)/i.test(path) ||
          (/\/polyMesh\//i.test(path) && !path.startsWith("constant/polyMesh/")) || /\.gz$/i.test(path))
        throw Error("Unsupported moving mesh, extra region or compressed field.");
    }
    for (const path of ["system/controlDict", ...["points", "faces", "owner", "neighbour", "boundary"]
      .map(name => "constant/polyMesh/" + name)]) {
      if (!files.get(path)?.size) throw Error("Missing case component: " + path);
    }
    const times = new Set<string>();
    for (const path of files.keys()) {
      const folder = path.split("/")[0];
      if (!path.includes("/") || ["constant", "system", "postProcessing"].includes(folder)) continue;
      if (!/^(?:0|[1-9]\d{0,8})(?:\.\d{1,9})?$/.test(folder)) throw Error("Unsupported case region or time folder.");
      if (path.split("/").length !== 2) throw Error("Unsupported nested time directory.");
      times.add(folder);
    }
    if (!times.size || times.size > 64 || new Set(Array.from(times, Number)).size !== times.size)
      throw Error("Expected 1–64 unique case times.");
    for (const time of [...times].sort((a, b) => Number(a) - Number(b))) {
      const p = uniform((await read(time + "/p", 128000)).text, "p");
      const u = uniform((await read(time + "/U", 128000)).text, "U");
      if (samples.length && samples[0].dimensions !== p.dimensions) throw Error("Pressure convention changed.");
      samples.push({ time, pressure: p.values[0], pressureUnit: p.unit, dimensions: p.dimensions, velocity: u.values });
    }
  } else throw Error("Use lowercase .foam or .vtm.");
  return { format: "mechspc.folder/1", sources, parts, samples, region: samples.length ? "region0" : undefined,
    ignored: [...files.keys()].filter(path => !sources.some(s => s.path === path)).sort() };
}

export function summary(data: Inventory) {
  return { ...data, parts: data.parts.map(({ grid, ...part }) => ({
    ...part, region: grid.region, time: grid.stamp?.values[0], bounds: grid.bounds,
    points: grid.points.values.length / 3, cells: grid.cells.length,
    fields: grid.fields.map(({ name, association, type, components }) => ({ name, association, type, components })),
  })) };
}
