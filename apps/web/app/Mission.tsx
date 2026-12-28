import { useRef, useState } from "react";
import type { Design } from "./design";
import type { Scenario } from "./Radio";
import { file, fmt, post } from "./studyTools";

const fields = {
  altitude_km: ["Orbit altitude (km)", 550],
  elevation_deg: ["Minimum elevation (°)", 10],
  atmosphere_db: ["Atmospheric loss (dB)", 0.5],
  polarization_deg: ["Polarization angle (°)", 15],
  fade_db: ["Fade allowance (dB)", 1],
  field_limit_v_m: ["Field limit (V/m)", 0.001],
  panel_w: ["Panel peak (W)", 12],
  capacity_wh: ["Battery (Wh)", 20],
  initial_pct: ["Initial charge (%)", 75],
  reserve_pct: ["Reserve (%)", 25],
  efficiency_pct: ["One-way efficiency (%)", 90],
  force_n: ["Axial tension (N)", 20],
  modulus_gpa: ["Elastic modulus (GPa)", 69],
  yield_mpa: ["Yield strength (MPa)", 240],
} as const;

type Key = keyof typeof fields;
export type MissionSettings = Record<Key, number> & {
  name: string;
  station: string;
  schedule: unknown[];
  lenses?: unknown[];
  exposure?: unknown;
};
type Inputs = MissionSettings & { design: Design; radio: Scenario };
export type MissionDraft = Record<keyof MissionSettings, string>;

export function missionDraft(m: MissionSettings): MissionDraft {
  return {
    ...Object.fromEntries(Object.keys(fields).map(k => [k, String(m[k as Key])])),
    name: m.name, station: m.station,
    schedule: json(m.schedule), lenses: json(m.lenses ?? []), exposure: json(m.exposure ?? null),
  } as MissionDraft;
}

export function missionSettings(draft: MissionDraft): MissionSettings {
  const values = Object.fromEntries(Object.keys(fields).map(k => {
    const v = draft[k as Key];
    if (!v || !Number.isFinite(Number(v))) throw Error("Fill in " + fields[k as Key][0]);
    return [k, Number(v)];
  })) as Record<Key, number>;
  return {
    ...values, name: draft.name, station: draft.station,
    schedule: JSON.parse(draft.schedule), lenses: JSON.parse(draft.lenses),
    exposure: JSON.parse(draft.exposure),
  };
}

function readDraft(form: HTMLFormElement) {
  return Object.fromEntries(new FormData(form)) as MissionDraft;
}

type Result = {
  input_digest: string;
  issues: string[];
  link: Record<string, number>;
  contact: {
    visibility_min: number;
    span_min: number;
    adjusted_margin_db: number;
    rate_limit_kbps: number;
  };
  battery: { minimum_wh: number; reserve_margin_wh: number; end_wh: number };
  structure: {
    stress_mpa: number;
    axial_mode_hz: number;
    extension_um: number;
  };
  optics: { effective_focal_mm: number | null; back_focus_mm: number | null };
  environment: { erosion_um: number } | null;
  lightest_first: { stock: string; mass_g: number }[];
};
type Revision = {
  id: string;
  created: string;
  name: string;
  author: string | null;
};
type Preview = {
  mission: Inputs;
  result: Result;
  original?: string;
  local: boolean;
};
type Props = {
  design: Design;
  radio: Scenario;
  budget?: Record<string, number>;
  draft?: MissionDraft;
  setDraft: (draft: MissionDraft) => void;
  restore: (d: Design, r: Scenario) => void;
};

function schedule(minutes: number) {
  return [
    {
      minutes: Math.max(35, minutes),
      solar_pct: 0,
      load_w: 2,
      transmit_min: minutes,
    },
  ];
}

const json = (v: unknown) => JSON.stringify(v, null, 2);

