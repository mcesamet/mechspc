import { fieldName, gridLimit, type Association } from "./reference";

// VTK XML UnstructuredGrid, single piece, inline ASCII only. No data from the
// parsed XML document is inserted into the page or used to resolve another file.
export type Data = { name: string; type: string; components: number; values: number[] };
export type Field = Data & { association: Association };
export type Grid = {
  points: Data;
  topology: Data[];
  fields: Field[];
  active: Record<Association, { Scalars?: string; Vectors?: string }>;
  region?: string;
  stamp?: Data;
  bounds: [number, number][];
  cells: number[][];
  types: number[];
};

const integers = new Map([
  ["Int8", [-128, 127]], ["UInt8", [0, 255]], ["Int16", [-32768, 32767]], ["UInt16", [0, 65535]],
  ["Int32", [-2147483648, 2147483647]], ["UInt32", [0, 4294967295]],
  ["Int64", [Number.MIN_SAFE_INTEGER, Number.MAX_SAFE_INTEGER]], ["UInt64", [0, Number.MAX_SAFE_INTEGER]],
]);
const sizes = new Map([[5, 3], [9, 4], [10, 4], [12, 8], [13, 6], [14, 5]]);
const attribute = (el: Element, name: string) => el.getAttribute(name) ?? "";

function count(text: string, max: number) {
  if (!/^\d{1,8}$/.test(text) || Number(text) < 1 || Number(text) > max)
    throw Error("Invalid VTK count. Limit " + max + ".");
  return Number(text);
}

function structure(el: Element, names: string[], attrs: string[]) {
  if (Array.from(el.children).some(c => !names.includes(c.tagName)) ||
      Array.from(el.attributes).some(a => !attrs.includes(a.name)) ||
      (el.tagName !== "DataArray" && Array.from(el.childNodes).some(n =>
        n.nodeType === Node.TEXT_NODE && n.textContent?.trim())))
    throw Error("Unexpected VTK metadata in " + el.tagName + ". Use a single stationary ASCII grid.");
}

function child(parent: Element, name: string, required: boolean = true) {
  const nodes = Array.from(parent.children).filter(el => el.tagName === name);
  if (nodes.length > 1 || (!nodes.length && required))
    throw Error("Expected one " + name + " in the VTK grid.");
  return nodes[0];
}

function scalar(token: string, type: string) {
  const range = integers.get(type);
  if (token.length > 64) throw Error("VTK number is too long.");
  if (range) {
    const n = Number(token);
    if (!/^[+-]?\d+$/.test(token) || !Number.isSafeInteger(n) || n < range[0] || n > range[1])
      throw Error("Invalid or inexact VTK integer.");
    return n;
  }
  const value = type === "Float32" ? Math.fround(Number(token)) : Number(token);
  if ((type !== "Float32" && type !== "Float64") ||
      !/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?$/.test(token) ||
      !Number.isFinite(value) || Math.abs(value) > 1e100 ||
      (value === 0 && /[1-9]/.test(token.split(/[Ee]/)[0])))
    throw Error("Invalid, non-finite or unsupported VTK number.");
  return value;
}

function data(el: Element, tuples?: number, fallback = ""): Data {
  if (attribute(el, "format") !== "ascii") throw Error("Choose inline ASCII arrays in the VTK XML writer.");
  structure(el, ["InformationKey"], ["Name", "type", "format", "NumberOfTuples", "NumberOfComponents",
    "RangeMin", "RangeMax"]);
  for (const key of Array.from(el.children)) {
    if (attribute(key, "name") !== "L2_NORM_RANGE" || attribute(key, "location") !== "vtkDataArray" ||
        Array.from(key.children).some(v => v.tagName !== "Value" || v.children.length))
      throw Error("Unsupported VTK information key.");
  }
  // VTK may append cached magnitude ranges. Read only direct text nodes
  // and derive the actual extrema from the array values.
  const text = Array.from(el.childNodes).filter(n => n.nodeType === Node.TEXT_NODE)
    .map(n => n.textContent).join(" ").trim();
  const type = attribute(el, "type"), name = el.getAttribute("Name") ?? fallback;
  const components = count(el.getAttribute("NumberOfComponents") ?? "1", 3);
  if (!fieldName(name) || (components !== 1 && components !== 3))
    throw Error("Expected a named scalar or XYZ vector array.");
  const raw = text.split(/\s+/, 80001);
  if (!text || raw.length > 80000 || (tuples !== undefined && raw.length !== tuples * components) ||
      (el.hasAttribute("NumberOfTuples") && raw.length !== count(attribute(el, "NumberOfTuples"), 80000) * components))
    throw Error("Wrong number of values for " + name + ".");
  return { name, type, components, values: raw.map(token => scalar(token, type)) };
}

