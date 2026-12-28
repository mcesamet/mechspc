"use client";
import { Mission, type MissionDraft } from "./Mission";
import type { Design } from "./design";
import { useEffect, useState } from "react";
import {
  Antenna,
  Activity,
  ChevronDown,
  Cpu,
  Download,
  RadioTower,
  RotateCcw,
  Satellite,
  Signal,
  Zap,
} from "lucide-react";
import { file, fmt } from "./studyTools";
import { LeanCheck } from "./LeanCheck";
import "./radio.css";

const initial = {
  phase_index: 1,
  aperture_m: 1,
  rolloff: 0,
  frequency_mhz: 2200,
  range_km: 1200,
  radial_kms: 3,
  tx_w: 2,
  tx_dbi: 3,
  rx_dbi: 25,
  losses_db: 3,
  channel_khz: 500,
  bandwidth_khz: 500,
  bitrate_kbps: 250,
  noise_k: 290,
  required_db: 10,
  voltage_v: 8,
  efficiency_pct: 40,
  overhead_w: 1,
  duration_min: 8,
  line_ohm: 50,
  load_ohm: 50,
};
export type Scenario = typeof initial;
type Key = keyof Scenario;
type Report = {
  solver: string;
  scenario: Scenario;
  budget: Record<string, number> & { bandwidth_ok: boolean };
  curve: { range_km: number; margin_db: number }[];
};
const groups: [string, typeof Antenna, [Key, string, string][]][] = [
  [
    "Radio path",
    RadioTower,
    [
      ["frequency_mhz", "Carrier", "MHz"],
      ["range_km", "Slant range", "km"],
      ["radial_kms", "Recession rate", "km/s"],
      ["tx_w", "Transmitter output", "W"],
      ["tx_dbi", "Transmit gain", "dBi"],
      ["rx_dbi", "Receive gain", "dBi"],
      ["losses_db", "Other path losses", "dB"],
    ],
  ],
  [
    "Receiver & signal",
    Signal,
    [
      ["channel_khz", "Channel width", "kHz"],
      ["bandwidth_khz", "Noise bandwidth", "kHz"],
      ["bitrate_kbps", "Bit rate", "kb/s"],
      ["rolloff", "Pulse roll-off", "0–1"],
      ["noise_k", "System noise temp.", "K"],
      ["required_db", "Required Eb/N₀", "dB"],
    ],
  ],
  [
    "Wave physics",
    Activity,
    [
      ["phase_index", "Sample phase index", "n"],
      ["aperture_m", "Largest aperture", "m"],
    ],
  ],
  [
    "Electronics",
    Cpu,
    [
      ["voltage_v", "Bus voltage", "V"],
      ["efficiency_pct", "PA efficiency", "%"],
      ["overhead_w", "Auxiliary power", "W"],
      ["duration_min", "Contact time", "min"],
      ["line_ohm", "Line impedance", "Ω"],
      ["load_ohm", "Resistive load", "Ω"],
    ],
  ],
];
const metrics: [string, typeof Antenna, [string, string, string][]][] = [
  [
    "Link budget",
    Antenna,
    [
      ["eirp_dbm", "EIRP", "dBm"],
      ["path_loss_db", "Free-space loss", "dB"],
      ["received_dbm", "Received power", "dBm"],
      ["noise_dbm", "Noise floor", "dBm"],
      ["snr_db", "Signal to noise", "dB"],
      ["eb_n0_db", "Eb/N₀", "dB"],
    ],
  ],
  [
    "Electromagnetics",
    Activity,
    [
      ["wavelength_m", "Vacuum wavelength", "m"],
      ["medium_wavelength_m", "Sample wavelength", "m"],
      ["period_s", "Wave period", "s"],
      ["photon_j", "Photon energy", "J"],
      ["wavenumber_rad_m", "Vacuum wavenumber", "rad/m"],
      ["effective_area_m2", "Receive area", "m²"],
      ["screen_m", "Screening distance", "m"],
      ["far_field_m", "Fraunhofer distance", "m"],
      ["field_v_m", "RMS electric field", "V/m"],
      ["flux_w_m2", "Power density", "W/m²"],
      ["vswr", "VSWR", ": 1"],
      ["mismatch_db", "Mismatch loss", "dB"],
      ["delay_ms", "One-way delay", "ms"],
    ],
  ],
  [
    "Signal & data",
    Signal,
    [
      ["occupied_khz", "Occupied bandwidth", "kHz"],
      ["doppler_hz", "Doppler shift", "Hz"],
      ["capacity_kbps", "Shannon limit", "kb/s"],
      ["bpsk_ber", "Ideal BPSK error rate", ""],
      ["data_mb", "Raw data per contact", "MB"],
    ],
  ],
  [
    "Transmitter power",
    Zap,
    [
      ["bus_w", "Bus demand", "W"],
      ["current_a", "Bus current", "A"],
      ["tx_heat_w", "PA loss + auxiliary", "W"],
      ["energy_wh", "Energy per contact", "Wh"],
    ],
  ],
];
const storageKey = "mechspc.radio.v1";
function Curve({ curve }: { curve: Report["curve"] }) {
  const top = Math.max(0, curve[0].margin_db) + 2,
    bottom = Math.min(0, curve[curve.length - 1].margin_db) - 2;
  const y = (db: number) => 18 + (166 * (top - db)) / (top - bottom);
  const x = (i: number) => 56 + i * 10;
  return (
    <section className="panel rf-curve">
      <div className="line">
        <h2>
          <Activity />
          Margin vs. distance
        </h2>
        <small>Log range · km</small>
      </div>
      <svg
        viewBox="0 0 700 220"
        role="img"
        aria-label="Link margin in decibels versus slant range in kilometers"
      >
        {Array.from({ length: 5 }, (_, i) => {
          const n = i * 15;
          return (
            <g key={i}>
              <line x1={x(n)} x2={x(n)} y1="18" y2="185" stroke="var(--line)" />
              <text x={x(n)} y="210" textAnchor="middle">
                {fmt(curve[n].range_km)}
              </text>
            </g>
          );
        })}
        {[top, 0, bottom].map((v) => (
          <g key={v}>
            <text x="48" y={y(v) + 4} textAnchor="end">
              {v.toFixed(1)}
            </text>
            <line
              x1="56"
              x2="656"
              y1={y(v)}
              y2={y(v)}
              stroke={v === 0 ? "var(--accent)" : "var(--line)"}
              strokeDasharray={v === 0 ? "6 4" : "0"}
            />
          </g>
        ))}
        <polyline
          points={curve.map((p, i) => x(i) + "," + y(p.margin_db)).join(" ")}
          fill="none"
          stroke="var(--signal)"
          strokeWidth="3"
        />
        <circle
          cx={x(30)}
          cy={y(curve[30].margin_db)}
          r="6"
          fill="var(--signal)"
          stroke="var(--paper)"
          strokeWidth="2"
        />
      </svg>
      <small>
        Dot · current range &nbsp; / &nbsp; dashed line · 0 dB threshold.
        Doubling the distance costs 6.02 dB in free space.
      </small>
    </section>
  );
}

