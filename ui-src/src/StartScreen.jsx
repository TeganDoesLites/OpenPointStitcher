import { useState, useSyncExternalStore } from "react";
import { Button, Checkbox, Group, NativeSelect, Paper, ScrollArea, Stack, Text, TextInput, UnstyledButton } from "@mantine/core";
import { MenuModal } from "./MenuControls.jsx";

// The start screen and its dialogs. The page script owns the logic (fetches, uploads, opening a project) and writes
// what to show into window.gateUI, then calls bump() to redraw. Buttons with an id are bound by the page script at
// load, so they stay rendered (hidden with display) rather than unmounted.
let version = 0;
const listeners = new Set();
const gateUI = {
  projects: null, unreachable: false, recent: null, legacy: false, legacyPath: "", error: "", opening: null, job: null,
  open: { newProject: false, legacy: false, jobRunning: false, openExisting: false, importPane: false },
  imp: { name: "", mode: "new", busy: false, folder: null, uploads: [], removed: [], error: "", over: false, seq: 0 },
  bump() { version += 1; listeners.forEach((l) => l()); },
  set(patch) { Object.assign(gateUI, patch); gateUI.bump(); },
  show(patch) { Object.assign(gateUI.open, patch); gateUI.bump(); },
};
window.gateUI = gateUI;
const useGate = () => useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => version);

const TITLE_STYLES = [["1", "Side to side"], ["2", "Top to bottom"], ["3", "Stacked"]];
const TITLE_KEY = "openpoint_start_title";
function storedTitleStyle() {
  let v = null;
  try { v = localStorage.getItem(TITLE_KEY); } catch (e) { /* storage blocked: use the default */ }
  return TITLE_STYLES.some(([k]) => k === v) ? v : "1";
}

// The start panel's secondary actions: outlined, see-through and quieter than the main one.
const GHOST = { variant: "default", bg: "transparent", c: "dimmed", fw: 400 };
const click = (id) => () => document.getElementById(id)?.click();
const when = (iso) => window._fmtWhen(iso);
// When this copy was built, always in UTC whatever the computer's time zone. A copy built without the launchers has no
// time recorded, and says so.
export function builtText(stamp) {
  const m = /^(\d{4}-\d\d-\d\d)T(\d\d:\d\d)(:\d\d)?Z$/.exec(stamp || "");
  return m ? `built ${m[1]} ${m[2]} UTC` : "build time not recorded";
}
function projectMeta(p) {
  const scans = p.n_scans_raw ? `${p.n_scans_raw} scan(s)` : "No scans yet, click to add some";
  const used = p.last_opened ? `, last opened ${when(p.last_opened)}`
    : p.last_modified ? `, last saved ${when(p.last_modified)}` : ", never opened";
  return <>{scans}{used}{p.error && <> - <span style={{ color: "var(--bad)" }}>{p.error}</span></>}</>;
}

// One row per project; the whole row opens it. withThumb (the Open existing dialog) adds its cached picture.
function ProjectList({ id, list, withThumb, emptyText }) {
  const opening = gateUI.opening;
  let body;
  if (list === null) body = <Text className="gateEmpty">{emptyText || "Loading…"}</Text>;
  else if (!list.length) body = <Text className="gateEmpty">No projects yet - start a new one.</Text>;
  else body = list.map((p) => (
    <UnstyledButton key={p.name} w="100%" className={withThumb ? "modalRow" : "projectRow"} data-open={p.name}
      onClick={() => window.gateOpenProject(p.name)}
      style={opening ? { cursor: "progress", opacity: opening === p.name ? 1 : 0.55,
        borderColor: opening === p.name ? "var(--accent)" : undefined } : undefined}>
      {withThumb && (
        <div className="modalThumb">
          <img src={`/api/projects/${encodeURIComponent(p.name)}/thumbnail.png`} alt="" loading="lazy"
            onError={(e) => { e.currentTarget.style.display = "none"; }} />
        </div>
      )}
      <div className={withThumb ? "pinfo" : undefined}>
        <div className="pname">{p.name}</div>
        <div className="pmeta">{opening === p.name ? "Opening..." : projectMeta(p)}</div>
      </div>
    </UnstyledButton>
  ));
  return <div id={id}>{body}</div>;
}

