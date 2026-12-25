import { useEffect, useRef } from "react";
import { useQuietState, useWorkspaceChanges, workspaceReady } from "./bridge.js";
import { HelpLink, openHelpAt } from "./MenuControls.jsx";

// One line under everything: the active tool and its hint, what the placement is, the running job, the GPU, how the
// layout reads against the site measurements, the selection and the view readout. Each part hides when it has nothing to say. Job and GPU are polled from the page's jobStatus and
// gpuStatus; the accuracy figure is worked out again at most every TICK_MS after the page changes (drags included).
const TICK_MS = 250;
const GOOD_M = 0.00635; // a quarter inch, the accuracy target
const FAIR_M = 0.015;

const inches = () => {
  try { return ["ft", "in"].includes(localStorage.getItem("openpoint_measure_unit") || "ft"); } catch (e) { return true; }
};
const len = (m, inch) => (inch ? `${(m / 0.0254).toFixed(2)}"` : `${(m * 1000).toFixed(1)} mm`);
const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

// Only a part given shrink gives way (with an ellipsis) when the line is too long; the rest keep their width.
function Part({ children, color, onClick, title, shrink = false, ...rest }) {
  const style = { color: color || "var(--ink)", whiteSpace: "nowrap", cursor: onClick ? "pointer" : "default",
    textShadow: color ? `0 0 6px ${color}` : undefined, background: "none", border: 0, padding: 0, font: "inherit",
    flex: shrink ? "0 1 auto" : "none", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", textAlign: "left" };
  return onClick
    ? <button type="button" style={style} onClick={onClick} title={title} {...rest}>{children}</button>
    : <span style={style} title={title} {...rest}>{children}</span>;
}
const Sep = () => <span style={{ color: "var(--line)" }}>|</span>;

// A running job: the progress window. Otherwise the Messages tab at the bottom, opening the panel if it is shut.
function showTab(name) {
  if (panelShut("bottom")) document.getElementById("bottomCollapseTab")?.click();
  window.dispatchEvent(new CustomEvent("workspace:showtab", { detail: name }));
}
function openLog() {
  if (jobStatus) { window.dispatchEvent(new Event("workspace:showprogress")); return; }
  showTab("messages");
  const out = document.getElementById("out");
  if (out) { out.style.display = "block"; out.scrollTop = out.scrollHeight; } // hidden until a first message
}
const openMeasurements = () => showTab("measurements");
const newestLine = () => (document.getElementById("out")?.value || "").trimEnd().split("\n").pop().trim();

export default function StatusBar() {
  useWorkspaceChanges();
  const [job, setJob] = useQuietState(null);
  const [gpu, setGpu] = useQuietState(null);
  const [acc, setAcc] = useQuietState(null);
  const [msg, setMsg] = useQuietState("");
  const dirty = useRef(true);
  useEffect(() => {
    const mark = () => { dirty.current = true; };
    window.addEventListener("workspace:changed", mark);
    const id = setInterval(() => {
      if (!workspaceReady()) return;
      const j = jobStatus;
      setJob(j ? { phase: j.phase, detail: j.detail, s: Math.floor((Date.now() - j.t0) / 1000), stalled: !!j.stalled, gpu: j.gpu } : null);
      setGpu(gpuStatus ? { usable: !!gpuStatus.gpu_usable, name: gpuStatus.device_name || "", notes: gpuStatus.notes || "",
        on: !!document.getElementById("cbGpu")?.checked } : null);
      setMsg(newestLine());
      if (!dirty.current) return;
      dirty.current = false;
      const a = measurements.length ? accuracyReport() : null;
      setAcc(a && a.diff ? { med: a.diff.median_m, loo: a.loo ? a.loo.median_m : null, within: (a.loo || a.diff).within,
        n: (a.loo || a.diff).n } : null);
    }, TICK_MS);
    return () => { clearInterval(id); window.removeEventListener("workspace:changed", mark); };
  }, []);

  const ready = workspaceReady();
  const live = ready ? [...selection].filter((i) => S[i] && !S[i].deleted) : [];
  const locked = live.filter((i) => S[i].lock).length;
  const inch = inches();
  const judged = acc && (acc.loo ?? acc.med);
  const accColor = acc && (judged <= GOOD_M ? "var(--good)" : judged <= FAIR_M ? "var(--warn)" : "var(--bad)");
  const parts = [];
  if (job) parts.push(
    <Part key="job" data-status-job shrink color={job.stalled ? "var(--warn)" : "var(--accent)"} onClick={openLog}
      title={`How long the running job has been going, and what it is doing: ${job.phase}${job.detail ? `: ${job.detail}` : ""}. Click to see its messages`}>
      {clock(job.s)} {job.stalled ? "Stuck? " : ""}{job.phase}{job.detail ? `: ${job.detail}` : ""}
    </Part>);
  else if (msg) parts.push(
    <Part key="msg" data-status-message shrink color="var(--dim)" onClick={openLog}
      title={`The newest message: ${msg}. Click for the Messages tab`}>{msg}</Part>);
  if (gpu) parts.push(
    <Part key="gpu" data-status-gpu color={gpu.usable && job && job.gpu ? "var(--accent)" : undefined}
      title={gpu.usable ? "Whether jobs use the graphics card (Settings, Resources)" : `No usable graphics card: ${gpu.notes}`}>
      {!gpu.usable ? "GPU: none" : job && job.gpu ? "GPU busy" : gpu.on ? "GPU on" : "GPU off"}
      {gpu.usable && gpu.name ? <span style={{ color: "var(--dim)" }}> {gpu.name}</span> : null}
    </Part>);
  if (acc) parts.push(
    <Part key="acc" data-status-accuracy color={accColor} onClick={openMeasurements}
      title="How the layout reads against your site measurements between two scans: the median difference as placed, the median with each measurement left out of the settle (LOO), and how many are within a quarter inch. Green within a quarter inch, amber within 15 mm. Click for the Measurements tab">
      Measurements: median {len(acc.med, inch)}{acc.loo !== null ? ` · LOO ${len(acc.loo, inch)}` : ""} · {acc.within}/{acc.n} within {inch ? "¼\"" : "6.35 mm"}
    </Part>);
  if (live.length) parts.push(
    <Part key="sel" data-status-selection title="Scans selected, and how many of those are locked">
      {live.length} selected{locked ? `, ${locked} locked` : ""}
    </Part>);
  // The page script fills these by id (text, hover text, classes, display); React never gives them children or a
  // changing prop, so a re-render leaves them alone. workspace.css styles them and draws their separators.
  return (
    <div data-statusbar style={{ display: "flex", alignItems: "center", gap: 10, height: 22, padding: "0 10px",
      overflow: "hidden", background: "var(--panel)", borderTop: "1px solid var(--line)", fontFamily: "var(--mono)",
      fontSize: 11, boxShadow: "inset 0 1px 0 color-mix(in srgb, var(--accent) 30%, transparent)" }}>
      <span id="activeToolLabel" className="sbPage" title="The active tool - Escape always returns to Navigate" />
      <span id="hint" className="sbPage" />
      <span id="jobNotice" className="sbPage" />
      <span id="staleWarn" className="sbPage" />
      <button type="button" id="stateLine" className="sbPage" onClick={openLog} />
      {parts.map((p) => [<Sep key={`s${p.key}`} />, p])}
      <span id="hud" className="sbPage"><span id="hudBuild" /><span id="hudCam" /></span>
      <span style={{ marginLeft: "auto", flex: "none" }}><HelpLink anchor="statusBar" onHelp={openHelpAt} /></span>
    </div>
  );
}