export default function Radio({ design, apply, scenario, update, restoreLocal, mission, editMission }: {
  design: Design;
  apply: (d: Design) => void;
  scenario?: Scenario;
  restoreLocal: boolean;
  update: (value: Scenario) => void;
  mission?: MissionDraft;
  editMission: (draft: MissionDraft) => void;
}) {
  const draft = scenario ?? initial;
  const [state, set] = useState<{
    input: Scenario;
    report?: Report;
    error?: string;
  }>();
  useEffect(() => {
    if (scenario) return;
    if (!restoreLocal) return update(initial);
    try {
      const data = JSON.parse(localStorage.getItem(storageKey) ?? "null");
      const merged = { ...initial, channel_khz: data?.bandwidth_khz ?? initial.channel_khz, ...data };
      if (data && Object.keys(initial).every((k) => Number.isFinite(merged[k])))
        return update(Object.fromEntries(Object.keys(initial).map(k => [k, merged[k]])) as Scenario);
    } catch {}
    update(initial);
  }, [scenario, update, restoreLocal]);
  useEffect(() => {
    if (!scenario) return;
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      try {
        if (Object.values(draft).some((v) => !Number.isFinite(v)))
          throw Error("Fill in all scenario values.");
        const res = await fetch("/api/radio", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(draft),
          signal: ctrl.signal,
        });
        if (!res.ok) {
          const problem = await res.json().catch(() => null);
          const msg = problem?.error;
          const fields = groups.flatMap((g) => g[2]);
          const field = fields.find(([key]) => msg?.startsWith(key + " "));
          throw Error(
            field
              ? msg.replace(field[0], field[1])
              : msg || "Radio service unavailable. Check the Rust service.",
          );
        }
        const report = await res.json();
        if (!ctrl.signal.aborted) {
          set({ input: draft, report });
          try {
            localStorage.setItem(storageKey, JSON.stringify(draft));
          } catch {}
        }
      } catch (e) {
        if (!ctrl.signal.aborted) set({ input: draft, error: String(e) });
      }
    }, 130);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [draft, scenario]);
  const current = state?.input === draft ? state : null;
  const report = current?.report,
    b = report?.budget;
  const issues = b ? [
    draft.range_km * 1000 < b.screen_m && "Inside far-field boundary",
    !b.bandwidth_ok && "Insufficient bandwidth",
    draft.bitrate_kbps > b.capacity_kbps && "Above capacity",
    b.margin_db < 0 && "Margin deficit",
  ].filter(Boolean) : [];
  const ok = issues.length === 0;
  return (
    <div className="dev rf">
      <div className="intro">
        <div>
          <div className="crumb">
            <Satellite />
            Communications · Satellite to ground
          </div>
          <h1>Telemetry link</h1>
        </div>
        <div className="dev-actions">
          <button onClick={() => update({ ...initial })}>
            <RotateCcw />
            Reset link
          </button>
          <button
            disabled={!report}
            onClick={() =>
              report &&
              file(
                "mechspc-telemetry.json",
                JSON.stringify(report, null, 2),
                "application/json",
              )
            }
          >
            <Download />
            Export link
          </button>
        </div>
      </div>
      <Mission draft={mission} setDraft={editMission} design={design} radio={draft} budget={b} restore={(d,r)=>{apply(d);update(r);}}/>
      <div className="rf-layout">
        <div className="panel rf-controls">
          {groups.map(([label, Icon, fields], i) => (
            <details key={label} open={i < 2}>
              <summary>
                <Icon />
                {label}
                <ChevronDown />
              </summary>
              {fields.map(([key, title, unit]) => (
                <label key={key} className="field">
                  {title}
                  <span>
                    <input
                      aria-label={title}
                      type="number"
                      step="any"
                      value={Number.isFinite(draft[key]) ? draft[key] : ""}
                      onChange={(e) =>
                        update({ ...draft, [key]: e.target.valueAsNumber })
                      }
                    />
                    {unit}
                  </span>
                </label>
              ))}
            </details>
          ))}
          <small>
            Valid inputs are remembered in this browser when storage is
            available.
          </small>
        </div>
        <div>
          {current?.error ? (
            <p className="panel" role="alert">
              {current.error}
            </p>
          ) : report && b ? (
            <>
              <div className="panel rf-summary">
                <div>
                  <small>Link margin</small>
                  <strong
                    className={b.margin_db >= 0 ? "positive" : "negative"}
                  >
                    {b.margin_db > 0 ? "+" : ""}
                    {b.margin_db.toFixed(2)} dB
                  </strong>
                </div>
                <div>
                  <small>Received power</small>
                  <strong>{b.received_dbm.toFixed(2)} dBm</strong>
                </div>
                <div>
                  <small>Bus demand</small>
                  <strong>{fmt(b.bus_w)} W</strong>
                </div>
                <span className={"status " + (ok ? "" : "over")}>
                  {ok ? "Meets model limits" : issues.join(" · ")}
                </span>
              </div>
              {draft.range_km * 250 < b.screen_m && (
                <p className="panel" role="alert">
                  Distances below {fmt(b.screen_m)} m in this sweep fall
                  outside the separation estimate. Treat those values as extrapolations.
                </p>
              )}
              <LeanCheck radio={report} />
              <Curve curve={report.curve} />
              <div className="rf-results">
                {metrics.map(([name, Icon, entries]) => (
                  <section key={name} className="panel">
                    <h2>
                      <Icon />
                      {name}
                    </h2>
                    {entries.map(([key, label, unit]) => (
                      <div className="line" key={key}>
                        <small>{label}</small>
                        <b>
                          {key === "bpsk_ber" && b[key] === 0
                            ? "< 1e−300"
                            : fmt(b[key])}{" "}
                          {unit}
                        </b>
                      </div>
                    ))}
                  </section>
                ))}
              </div>
            </>
          ) : (
            <p>Calculating link…</p>
          )}
        </div>
      </div>
      <section className="panel rf-info">
        <h2>Model assumptions</h2>
        <p>
          One-way, unobstructed far-field link with constant gains. Electric
          field and power density are ideal values before other path losses.
          Positive recession gives a negative Doppler shift. Other losses
          exclude transmit mismatch.
        </p>
        <p>
          Coherent uncoded BPSK in white Gaussian noise, raised-cosine shaping and
          one bit per symbol. The bit error estimate assumes sufficient
          bandwidth and perfect synchronization. Raw data excludes coding and
          protocol overhead. Energy assumes continuous transmission for the
          contact. Channel width sets capacity and the bandwidth limit. Noise
          bandwidth sets receiver noise.
        </p>
        <p>
          Sample index changes only the comparison wavelength. The link stays
          in vacuum. The separation screen uses the largest of the Fraunhofer distance,
          ten wavelengths and ten antenna dimensions. This is a heuristic.
        </p>
        <small>
          Rust · {report?.solver ?? "radio"} · Illustrative inputs only. This model does not
          establish spectrum authorization, pointing, ground visibility, or
          hardware suitability.
        </small>
      </section>
    </div>
  );
}
