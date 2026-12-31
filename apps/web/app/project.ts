import { checkCalibration, type Calibration } from "./instruments/calibration";
import { example, type Design } from "./design";
import type { Scenario } from "./Radio";
import type { MissionSettings } from "./Mission";
import { attachment, recording, type Attachment } from "./instruments/acquisition";
import { checkGridReference, type GridReference } from "./fields/reference";
import { checkStudy, type ProbeStudy } from "./instruments/openfoam";
import { object, parseProject, seal, sha256, unseal } from "./archive";
import { post } from "./studyTools";

export type Project = {
  design?: Design;
  radio?: Scenario;
  mission?: MissionSettings;
  capture?: Attachment;
  calibration?: Calibration;
  probes?: ProbeStudy;
  grid?: GridReference;
};
export type Preview = { project: Project; source: string; warnings: string[] };
// Only design, radio and mission inputs go to local calculation services.
// Keep raw device messages and probe files in the tab.
async function validate(project: Project, source: string, signal: AbortSignal): Promise<Preview> {
  const warnings: string[] = [];
  const checked: Project = {};
  if (project.grid !== undefined) checked.grid = checkGridReference(project.grid);
  if (project.probes !== undefined) {
    checkStudy(project.probes);
    if (project.probes.sha256 !== await sha256(project.probes.source))
      throw Error("Probe source checksum mismatch");
    checked.probes = project.probes;
  }
  if (project.capture !== undefined) {
    if (!object(project.capture) || !object(project.capture.recording))
      throw Error("Invalid capture attachment");
    checked.capture = attachment(project.capture);
  }
  if (project.calibration !== undefined) {
    await checkCalibration(project.calibration, checked.capture, sha256);
    checked.calibration = project.calibration;
    warnings.push("Recheck the original calibration document locally in Instruments. Traceability requires independent review.");
  }
  if (project.design !== undefined) {
    if (!object(project.design)) throw Error("Invalid design");
    const preview = await post<{design: Design; warnings: string[]}>("exchange/preview", {
      format: "project", base: example, text: JSON.stringify(project.design),
    }, signal);
    checked.design = preview.design;
    warnings.push(...preview.warnings.slice(1));
    await post("compare", checked.design, signal);
  }
  let budget: Record<string, number> | undefined;
  if (project.radio !== undefined) {
    if (!object(project.radio) || Object.values(project.radio).some(v => v !== null && !Number.isFinite(v)))
      throw Error("Check the radio settings");
    const link = await post<{scenario: Scenario; budget: Record<string, number>}>("radio", project.radio, signal);
    checked.radio = { ...link.scenario, channel_khz: link.scenario.channel_khz ?? link.scenario.bandwidth_khz };
    budget = link.budget;
  }
  if (project.mission !== undefined) {
    if (!checked.design || !checked.radio || !object(project.mission) ||
        "design" in project.mission || "radio" in project.mission)
      throw Error("A mission requires one shared design and radio scenario");
    const study = await post<{
      mission: MissionSettings & {design: Design; radio: Scenario};
      result: {link: Record<string, number>};
    }>("missions/preview", { ...project.mission, design: checked.design, radio: checked.radio }, signal);
    if (Object.entries(study.result.link).some(([key, v]) =>
      !budget || !Number.isFinite(budget[key]) || Math.abs(v - budget[key]) > 1e-10 * Math.max(1, Math.abs(v))))
      throw Error("Mission and radio calculations disagree. Check both services.");
    const { design, radio, ...settings } = study.mission;
    checked.mission = settings;
  }
  if (!Object.keys(checked).length) throw Error("Empty project");
  return { project: checked, source, warnings };
}

export async function pack(project: Project, signal: AbortSignal) {
  if (!project.design) throw Error("Choose a design first");
  const { project: payload } = await validate(project, "Draft", signal);
  // Keep local catalog references in the saved original. Loading on a new
  // workstation passes through the exchange adapter, which detaches them.
  payload.design = project.design;
  return seal(payload);
}

export async function openProject(text: string, signal: AbortSignal): Promise<Preview> {
  const doc = parseProject(text);
  const project = await unseal(doc);
  if (project) return validate(project, project.calibration
    ? "Version 5 · capture and calibration reference checksums verified"
    : project.grid
    ? "Version 4 · project checksum verified · external grid needed"
    : project.probes
    ? "Version 3 · project and probe checksums verified"
    : "Version 2 · checksum verified", signal);
  if (doc.format === "mechspc.capture/1") {
    const data = recording(text);
    return validate({ capture: { recording: data, frozen_ms: data.packets.at(-1)!.elapsed_ms,
      tolerance_us: 1000 } }, "Capture · default tolerance 1,000 µs", signal);
  }
  if (doc.format !== undefined && doc.format !== "mechspc.project/1" && doc.format !== "mechspc.mission/1")
    throw Error("Unsupported project version");
  if (doc.format === "mechspc.mission/1" || "mission" in doc || ("schedule" in doc && "radio" in doc)) {
    const study = "mission" in doc ? doc.mission : doc;
    if (!object(study)) throw Error("Invalid mission");
    const { design, radio, ...mission } = study;
    return validate({ design, radio, mission } as Project, "Mission JSON · no checksum", signal);
  }
  if ("scenario" in doc)
    return validate({ radio: doc.scenario as Scenario }, "Radio JSON · no checksum", signal);
  const design = "design" in doc ? doc.design : doc;
  return validate({ design: design as Design }, "Design JSON · no checksum", signal);
}
