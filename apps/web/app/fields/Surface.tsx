import { useEffect, useMemo, useRef } from "react";
import type { Grid } from "./vtk";
import { width, height, raster } from "./surfaceMesh";

function colour(ratio: number) {
  const stops = [[29, 92, 166], [46, 174, 156], [237, 138, 39]];
  const i = ratio <= 0.5 ? 0 : 1;
  return stops[i].map((v,j) => Math.round(v + (stops[i+1][j] - v) * (2 * ratio - i)));
}

type View = {
  grid: Grid; points: boolean; values: number[]; min: number; max: number; angle: number;
  selected: number; inspect: (id: number) => void;
};

export function Surface({ grid, points, values, min, max, angle, selected, inspect }: View) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const image = useMemo(() => raster(grid, angle), [grid, angle]);
  const colours = useMemo(() => values.map(v => colour(max === min ? 0.5 : (v - min) / (max - min))),
    [values, min, max]);
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx || !image) return;
    const { axes, nodes, faces, owner, outline, vertices } = image;
    const frame = ctx.createImageData(width, height);
    const grey = [215, 224, 233];
    for (let i = 0; i < owner.length; i++) {
      if (owner[i] < 0) continue;
      const rgb = points ? grey : colours[faces[owner[i]].cell];
      frame.data[i*4] = rgb[0];
      frame.data[i*4+1] = rgb[1];
      frame.data[i*4+2] = rgb[2];
      frame.data[i*4+3] = 255;
    }
    const line = [21, 59, 86, 255], highlight = [255, 255, 255, 255];
    for (const p of outline) {
      const active = !points && [p, p-1, p-width].some(i => faces[owner[i]]?.cell === selected);
      frame.data.set(active ? highlight : line, p*4);
      if (active || faces.length < 400) frame.data.set(active ? highlight : line, (p+1)*4);
    }
    ctx.putImageData(frame, 0, 0);
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    if (points) for (const id of vertices) {
      ctx.beginPath();
      ctx.arc(nodes[id].x/2, nodes[id].y/2, id === selected ? 8 : vertices.length > 150 ? 3 : 6, 0, 2*Math.PI);
      ctx.fillStyle = "rgb(" + colours[id].join(",") + ")";
      ctx.fill();
      ctx.strokeStyle = id === selected ? "#152f4a" : "#fff";
      ctx.lineWidth = id === selected ? 2 : 1;
      ctx.stroke();
    }
    ctx.font = "bold 13px system-ui";
    ctx.textAlign = "center";
    axes.forEach((p, i) => {
      ctx.beginPath();
      ctx.moveTo(61, 278);
      ctx.lineTo(61 + 37*p.x, 278 + 37*p.y);
      ctx.strokeStyle = ctx.fillStyle = ["#a03c21", "#006654", "#2357a3"][i];
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillText("XYZ"[i], 61 + 52*p.x, 282 + 52*p.y);
    });
  }, [image, colours, points, selected]);

  if (!image) return <p>Surface unavailable at this angle or complexity. Numeric values remain available.</p>;
  return <canvas ref={canvas} width={width} height={height} role="img"
    aria-label={points ? "Point values on the outer mesh" : "Cell values on the outer mesh"}
    onClick={event => {
      if (event.currentTarget.closest("fieldset")?.disabled) return;
      const box = event.currentTarget.getBoundingClientRect();
      const x = (event.clientX - box.left) * width / box.width;
      const y = (event.clientY - box.top) * height / box.height;
      if (points) {
        let nearest = 24;
        for (const i of image.vertices) {
          const d = Math.hypot(image.nodes[i].x - x, image.nodes[i].y - y);
          if (d <= nearest) { nearest = d; inspect(i); }
        }
      } else {
        const face = image.faces[image.owner[Math.floor(x) + Math.floor(y) * width]];
        if (face) inspect(face.cell);
      }
    }} />;
}
