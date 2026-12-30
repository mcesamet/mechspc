import type { Grid } from "./vtk";

type Face = { cell: number; ids: number[] };
const sides: Record<number, number[][]> = {
  5: [[0,1,2]], 9: [[0,1,2,3]],
  10: [[0,1,2], [0,3,1], [1,3,2], [2,3,0]],
  12: [[0,1,2,3], [4,5,6,7], [0,1,5,4], [1,2,6,5], [2,3,7,6], [3,0,4,7]],
  13: [[0,1,2], [3,4,5], [0,1,4,3], [1,2,5,4], [2,0,3,5]],
  14: [[0,1,2,3], [0,1,4], [1,2,4], [2,3,4], [3,0,4]],
};

// Remove faces shared by volume cells. This is an orthographic inspection
// view, with no spatial interpolation or alteration of the source data.
function surface({ cells, types }: Grid) {
  const faces = new Map<string, Face | null>();
  cells.forEach((indices, cell) => {
    for (const side of sides[types[cell]]) {
      const ids = side.map(i => indices[i]);
      const key = (types[cell] < 10 ? "s" + cell + "/" : "") +
        [...ids].sort((a, b) => a - b).join("/");
      faces.set(key, faces.has(key) ? null : { cell, ids });
    }
  });
  return [...faces.values()].filter((f): f is Face => f !== null);
}

export const width = 1200, height = 660;
type Pixel = { x: number; y: number; depth: number };

function projection(grid: Grid, angle: number) {
  const yaw = (angle - 30) * Math.PI / 180;
  const c = Math.cos(yaw), s = Math.sin(yaw);
  const project = (x: number, y: number, z: number) => {
    const depth = s * x + c * y;
    return { x: c * x - s * y, y: -0.5 * depth - Math.sqrt(0.75) * z,
      depth: Math.sqrt(0.75) * depth - 0.5 * z };
  };
  const raw = grid.points.values;
  const axes = [project(1,0,0), project(0,1,0), project(0,0,1)];
  const centre = grid.bounds.map(([a, b]) => (a + b) / 2);
  const nodes = Array.from({ length: raw.length / 3 }, (_, i) =>
    project(raw[3*i]-centre[0], raw[3*i+1]-centre[1], raw[3*i+2]-centre[2]));
  const xs = nodes.map(p => p.x), ys = nodes.map(p => p.y);
  const x0 = Math.min(...xs), y0 = Math.min(...ys);
  const w = Math.max(...xs) - x0, h = Math.max(...ys) - y0;
  const scale = Math.min(972 / w, 536 / h);
  if (!Number.isFinite(scale)) return null;
  for (const p of nodes) {
    p.x = 636 + (p.x - x0 - w/2) * scale;
    p.y = 320 + (p.y - y0 - h/2) * scale;
  }
  return { nodes, axes };
}

// Use the closest face at each pixel. Sorting by mean depth alone can
// incorrectly cover curved surfaces or a fin that crosses another face.
export function raster(grid: Grid, angle: number) {
  const view = projection(grid, angle);
  if (!view) return null;
  const { nodes, axes } = view;
  const faces = surface(grid);
  const z = new Float64Array(width * height).fill(Infinity);
  const owner = new Int32Array(z.length).fill(-1);
  let budget = 32_000_000;

  function triangle(a: Pixel, b: Pixel, c: Pixel, face: number) {
    const x0 = Math.floor(Math.min(a.x, b.x, c.x)), x1 = Math.ceil(Math.max(a.x, b.x, c.x));
    const y0 = Math.floor(Math.min(a.y, b.y, c.y)), y1 = Math.ceil(Math.max(a.y, b.y, c.y));
    const det = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y);
    if (Math.abs(det) < 1e-8) return;
    budget -= (x1 - x0 + 1) * (y1 - y0 + 1);
    if (budget < 0) return;
    for (let y = y0; y <= y1; y++) {
      for (let x = x0; x <= x1; x++) {
        const u = ((b.y - c.y) * (x - c.x) + (c.x - b.x) * (y - c.y)) / det;
        const v = ((c.y - a.y) * (x - c.x) + (a.x - c.x) * (y - c.y)) / det;
        if (u < -1e-9 || v < -1e-9 || u + v > 1.000000001) continue;
        const depth = u * a.depth + v * b.depth + (1 - u - v) * c.depth;
        const id = y * width + x;
        if (depth < z[id]) {
          z[id] = depth;
          owner[id] = face;
        }
      }
    }
  }
  for (let i = 0; i < faces.length; i++) {
    const ids = faces[i].ids;
    for (let j = 1; j < ids.length - 1; j++)
      triangle(nodes[ids[0]], nodes[ids[j]], nodes[ids[j + 1]], i);
    if (budget < 0) return null;
  }
  const visible = new Set<number>();
  const outline: number[] = [];
  for (let i = 0; i < owner.length; i++) {
    const f = owner[i];
    if (f === -1) continue;
    visible.add(f);
    if (f !== owner[i-1] || f !== owner[i-width]) outline.push(i);
  }
  if (!visible.size) return null;
  const candidates = new Set<number>();
  for (const face of visible) for (const id of faces[face].ids) candidates.add(id);
  const vertices = [...candidates].filter(id => {
    const { x, y } = nodes[id];
    const pixel = Math.round(x) + Math.round(y) * width;
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
      if (faces[owner[pixel + dy * width + dx]]?.ids.includes(id)) return true;
    }
    return false;
  }).sort((a,b) => nodes[b].depth - nodes[a].depth);
  return { nodes, axes, faces, owner, outline, vertices };
}