const ErrorLine = ({ id, text }) => (
  <Text id={id} size="xs" c="var(--bad)" my={6} style={{ display: text ? undefined : "none" }}>{text}</Text>
);

function DialogButtons({ children }) {
  return <Group gap={8} grow mt="md">{children}</Group>;
}

function NewProjectDialog() {
  return (
    <MenuModal centered opened={gateUI.open.newProject} onClose={click("newProjectCancel")} title="New project" size={440}
      marker="newProjectOverlay">
      <div id="newProjectOverlay">
        <TextInput id="gateNewName" placeholder="Project name, e.g. the venue's name" maxLength={64} />
        <ErrorLine text={gateUI.error} />
        <DialogButtons>
          <Button id="gateNewCreate">Create</Button>
          <Button id="newProjectCancel" variant="default">Cancel</Button>
        </DialogButtons>
      </div>
    </MenuModal>
  );
}

function LegacyDialog() {
  return (
    <MenuModal centered opened={gateUI.open.legacy} onClose={click("legacyCancel")} title="Import existing work" size={440}
      marker="legacyOverlay">
      <div id="legacyOverlay">
        <Text size="sm" c="dimmed" mb={8}>
          Found a saved placement from before projects existed (<span id="legacyPath">{gateUI.legacyPath}</span>). This
          imports it, and every scan currently in the scans folder, into a new project - your originals are untouched
          either way.
        </Text>
        <TextInput id="gateLegacyName" placeholder="Name for this project" maxLength={64} />
        <ErrorLine text={gateUI.error} />
        <DialogButtons>
          <Button id="gateLegacyGo">Import existing work</Button>
          <Button id="legacyCancel" variant="default">Cancel</Button>
        </DialogButtons>
      </div>
    </MenuModal>
  );
}

// Shown instead of blocking when opening a project would stop a running job. Closing it means "Keep waiting".
function JobRunningDialog() {
  const j = gateUI.job;
  return (
    <MenuModal centered opened={gateUI.open.jobRunning} onClose={click("jobRunningKeepWaiting")} title="A job is running"
      size={440} marker="jobRunningModal">
      <div id="jobRunningModal">
        <Stack id="jobRunningModalBody" gap={8}>
          {j && <>
            <Text size="sm">{j.kind} is running in <b>{j.project}</b>{j.detail && ` (${j.detail})`},{" "}
              {j.mins}m {j.secs}s elapsed.</Text>
            <Text size="sm">Opening this project will stop it. Pairs already finished are kept in the run report. Your
              placement is not changed.</Text>
          </>}
        </Stack>
        <DialogButtons>
          <Button id="jobRunningKeepWaiting" variant="default">Keep waiting</Button>
          <Button id="jobRunningStop" variant="default">Stop it and open</Button>
        </DialogButtons>
      </div>
    </MenuModal>
  );
}

function OpenExistingDialog() {
  return (
    <MenuModal centered opened={gateUI.open.openExisting} onClose={click("openExistingCancel")} title="Open a project"
      size={620} marker="openExistingModal">
      <div id="openExistingModal">
        <ProjectList id="openExistingList" list={gateUI.openList ?? null} withThumb />
        <Button id="openExistingCancel" variant="default" fullWidth mt="sm">Cancel</Button>
      </div>
    </MenuModal>
  );
}

// One line per file sent, or per scan removed earlier: name, size or date, what happened, and any choice to make.
function ImportRow({ r, name, info, children }) {
  const colour = r.state === "ok" ? "var(--good)" : r.state === "bad" ? "var(--bad)" : "var(--dim)";
  return (
    <Group className="importRow" data-file={r.file} gap={8} px={8} py={5} wrap="wrap">
      <Text className="nm" size="sm" title={r.file} style={{ flex: 1, minWidth: 0 }} truncate>{name}</Text>
      <Text className="mini" component="span">{info}</Text>
      <Text className="st" component="span" size="sm" c={colour}>{r.status}</Text>
      {children}
    </Group>
  );
}