export function parseGrid(source: string): Grid {
  if (!source || source.length > gridLimit || /[^\x09\x0a\x0d\x20-\x7e]/.test(source.replace(/^\uFEFF/, "")) ||
      new TextEncoder().encode(source).length > gridLimit)
    throw Error("Expected an ASCII .vtu file up to 8 MB.");
  // Reject declarations, external references and excessive markup before
  // invoking the browser XML parser. Only the initial XML header is allowed.
  const body = source.replace(/^\uFEFF?<\?xml\s+[^<>?]{1,160}\?>/, "");
  let tags = 0;
  for (let i = body.indexOf("<"); i !== -1; i = body.indexOf("<", i + 1))
    if (++tags > 1000) throw Error("Too many XML tags.");
  if (/<![^-]|<!-(?!-)|<\?|&|\]\]>/.test(body))
    throw Error("Unsupported XML declaration, entity or excessive markup.");
  const doc = new DOMParser().parseFromString(body, "application/xml");
  const root = doc.documentElement;
  if (root.tagName !== "VTKFile" || attribute(root, "type") !== "UnstructuredGrid" ||
      doc.querySelector("parsererror") || doc.doctype)
    throw Error("Expected one valid VTK XML UnstructuredGrid.");
  if (doc.querySelector("AppendedData")) throw Error("Choose inline ASCII arrays in the VTK XML writer.");
  structure(root, ["UnstructuredGrid"], ["type", "version", "byte_order", "header_type", "compressor"]);
  const grid = child(root, "UnstructuredGrid");
  structure(grid, ["FieldData", "Piece"], []);
  const piece = child(grid, "Piece");
  structure(piece, ["Points", "Cells", "CellData", "PointData"], ["NumberOfPoints", "NumberOfCells"]);
  const n = count(attribute(piece, "NumberOfPoints"), 25000);
  const m = count(attribute(piece, "NumberOfCells"), 10000);
  const coordinates = child(piece, "Points"), connections = child(piece, "Cells");
  structure(coordinates, ["DataArray"], []);
  structure(connections, ["DataArray"], []);
  const points = data(child(coordinates, "DataArray"), n, "Points");
  if (points.components !== 3 || !["Float32", "Float64"].includes(points.type))
    throw Error("Expected floating point XYZ coordinates.");
  if (connections.children.length !== 3) throw Error("Expected connectivity, offsets and cell types.");
  const topology = Array.from(connections.children, el => data(el));
  const [links, ends, kinds] = ["connectivity", "offsets", "types"].map(name => {
    const a = topology.find(v => v.name === name);
    if (!a || a.components !== 1 || !integers.has(a.type) || (name !== "connectivity" && a.values.length !== m))
      throw Error("Invalid VTK " + name + ".");
    return a.values;
  });
  let start = 0;
  const cells = ends.map((end, i) => {
    const size = sizes.get(kinds[i]);
    if (!size) throw Error("Unsupported VTK cell type " + kinds[i] + ".");
    if (end - start !== size || end > links.length) throw Error("Invalid connectivity offsets.");
    const cell = links.slice(start, end);
    if (new Set(cell).size !== size || cell.some(id => id < 0 || id >= n))
      throw Error("Invalid VTK point index.");
    start = end;
    return cell;
  });
  if (start !== links.length) throw Error("Unused connectivity indices.");

  const fields: Field[] = [];
  const active: Grid["active"] = { CellData: {}, PointData: {} };
  let total = 0;
  for (const association of ["CellData", "PointData"] as const) {
    const group = child(piece, association, false);
    if (!group) continue;
    structure(group, ["DataArray"], ["Scalars", "Vectors"]);
    for (const el of Array.from(group.children)) {
      const a = data(el, association === "CellData" ? m : n);
      if (/^(?:pointDisplacement|cellDisplacement|pointMotionU|cellMotionU|meshPhi|meshVelocity|meshDisplacement)$/i.test(a.name))
        throw Error("Possible moving mesh. Choose a stationary grid.");
      if (fields.some(f => f.association === association && f.name === a.name))
        throw Error("Duplicate " + association + " field.");
      total += a.values.length;
      if (fields.length >= 64 || total > 600000) throw Error("Too many VTK field values.");
      fields.push({ ...a, association });
    }
    for (const key of ["Scalars", "Vectors"] as const) {
      const name = attribute(group, key);
      if (!name) continue;
      if (!fields.some(a => a.name === name && a.association === association &&
          a.components === (key === "Scalars" ? 1 : 3))) throw Error("Unknown active VTK field.");
      active[association][key] = name;
    }
  }
  if (!fields.length) throw Error("The grid needs a point or cell field.");
  const metadata = child(grid, "FieldData", false);
  let stamp: Data | undefined;
  if (metadata) {
    structure(metadata, ["DataArray"], []);
    if (metadata.children.length) {
      stamp = data(child(metadata, "DataArray"), 1);
      if (stamp.name !== "TimeValue" || stamp.components !== 1 || Math.abs(stamp.values[0]) > 1e12)
        throw Error("Only one TimeValue is supported. Export one time step.");
    }
  }
  const regions = Array.from(doc.childNodes).filter(v => v.nodeType === Node.COMMENT_NODE)
    .flatMap(v => Array.from((v.textContent ?? "").matchAll(/\bregion=(['"])([\w.-]{1,80})\1/g), m => m[2]));
  if (regions.length > 1 || regions[0]?.includes("--")) throw Error("Ambiguous OpenFOAM region.");
  const bounds: Grid["bounds"] = [[Infinity, -Infinity], [Infinity, -Infinity], [Infinity, -Infinity]];
  points.values.forEach((value, i) => {
    const range = bounds[i % 3];
    range[0] = Math.min(range[0], value);
    range[1] = Math.max(range[1], value);
  });
  return { points, topology, cells, types: kinds, fields, active, stamp, bounds, region: regions[0] };
}

export function writeGrid(grid: Grid) {
  const lines = ['<?xml version="1.0"?>'];
  if (grid.region) lines.push("<!-- region='" + grid.region + "' -->");
  lines.push('<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian">', '<UnstructuredGrid>');
  function emit(a: Data) {
    lines.push('<DataArray type="' + a.type + '" Name="' + a.name + '" NumberOfComponents="' + a.components +
      '" NumberOfTuples="' + a.values.length / a.components + '" format="ascii">');
    for (let i = 0; i < a.values.length; i += 12)
      lines.push(a.values.slice(i, i + 12).map(v => Object.is(v, -0) ? "-0" : String(v)).join(" "));
    lines.push("</DataArray>");
  }
  if (grid.stamp) {
    lines.push("<FieldData>");
    emit(grid.stamp);
    lines.push("</FieldData>");
  }
  lines.push('<Piece NumberOfPoints="' + grid.points.values.length / 3 + '" NumberOfCells="' + grid.cells.length + '">');
  for (const association of ["PointData", "CellData"] as const) {
    const members = grid.fields.filter(a => a.association === association);
    if (!members.length) continue;
    const attrs = Object.entries(grid.active[association]).map(([k,v]) => " " + k + '="' + v + '"').join("");
    lines.push("<" + association + attrs + ">");
    members.forEach(emit);
    lines.push("</" + association + ">");
  }
  lines.push("<Points>");
  emit(grid.points);
  lines.push("</Points>", "<Cells>");
  grid.topology.forEach(emit);
  lines.push("</Cells>", "</Piece>", "</UnstructuredGrid>", "</VTKFile>");
  const text = lines.join("\n") + "\n";
  if (text.length > gridLimit) throw Error("Generated ASCII exceeds 8 MB. Export the original instead.");
  return text;
}