export function Mission({ design, radio, budget, restore, draft, setDraft }: Props) {
  const [version, bump] = useState(0);
  const [pending, show] = useState<Preview>();
  const [history, list] = useState<Revision[]>();
  const [busy, lock] = useState(false);
  const [message, report] = useState("");
  const key = useRef<HTMLInputElement>(null);
  const active =
    pending?.local &&
    pending.mission.radio === radio &&
    pending.mission.design === design;
  const preview = pending?.local && !active ? undefined : pending;
  const value = preview?.result;
  async function run(action: (token: string) => Promise<void>) {
    lock(true);
    report("");
    const token = key.current?.value || "";
    if (key.current) key.current.value = "";
    try {
      await action(token);
    } catch (error) {
      report(String(error));
    } finally {
      lock(false);
    }
  }
  async function read(path: string, token: string) {
    const res = await fetch("/api/missions" + path, {
      cache: "no-store",
      headers: token ? { Authorization: "Bearer " + token } : {},
    });
    if (!res.ok)
      throw Error(
        "Cannot read revisions. Check reviewer credentials and server availability.",
      );
    return res.json();
  }
  async function inspect(mission: Inputs, original?: string) {
    show(undefined);
    const checked = await post<{ mission: Inputs; result: Result }>(
      "missions/preview",
      mission,
    );
    const local = mission.radio === radio && mission.design === design;
    if (
      local &&
      (!budget ||
        Object.entries(checked.result.link).some(
          ([key, v]) =>
            !Number.isFinite(budget[key]) ||
            Math.abs(v - budget[key]) > 1e-10 * Math.max(1, Math.abs(v)),
        ))
    ) {
      throw Error(
        "Mission and radio calculations disagree. Refresh both services before saving.",
      );
    }
    show({
      mission: local ? mission : checked.mission,
      result: checked.result,
      original,
      local,
    });
  }
  return (
    <details className="mission panel">
      <summary>Mission study · {design.name}</summary>
      <p>
        Combine the current link and selected workbench stock. Defaults are
        illustrative. Recheck mechanical inputs for the selected material. All
        times are in minutes.
      </p>
      <form
        key={version}
        onChange={(e) => {
          setDraft(readDraft(e.currentTarget));
          show(undefined);
          report("");
        }}
        onSubmit={(e) => {
          e.preventDefault();
          const form = readDraft(e.currentTarget);
          setDraft(form);
          void run(async () => {
            await inspect({ ...missionSettings(form), design, radio });
          });
        }}
      >
        <fieldset disabled={busy}>
          <label>
            Mission name
            <input
              name="name"
              maxLength={80}
              required
              defaultValue={draft?.name ?? "Camera pass"}
            />
          </label>
          <label>
            Station
            <input
              name="station"
              maxLength={80}
              required
              defaultValue={draft?.station ?? "Overhead pass"}
            />
          </label>
          {(Object.keys(fields) as Key[]).map((k) => (
            <label key={k}>
              {fields[k][0]}
              <input
                type="number"
                step="any"
                name={k}
                required
                defaultValue={draft?.[k] ?? fields[k][1]}
              />
            </label>
          ))}
        </fieldset>
        <p>
          Enter ordered slots as JSON. Transmission starts each slot and must
          total {fmt(radio.duration_min)} min. Solar input is a percentage of
          panel peak.
        </p>
        <label>
          Load schedule
          <textarea
            name="schedule"
            disabled={busy}
            required
            rows={6}
            defaultValue={draft?.schedule ?? json(schedule(radio.duration_min))}
          />
        </label>
        <details>
          <summary>Thin lenses and space exposure</summary>
          <label>
            Lens train · JSON
            <textarea
              disabled={busy}
              name="lenses"
              rows={4}
              defaultValue={draft?.lenses ?? json([])}
            />
          </label>
          <label>
            Exposure evidence · JSON or null
            <textarea
              disabled={busy}
              name="exposure"
              rows={4}
              defaultValue={draft?.exposure ?? json(null)}
            />
          </label>
        </details>
        <button disabled={busy || !budget}>Preview mission</button>
      </form>
      <div className="mission-actions">
        <label>
          Open mission JSON
          <input
            type="file"
            accept=".json"
            disabled={busy}
            onChange={(e) => {
              const data = e.target.files?.[0];
              e.target.value = "";
              if (data)
                void run(async () => {
                  if (data.size > 2000000)
                    throw Error("Use a mission file under 2 MB");
                  const doc = JSON.parse(await data.text());
                  show(undefined);
                  await inspect(doc.mission ?? doc, doc.result?.input_digest);
                });
            }}
          />
        </label>
        <label>
          Reviewer token if configured
          <input type="password" disabled={busy} ref={key} autoComplete="off" />
        </label>
        <button
          disabled={busy}
          onClick={() => void run(async (token) => list(await read("", token)))}
        >
          List mission revisions
        </button>
      </div>
      <p>
        History uses the shared database. Re-enter credentials for each archive
        action. Saving includes the full design and its source records.
      </p>
      {history?.length === 0 && <p>No revisions found</p>}
      {history?.map((item) => (
        <button
          key={item.id}
          disabled={busy}
          onClick={() =>
            void run(async (token) => {
              const saved = await read("/" + item.id, token);
              await inspect(saved.mission, saved.result.input_digest);
            })
          }
        >
          {item.name} · {item.created} · {item.author ?? "local"}
        </button>
      ))}
      {message && <p role="status">{message}</p>}
      {preview && value && (
        <section className="mission-results">
          <h3>
            {preview.mission.name} · {preview.mission.station}
          </h3>
          <p>
            {preview.mission.design.name} ·{" "}
            {
              preview.mission.design.stocks[preview.mission.design.selected]
                .name
            }{" "}
            · {preview.mission.radio.frequency_mhz} MHz
          </p>
          {preview.original && preview.original !== value.input_digest && (
            <p role="alert">Inputs differ from the archived digest.</p>
          )}
          <dl>
            {[
              ["Ideal pass (min)", value.contact.visibility_min],
              ["Scheduled span (min)", value.contact.span_min],
              ["Adjusted margin (dB)", value.contact.adjusted_margin_db],
              ["Rate ceiling (kb/s)", value.contact.rate_limit_kbps],
              ["Minimum energy (Wh)", value.battery.minimum_wh],
              ["Reserve margin (Wh)", value.battery.reserve_margin_wh],
              ["End energy (Wh)", value.battery.end_wh],
              ["Axial stress (MPa)", value.structure.stress_mpa],
              ["Extension (µm)", value.structure.extension_um],
              ["First axial mode (Hz)", value.structure.axial_mode_hz],
              ["Effective focal length (mm)", value.optics.effective_focal_mm],
              ["Back focus (mm)", value.optics.back_focus_mm],
              ["Surface erosion (µm)", value.environment?.erosion_um ?? null],
            ].map(([label, v]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{fmt(v as number | null)}</dd>
              </div>
            ))}
          </dl>
          {value.issues.map((issue, i) => (
            <p key={i}>Review · {issue}</p>
          ))}
          <p>
            Lightest eligible payload stock ·{" "}
            {value.lightest_first[0]?.stock ?? "none"}. Eligibility covers the
            workbench constraints only.
          </p>
          <p>
            Screening only. The circular overhead pass ignores Earth rotation.
            Thin lenses and axial rod calculations are independent
            approximations.
          </p>
          <div className="mission-actions">
            <button
              disabled={busy}
              onClick={() =>
                file(
                  "mission.json",
                  json({ mission: preview.mission, result: value }),
                  "application/json",
                )
              }
            >
              Export mission
            </button>
            {active ? (
              <button
                disabled={busy || !budget}
                onClick={() =>
                  void run(async (token) => {
                    const saved = await post<Revision>(
                      "missions",
                      preview.mission,
                      undefined,
                      token,
                    );
                    list(undefined);
                    report("Mission saved · " + saved.id);
                  })
                }
              >
                Save shared mission
              </button>
            ) : (
              <button
                disabled={busy}
                onClick={() => {
                  const m = preview.mission;
                  setDraft(missionDraft(m));
                  bump((v) => v + 1);
                  restore(m.design, {
                    ...m.radio,
                    channel_khz: m.radio.channel_khz ?? m.radio.bandwidth_khz,
                  });
                  show(undefined);
                  report(
                    "Draft and link replaced. Preview again before saving.",
                  );
                }}
              >
                Replace workbench and link
              </button>
            )}
          </div>
        </section>
      )}
    </details>
  );
}