const ListBox = ({ id, children }) => (
  <Paper withBorder bg="var(--field)" mb={10}><ScrollArea.Autosize mah={260} id={id} p={4} offsetScrollbars>{children}</ScrollArea.Autosize></Paper>
);

// Import scans, into a new project or the open one (File > Import scans). A file dropped anywhere on the dialog,
// backdrop included, is taken; the browser never navigates away to show it.
function ImportDialog() {
  const imp = gateUI.imp;
  const setOver = (over) => { if (imp.over !== over) { imp.over = over; gateUI.bump(); } };
  const go = imp.busy ? "Waiting for files to finish…"
    : imp.mode === "new" ? "Import selected & open" : "Import selected & reload the project";
  return (
    <MenuModal centered opened={gateUI.open.importPane} onClose={click("gateImportCancel")} size={560} marker="gateImportPane"
      title={<span id="gateImportTitle">{`Import scans into "${imp.name}"`}</span>}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false); }}
      onDrop={(e) => { e.preventDefault(); setOver(false); window.importAddFiles([...(e.dataTransfer?.files || [])]); }}>
      <div id="gateImportPane">
        <Text size="sm" c="dimmed" mb={8}>Each scan is copied into the project's own folder. Your own files are never
          changed, moved or renamed.</Text>
        <div id="importDrop" className={imp.over ? "importDrop over" : "importDrop"} tabIndex={0}>
          Drop .pts files here, or <Button id="importPick" size="xs" variant="default" ml={4}>choose files…</Button>
          <input type="file" id="importFiles" multiple accept=".pts" hidden />
        </div>
        {imp.uploads.length > 0 && (
          <ListBox id="importUploads">
            {imp.uploads.map((r, i) => (
              <ImportRow key={i} r={r} name={r.file} info={`${r.mb} MB`}>
                {r.dup && <>
                  <Button size="compact-xs" variant="default" onClick={r.dup.keep}>{r.dup.label}</Button>
                  <Button size="compact-xs" variant="default" onClick={r.dup.skip}>Skip it</Button>
                </>}
              </ImportRow>
            ))}
          </ListBox>
        )}
        <Text className="mini" mt={8} mb={4}>Or pick from the scans folder the tool was started with:</Text>
        <ListBox id="gateImportList">
          <Stack key={imp.seq} gap={0}>
            {imp.folder && !imp.folder.length && (
              <Text className="gateEmpty">No .pts files in that folder. Use "choose files" above.</Text>
            )}
            {(imp.folder || []).map((s) => (
              <Group key={s.name} justify="space-between" wrap="nowrap" px={8} py={5}>
                <Checkbox size="xs" value={s.name} defaultChecked={imp.mode === "new"} label={s.name} />
                <Text className="mini" component="span">{s.points.toLocaleString()} pts</Text>
              </Group>
            ))}
          </Stack>
        </ListBox>
        {imp.removed.length > 0 && <>
          <Text className="mini" mt={8} mb={4}>Removed from this project earlier (kept in its removed-scans folder).
            Putting one back brings its placement, links and exclusions back too:</Text>
          <ListBox id="importRemovedList">
            {imp.removed.map((r) => (
              <ImportRow key={r.file} r={r} name={r.name} info={r.removed_at ? `removed ${when(r.removed_at)}` : ""}>
                {!r.taken && !r.done && (
                  <Button size="compact-xs" variant="default" disabled={r.busy}
                    onClick={() => window.importPutBack(r)}>Put back</Button>
                )}
              </ImportRow>
            ))}
          </ListBox>
        </>}
        <ErrorLine id="importError" text={imp.error} />
        <DialogButtons>
          <Button id="gateImportGo" disabled={imp.busy}>{go}</Button>
          <Button id="gateImportCancel" variant="default">Cancel</Button>
        </DialogButtons>
      </div>
    </MenuModal>
  );
}

