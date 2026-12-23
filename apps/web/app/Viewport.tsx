"use client";
import { useEffect, useRef, useState } from "react";
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Box, RotateCcw, Ruler, Plus, Minus, Scan } from "lucide-react";

type Props = {
  glass: boolean;
  outer: number;
  inner: number;
  length: number;
  material: number;
};
const colors = ["#e0e6ef", "#e5ad66", "#9aacc1", "#85bcd1"];

export default function Viewport({
  outer,
  inner,
  length,
  material,
  glass,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const action = useRef((command: string) => {});
  const [dimensions, setDimensions] = useState(true);
  const [fallback, setFallback] = useState(false);
  const [initial, setInitial] = useState(true);
  const ratio = length / outer;
  const valid =
    outer > inner && inner >= 0 && length > 0 && Math.max(outer, length) <= 1e6;
  useEffect(() => {
    if (!valid) return;
    const el = host.current!;
    let renderer: T.WebGLRenderer;
    try {
      renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setFallback(true);
      return;
    }
    setInitial(true);
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    const scene = new T.Scene();
    const camera = new T.OrthographicCamera(-2, 2, 2, -2, 0.01, 50);
    camera.position.set(3, 3.2, 5);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enablePan = false;
    controls.minZoom = 0.45;
    controls.maxZoom = 3;
    controls.saveState();
    const scale = 1 / Math.max(length, outer);
    const r = (outer * scale) / 2,
      hole = (inner * scale) / 2,
      h = (length * scale) / 2;
    // The edge highlights suggest a machining radius for display only.
    const b = Math.min(0.006, (r - hole) / 6, h / 8);
    const profile = [
      [hole, -h + b],
      [hole + b, -h],
      [r - b, -h],
      [r, -h + b],
      [r, h - b],
      [r - b, h],
      [hole + b, h],
      [hole, h - b],
      [hole, -h + b],
    ];
    const geometry =
      inner === 0
        ? new T.CylinderGeometry(r, r, 2 * h, 192)
        : new T.LatheGeometry(
            profile.map(([x, y]) => new T.Vector2(x, y)),
            192,
          );
    // Hard edges between the bore, bevels, and precision faces.
    const pos = geometry.attributes.position,
      normal = geometry.attributes.normal;
    for (let i = 0; inner > 0 && i < pos.count; i++) {
      const j = i % profile.length,
        angle = (Math.floor(i / profile.length) * 2 * Math.PI) / 192;
      const sy = j === 1 || j === 2 ? -1 : j === 5 || j === 6 ? 1 : 0;
      const radial = sy ? 0 : j === 3 || j === 4 ? 1 : -1;
      normal.setXYZ(i, Math.sin(angle) * radial, sy, Math.cos(angle) * radial);
    }
    // Procedural studio reflections and fine circumferential machining lines.
    const finish = new T.ShaderMaterial({
      transparent: glass,
      side: glass ? T.DoubleSide : T.FrontSide,
      uniforms: {
        isGlass: { value: glass },
        tint: { value: new T.Color(colors[Math.min(material, 3)]) },
        radius: { value: r },
        depth: { value: h },
      },
      vertexShader: `varying vec3 p,n;
      void main(){p=position;n=normalMatrix*normal;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
      fragmentShader: `varying vec3 p,n; uniform bool isGlass; uniform vec3 tint; uniform float radius,depth;
    void main(){
      vec3 N=normalize(n); float a=atan(N.x,N.z);
      float side=.17+.54*pow(abs(cos(2.*a+.94)),6.)+.21*pow(abs(cos(3.*a-.9)),8.);
      float radial=length(p.xz);
      float face=.63+.24*cos(2.*atan(p.x,p.z)+1.8);
      float f=mix(side,face,smoothstep(.54,.8,abs(N.y)));
      if(radial<radius-.009 && abs(p.y)<depth-.005) f*=.17+.35*abs(p.y)/depth;
      float line=(abs(N.y)>.7?radial:p.y);
      f+=.012*sin(950.*line)+.008*sin(640.*line);
      f+=.25*pow(1.-abs(N.z),5.);
      gl_FragColor=vec4(tint*f,1.);
      if(isGlass){
        float rim=pow(1.-abs(N.z),3.);
        float band=exp(-pow(abs(p.x*3.+p.z-0.35)*2.,2.));
        vec3 blue=mix(vec3(.1,.39,.54),vec3(.72,.91,1.),band);
        gl_FragColor=vec4(blue+rim*.42, .19+.3*band+.46*rim);
      }
      #include <colorspace_fragment>
    }`,
    });
    const ring = new T.Mesh(geometry, finish);
    scene.add(ring);
    const edges = new T.EdgesGeometry(geometry, 30);
    const stroke = new T.LineBasicMaterial({
      color: 0xffffff,
      opacity: 0.52,
      transparent: true,
    });
    scene.add(new T.LineSegments(edges, stroke));
    function draw() {
      renderer.render(scene, camera);
    }
    controls.addEventListener("change", () => {
      setInitial(false);
      draw();
    });
    const resize = new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: t } = el;
      if (!w || !t) return;
      renderer.setSize(w, t);
      const k = Math.min(w * 0.56, t * 0.61);
      camera.right = w / (2 * k);
      camera.left = -camera.right;
      camera.top = t / (2 * k);
      camera.bottom = -camera.top;
      camera.updateProjectionMatrix();
      draw();
    });
    resize.observe(el);
    action.current = (cmd) => {
      if (cmd === "reset") {
        controls.reset();
        setInitial(true);
      } else {
        camera.zoom = T.MathUtils.clamp(
          camera.zoom * (cmd === "in" ? 1.18 : 1 / 1.18),
          0.45,
          3,
        );
        camera.updateProjectionMatrix();
        setInitial(false);
      }
      draw();
    };
    return () => {
      resize.disconnect();
      controls.dispose();
      geometry.dispose();
      edges.dispose();
      stroke.dispose();
      finish.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [outer, inner, length, material, valid, glass]);
  return (
    <div className="viewport">
      <div className="canvas" ref={host} />
      <div className="viewlabel">
        <Box size={16} /> {fallback ? "Section view" : "3D viewport"}
      </div>
      <div className="tools">
        <button
          title="Toggle dimensions"
          aria-pressed={dimensions}
          onClick={() => setDimensions(!dimensions)}
        >
          <Ruler />
        </button>
        {!fallback && (
          <>
            <button
              title="Reset orientation"
              onClick={() => action.current("reset")}
            >
              <RotateCcw />
            </button>
            <button
              title="Full screen"
              onClick={() =>
                document.fullscreenElement
                  ? document.exitFullscreen()
                  : host.current?.parentElement?.requestFullscreen()
              }
            >
              <Scan />
            </button>
          </>
        )}
      </div>
      {!valid ? (
        <span className="center">Check dimensions</span>
      ) : fallback ? (
        <svg className="section" viewBox="-60 -60 120 120">
          <circle r="45" fill={colors[Math.min(material, 3)]} />
          <circle r={(45 * inner) / outer} fill="#182230" />
        </svg>
      ) : null}
      {valid && dimensions && initial && (
        <div
          className="dims"
          style={{ width: "min(56cqw,61cqh)", transform: "scaleX(1)" }}
        >
          <div
            className="diam"
            style={{
              width: 100 / Math.max(1, ratio) + "%",
              left: 50 - 50 / Math.max(1, ratio) + "%",
              top:
                (fallback
                  ? 0
                  : Math.max(
                      -14,
                      43 - (24 + 44 * ratio) / Math.max(1, ratio),
                    )) + "%",
            }}
          >
            <span>Ø {outer} mm</span>
          </div>
          {!fallback && (
            <div
              className="height"
              style={{
                height:
                  Math.max(6, (86 * length) / Math.max(outer, length)) + "%",
                right: 38 - 50 / Math.max(1, ratio) + "%",
              }}
            >
              <span>{length} mm</span>
            </div>
          )}
        </div>
      )}
      {!fallback && (
        <>
          <svg className="axis" viewBox="0 0 72 62">
            <path
              d="M30 7V38L58 49M30 38L9 52"
              fill="none"
              stroke="#8595a7"
              strokeWidth="1.5"
            />
            <text x="26" y="9" fill="#96ddbc">
              Y
            </text>
            <text x="60" y="54" fill="#ff9166">
              X
            </text>
            <text x="0" y="59" fill="#80baff">
              Z
            </text>
          </svg>
          <div className="hint">Drag to orbit · Scroll to zoom</div>
          <div className="zoom">
            <button title="Zoom in" onClick={() => action.current("in")}>
              <Plus />
            </button>
            <button title="Zoom out" onClick={() => action.current("out")}>
              <Minus />
            </button>
          </div>
        </>
      )}
    </div>
  );
}