export default function StartScreen() {
  useGate();
  const [titleStyle, setTitleStyle] = useState(storedTitleStyle);
  const pickTitle = (v) => {
    setTitleStyle(v);
    try { localStorage.setItem(TITLE_KEY, v); } catch (e) { /* not remembered, still shown */ }
  };
  const build = window.BUILD_INFO || { version: "?" };
  const hide = (on) => (on ? undefined : { display: "none" });
  const status = gateUI.unreachable ? "Could not reach the workspace." : gateUI.projects === null ? "Starting workspace…"
    : gateUI.opening ? `Opening "${gateUI.opening}"…` : "Workspace ready.";
  return (
    <div className="startScreen">
      <div className="startPanel">
        <div className="startKicker">Point cloud workspace</div>
        <img className="startTitle" id="startTitle" src={`/start-title-${titleStyle}.webp`} alt="OpenPointStitcher" />
        <Text className="startTagline">Line up and merge your venue scans in one workspace.</Text>
        <ErrorLine id="gateError" text={gateUI.error} />
        <div className="startButtons">
          {/* Continue comes first, with the project's own picture; on a first visit there is none, so New project leads. */}
          <Button id="startContinue" className="startContinue" h="auto" p={0} justify="flex-start"
            style={{ ...hide(gateUI.recent), ...(gateUI.opening ? { opacity: 0.55, cursor: "progress" } : {}) }}
            title={gateUI.recent ? `Open "${gateUI.recent}" again, the project you had open last` : undefined}
            onClick={() => window.gateOpenProject(gateUI.recent)}>
            {gateUI.recent && <img key={gateUI.recent} className="startContinueArt" alt=""
              src={`/api/projects/${encodeURIComponent(gateUI.recent)}/thumbnail.png`}
              onError={(e) => { e.currentTarget.style.display = "none"; }} />}
            <span className="startContinueText">
              <Text component="span" size="md">{gateUI.opening ? `Opening "${gateUI.opening}"...` : "Continue last project"}</Text>
              <Text component="span" size="xl" fw={700} truncate>{gateUI.recent}</Text>
            </span>
          </Button>
          <Group gap={8} grow>
            <Button id="startNewProject" h={36} variant={gateUI.recent ? "default" : "filled"}>New project</Button>
            <Button id="startOpenExisting" h={36} variant="default">Open project</Button>
          </Group>
          <Button id="startImportExisting" {...GHOST} h={36} justify="flex-start" style={hide(gateUI.legacy)}>
            Import existing work</Button>
        </div>
        <div className="startStatus" id="startStatus" data-state={gateUI.unreachable ? "bad" : "ok"}>
          <span className="startDot" />{status}
        </div>
        <div className="startSectionTitle">Recent projects</div>
        <ProjectList id="startRecentList" list={gateUI.projects}
          emptyText={gateUI.unreachable ? "Could not reach the server" : undefined} />
        <div className="startFoot">
          <div title="The version, and the date and time (UTC) this copy was built">
            <Text id="startVersion" size="xs" ff="var(--mono)" c="dimmed">v{build.version}</Text>
            <Text id="startBuilt" size="xs" ff="var(--mono)" c="dimmed">{builtText(build.build_time)}</Text>
          </div>
          <Group gap={6} title="How the neon title on this screen is coloured. Remembered in this browser.">
            <Text size="xs" c="dimmed" component="label" htmlFor="startTitleStyle">Title style</Text>
            <NativeSelect id="startTitleStyle" size="xs" value={titleStyle} onChange={(e) => pickTitle(e.currentTarget.value)}
              data={TITLE_STYLES.map(([value, label]) => ({ value, label }))} />
          </Group>
        </div>
      </div>
      <div className="startArtPane">
        <img className="startArt" id="startSplash" src="/start-bg.webp" alt=""
          onError={(e) => { e.currentTarget.style.display = "none"; }} />
      </div>
      <NewProjectDialog />
      <LegacyDialog />
      <JobRunningDialog />
      <OpenExistingDialog />
      <ImportDialog />
    </div>
  );
}
