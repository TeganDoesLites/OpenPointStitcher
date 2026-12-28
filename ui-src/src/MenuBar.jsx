import { useEffect, useState } from "react";
import { Button, Group, Popover, Text } from "@mantine/core";
import {
  IconAdjustments, IconAnchorOff, IconBug, IconLicense, IconFileText, IconArrowBackUp, IconArrowForwardUp, IconArrowsMinimize, IconBox, IconCube,
  IconCube3dSphere, IconDeselect, IconDeviceFloppy, IconDownload, IconEye, IconFileDescription, IconFileExport, IconFileImport,
  IconFilePlus, IconFocusCentered, IconFolders, IconHistory, IconInfoCircle, IconKeyboard, IconLayoutGrid,
  IconLinkOff, IconListDetails, IconLock, IconNews, IconPalette, IconPlayerPlay, IconPlayerStop, IconRefresh, IconRestore, IconRocket,
  IconRuler, IconRuler2, IconRulerMeasure, IconSelectAll, IconTarget, IconTrash, IconVectorTriangle, IconZoomScan,
} from "@tabler/icons-react";
import { Item, Tg, Heading, Pad, SliderRow, openHelpAt } from "./MenuControls.jsx";
import { workspaceReady } from "./bridge.js";
import { UNLINK_ALL_TIP, UNLINK_SELECTED_TIP } from "./Panels.jsx";
import SettingsModal from "./SettingsModal.jsx";
import HelpModal, { settingsHelpTopic } from "./HelpModal.jsx";
import RunModal, { ExportModal, ExportLayer } from "./RunModal.jsx";
import { BugReportModal, LicencesModal, ReleaseNotesModal, TermsModal } from "./AboutWindows.jsx";
import SoftwareUpdateModal from "./SoftwareUpdate.jsx";

// Top bar menus: File, Edit, View, Measure, Run, Settings, Help. React owns markup and open/close; the page script owns what most
// items do and binds to the ids here. Popovers stay mounted (keepMounted) because the page script clicks menu items
// from code. Settings and Help items open SettingsModal.jsx and HelpModal.jsx; Run... opens RunModal.jsx.

// The letter shortcut the page's HOTKEYS table gives the control `selector`, or undefined. Chords (Ctrl+...) live in
// their own handlers in workspace.html, so items with one pass it as a literal.
function hotkey(selector) {
  if (!workspaceReady()) return undefined;
  const hit = Object.entries(HOTKEYS).find(([, v]) => v.el === selector);
  return hit && hit[0].toUpperCase();
}
const click = (selector) => document.querySelector(selector)?.click();
const closeMenus = () => window.dispatchEvent(new Event("workspace:closemenus"));
const List = ({ children }) => <div style={{ padding: 4 }}>{children}</div>;

// Each menu is split into labelled groups (the design's PROJECT, HISTORY, ORIENTATION ...). Items the design did not
// list keep their ids and sit in the group closest to what they do.
const Group_ = ({ label, first, children }) => <><Heading first={first}>{label}</Heading><List>{children}</List></>;

// File > New project / Open project leave for the start screen and open its New or Open window there (#new, #open).
const toStart = (what) => { location.href = `${location.pathname}#${what}`; };

function FileMenu() {
  return (
    <>
      <Group_ label="Project" first>
        <Item id="mNewProject" icon={IconFilePlus} title="Back to the start screen to start a new project. Nothing in this project is lost, it is all on disk"
          onClick={() => toStart("new")}>New project&hellip;</Item>
        <Item id="mSwitchProject" icon={IconFolders} title="Back to the start screen to open another project. Nothing in this project is lost, it is all on disk">Open project&hellip;</Item>
        <Item id="mSave" icon={IconDeviceFloppy} title="Save where every scan is, plus your anchors and exclusions">Save placement</Item>
        <Item id="mRestoreBackup" icon={IconHistory} title="Every save keeps a timestamped copy of whatever it overwrote, going back to when the project was created. Pick one to bring back. Restoring is itself a save, so it can be undone the same way.">Restore a backup&hellip;</Item>
      </Group_>
      <Group_ label="Point clouds">
        <Item id="mImportScans" icon={IconFileImport} title="Copy more .pts scans into this project, from anywhere on this computer. Your own files are never changed">Import scans&hellip;</Item>
        <ExportLayer id="exportLayerMenu" mx={8} my={6} />
        <Item id="mExport" icon={IconFileExport} title="Writes every placed scan (or every scan in the layer chosen above) into one point file, full resolution and full colour">Export merged points (.pts)</Item>
        <Item id="mExportPlan" icon={IconVectorTriangle} title="Cuts the placed scans at full resolution and draws the outlines as a DXF in metres, plus a picture to check it by. Doors and windows, and walls seen from one side only, are on layers of their own. Uses the band of your Z clip if it is on, otherwise 1.0 to 1.6 m above the typical floor. Saved in the project's exports folder with the date and time in its name, so an earlier drawing is never overwritten.">Export plan view (DXF)</Item>
        <Item id="mExport3d" icon={IconCube} title="Every floor, ceiling piece (flat, lowered or sloped) and wall of the placed scans as a 3D plane, in one DXF in metres, plus a picture from above to check it by. Where several scans saw the same surface it is drawn once and its label says how closely they agreed. Saved in the project's exports folder with the date and time in its name.">Export floors, ceilings and walls in 3D (DXF)</Item>
        <Item id="mExportSurfaces" icon={IconCube} title="Every flat surface the scans saw, walls, floors, ceilings and furniture faces, as flat polygons in metres: a low-detail OBJ with the big surfaces and simple outlines, and a mid-detail OBJ with every surface bigger than about 20 by 20 cm. Gaps in the scans stay open. Each also comes as a DXF of 3D faces and a picture to check it by, in the project's exports folder.">Export surfaces (OBJ): low / mid</Item>
        <Item id="mRescan" icon={IconRefresh} title="Reloads the workspace. If a scan file in this project was added or changed, or a preview failed to build, those previews are built again; the rest are kept as they are.">Rebuild previews</Item>
      </Group_>
    </>
  );
}

// Run and Cancel press the top bar's own buttons, so their disabled state stays the page script's.
const off = (id) => !!document.getElementById(id)?.disabled;

// Measure items call the page directly; none has a page-script binding.
function showMeasureList() {
  closeMenus();
  if (workspaceReady() && panelShut("bottom")) click("#bottomCollapseTab");
  window.dispatchEvent(new CustomEvent("workspace:showtab", { detail: "measurements" }));
}

function EditMenu() {
  return (
    <>
      <Group_ label="History" first>
        <Item id="mUndo" icon={IconArrowBackUp} shortcut="Ctrl+Z" title="Take back the last change to the layout: a move, a turn, a run's result, an anchor">Undo</Item>
        <Item id="mRedo" icon={IconArrowForwardUp} shortcut="Ctrl+Shift+Z" title="Put back the change Undo just took back">Redo</Item>
        <Item id="mResetPlacement" icon={IconRestore} title="Every scan goes back to where you last placed it by hand, undoing what runs moved. Undo brings the run's result back"
          onClick={() => { closeMenus(); if (workspaceReady()) runRevertAll(); }}>Reset placement</Item>
      </Group_>
      <Group_ label="Scans">
        <Item id="mSelectAll" icon={IconSelectAll} shortcut="Ctrl+A" title="Select every scan in view, so a move, lock or hide applies to all of them. Scans removed from view are left out">Select all scans</Item>
        <Item id="mDeselect" icon={IconDeselect} shortcut="Ctrl+D" title="Collapses the selection back to just the one scan already focused: something must always be selected. Esc does the same">Deselect the rest</Item>
        <Item id="mBatchVis" icon={IconEye} title="Shows or hides every selected scan together, whichever state most of them are not already in">Hide/show selected</Item>
        <Item id="mBatchLock" icon={IconLock} title="Locks or unlocks every selected scan together, whichever state most of them are not already in">Lock/unlock selected</Item>
        <Item id="mBatchReset" icon={IconRestore} title="Puts every selected scan back exactly where you last placed it by hand, undoing anything an automatic align moved">Reset selected to my placement</Item>
        <Item id="mBatchRemove" icon={IconTrash} title="Takes the selected scans out of the sidebar and viewport for the rest of this session (undoable). Does not exclude them from a Run: every scan in the folder is still stitched regardless of this">Remove selected from view</Item>
        <Item id="mReviewScan" icon={IconZoomScan} title="Look at the selected scan on its own and take out what does not belong: people, pets, mirror reflections, glass, stray points. With several scans selected, review walks through them one after another">Review and clean up scan&hellip;</Item>
        <Item id="mClearLinks" icon={IconAnchorOff} title="Remove every anchor you drew. Undo brings them back">Clear all anchors</Item>
      </Group_>
    </>
  );
}

function MeasureMenu() {
  return (
    <>
      <Group_ label="Site measurements" first>
        <Item id="mMeasureTool" icon={IconRuler} title="Plan view: click a wall, then the wall at the other end of a run you measured on site, and type the distance"
          onClick={() => { closeMenus(); click('[data-tool="measure"]'); }}>Measure tool</Item>
        <Item id="mSettle" icon={IconArrowsMinimize} title="Move scans (turn and x, y) so your site measurements read as taped. The reference scan and locked scans stay still. One Undo puts every scan back" helpAnchor="settle"
          onClick={() => { closeMenus(); if (workspaceReady()) settleToMeasurements(); }}>Settle to measurements</Item>
        <Item id="mMeasureList" icon={IconListDetails} title="Open the Measurements tab under the view: each distance you measured, against what the layout reads"
          onClick={showMeasureList}>Show measurements list</Item>
      </Group_>
      <Group_ label="Check">
        <Item id="mWallReport" icon={IconRulerMeasure} title="Measures how thick each wall reads where several scans saw it, in inches, and which scan is off by how much. Uses every point of the saved placement. A wall that reads under 2 inches is one sheet you can draw on; a thick band means the scans disagree." helpAnchor="wallReport">Check wall thickness (inches)</Item>
      </Group_>
    </>
  );
}

function RunMenu() {
  return (
    <>
      <Group_ label="Start and stop" first>
        <Item id="mRun" icon={IconPlayerPlay} title="Choose a kind of run and start it" disabled={off("bRunMenu")}
          onClick={() => { closeMenus(); click("#bRunMenu"); }}>Run&hellip;</Item>
        <Item id="mCancelRun" icon={IconPlayerStop} title="Stops the running job at once. Nothing from a stopped run is kept, and your placement is not changed." disabled={off("bCancelJob")}
          onClick={() => { closeMenus(); click("#bCancelJob"); }}>Cancel run</Item>
      </Group_>
      <Group_ label="After a run">
        <Item id="mHeldBack" icon={IconTarget} title="The last run kept some scans where they were because moving them would have made a good match with a neighbour worse. Step through those moves, flip each scan between where it is (A) and where the run wanted it (B), and accept the ones you like" helpAnchor="heldBack">Review held-back moves&hellip;</Item>
        <Item id="mUnlinkSelected" icon={IconLinkOff} title={UNLINK_SELECTED_TIP} helpAnchor="unlink"
          disabled={!workspaceReady() || !linkedRowsTouching(selectedScansList()).length}
          onClick={() => { closeMenus(); unlinkSelected(); }}>Unlink selected</Item>
        <Item id="mUnlinkAll" icon={IconLinkOff} title={UNLINK_ALL_TIP} helpAnchor="unlink"
          disabled={!workspaceReady() || !linkedRowsTouching(null).length}
          onClick={() => { closeMenus(); unlinkAll(); }}>Unlink all</Item>
      </Group_>
    </>
  );
}

// Settings opens the Settings window at the tab each item names.
function SettingsMenu({ openSettings }) {
  const go = (tab) => () => { closeMenus(); openSettings(tab); };
  return (
    <>
      <Group_ label="Workspace" first>
        <Item id="mPreferences" icon={IconAdjustments} title="Every setting: the computer's resources, preparing scans, aligning, exporting, saved versions and the look" onClick={go("resources")}>Preferences&hellip;</Item>
        <Item id="mUnits" icon={IconRuler2} title="Feet and inches, inches, metres or millimetres, for the Measure tool and the status bar" onClick={go("units")}>Units&hellip;</Item>
      </Group_>
      <Group_ label="Import and export">
        <Item id="mImportDefaults" icon={IconFileImport} title="How each scan is prepared when it comes in: levelling and how far points reach" onClick={go("prepare")}>Import defaults&hellip;</Item>
        <Item id="mExportDefaults" icon={IconFileExport} title="What the exports write and how" onClick={go("export")}>Export defaults&hellip;</Item>
      </Group_>
    </>
  );
}

// Help items open the Help window at a topic (help/index.json ids), or a window of their own (AboutWindows.jsx).
function HelpMenu({ openHelp, openWindow }) {
  const go = (topic) => () => { closeMenus(); openHelp(topic); };
  const show = (name) => () => { closeMenus(); openWindow(name); };
  return (
    <>
      <Group_ label="Support" first>
        <Item id="mHelpQuickStart" icon={IconRocket} title="The steps from scans to a drawing, in order" onClick={go("quick-start")}>Quick start</Item>
        <Item id="mHelpKeys" icon={IconKeyboard} title="Every key and what it does" onClick={go("keyboard-shortcuts")}>Keyboard shortcuts</Item>
        <Item id="mHelpFormats" icon={IconFileDescription} title="The point files this tool reads and writes" onClick={go("point-cloud-formats")}>Point cloud formats</Item>
      </Group_>
      <Group_ label="Application">
        <Item id="mReleaseNotes" icon={IconNews} title="What changed in each version" onClick={show("releaseNotes")}>Release notes</Item>
        <Item id="mSoftwareUpdate" icon={IconDownload} title="See whether there is a newer version, and how to get it. Nothing is checked or downloaded by itself"
          onClick={show("update")}>Software update&hellip;</Item>
        <Item id="mAbout" icon={IconInfoCircle} title="Version, licence and the people whose work this is built on" onClick={go("about")}>About Open Point Stitcher</Item>
        <Item id="mLicences" icon={IconLicense} title="This program's licence, and the open-source software and fonts it is built on"
          onClick={show("licences")}>Licences</Item>
        <Item id="mTerms" icon={IconFileText} title="What using this program means: no warranty, and what to check on site"
          onClick={show("terms")}>Terms and conditions</Item>
        <Item id="mBugReport" icon={IconBug} title="Write up a problem and open it as a new report on the project's GitHub page, in your web browser"
          onClick={show("bug")}>Report a bug&hellip;</Item>
      </Group_>
    </>
  );
}

// View menu checkboxes: menu-sized labels.
const MenuTg = (props) => <Tg fz={14} {...props} />;

function ViewMenu({ openSettings }) {
  const k = (id) => hotkey(`#${id}`);
  return (
    <div className="menu-columns">
      <div>
        <Group_ label="Orientation" first>
          {[["plan", "Plan view", IconLayoutGrid], ["iso", "Isometric view", IconCube3dSphere], ["side", "Side view", IconBox]].map(([v, l, Icon]) => (
            <Item key={v} data-menuview={v} icon={Icon} title={`Switch to the ${l}`}>{l}</Item>
          ))}
        </Group_>
        <Group_ label="Display">
          <Item id="mFitAll" icon={IconFocusCentered} title="Zoom and pan so every scan you can see fits in the view"
            onClick={() => { closeMenus(); if (workspaceReady()) { fitAll(); draw(); } }}>Fit scan bounds</Item>
          <Item id="mAppearance" icon={IconPalette} title="Colours and text size of the panels and menus (Settings, Appearance)"
            onClick={() => { closeMenus(); openSettings("appearance"); }}>Appearance&hellip;</Item>
        </Group_>
        <Pad>
          <MenuTg id="cbGrid" label="Show grid (1 m, on the floor)" defaultChecked
            title="Lines one metre apart on the floor plane, for judging distances by eye." />
          <SliderRow label="Point size" labId="mPtSizeLab" labInitial="1.4 px" id="mPointSize" mirrors="pointSize" min={5} max={50}
            defaultValue={14} title="How big each point draws on screen; the selected scan draws a little bigger. Display only. The same slider as under Display on the view." />
        </Pad>
        <Heading>Scans</Heading>
        <Pad>
          <MenuTg id="cbCol" label="True colour" shortcut={k("cbCol")}
            title="On: each point in the colour the phone recorded. Off: each scan in its own flat colour, so you can tell the scans apart. Display only." />
          <MenuTg id="cbLayerCol" label="Colour scans by layer" title="With True colour off, each scan draws in its layer's colour instead of its own, so you can tell the floors apart. Display only. Scans in no layer keep their own colour." />
          <MenuTg id="cbAdd" label="Glow where scans agree" shortcut={k("cbAdd")}
            title="Overlapping points add their light together, so where scans lie on top of each other the view glows brighter. Many scans in one place turn white, so turn it on for a check, not to work in. Display only." />
          <MenuTg id="cbDepthCue" label="Depth cue (fade points farther from you)" title="Points farther from the viewer fade, so near and far are easier to tell apart in an angled view. Display only: nothing about the scans changes. With 'Glow where scans agree' on, heavily overlapped points still add up to white, so turn the glow off to see the fade fully." />
        </Pad>
      </div>
      <div>
        <Heading first>Overlays</Heading>
        <Pad>
          <MenuTg id="cbWall" label="Detected walls" defaultChecked shortcut={k("cbWall")}
            title="Draws the walls the tool found in the selected scan, the ones you correct in review and that alignment and the drawings use." />
          <MenuTg id="cbWallAll" label={"… on every scan, not just selected"} indent
            title="Draws every scan's walls, not only the selected scan's." />
          <MenuTg id="cbFloorsCeil" label="Floors and ceilings (each piece and its height)"
            title="Outlines every floor and ceiling piece the tool found in the selected scan, with its height: several floor levels, flat, lowered and sloped ceiling sections. Blue is floor, orange is ceiling, grey is a counter, table or step. Found once from every point of the scan, the first time you turn this on." />
          <MenuTg id="cbFloorsCeilAll" label={"… on every scan, not just selected"} indent
            title="Outlines every scan's floor and ceiling pieces, not only the selected scan's." />
          <MenuTg id="cbLandmarks" label="Named landmarks" defaultChecked
            title="The features you named in review (windows, doorways, columns...), with a dashed line between the same name in different scans: those scans are linked on it." />
          <MenuTg id="cbLink" label="Links between scans" defaultChecked shortcut={k("cbLink")}
            title="A line between each pair of scans a run matched, coloured by how well they matched (the Links from runs table)." />
          <MenuTg id="cbBoxes" label="Bounding boxes (subtle)" title="A faint box around each scan you can see, showing how far it reaches." />
          <MenuTg id="cbOrigin" label="Origin marker" defaultChecked mt={6}
            title="Short red, green and blue lines at the layout's zero point, along X, Y and height." />
        </Pad>
        <Heading>Quality</Heading>
        <Pad>
          <MenuTg id="cbCompareOriginal" label="Compare: show my original placement" shortcut={k("cbCompareOriginal")}
            title="Draws every scan where you last placed it by hand instead of where it is now, to see what a run changed. Look only: nothing moves, and heights stay as they are now." />
          <MenuTg id="cbAsImported" label="Show as imported (read-only)" title="Read-only: draws every scan the way it looked the moment it came in, before any placement or align. Nothing moves. Turn it off to come back exactly where you were." />
          <MenuTg id="cbHeatmap" label="Deviation heatmap (how good is the merge?)" shortcut={k("cbHeatmap")} title="Colours every point by distance to the nearest point in another scan: green tight, red drifting. Needs a saved placement with at least two scans built." />
          <MenuTg id="cbLiveFit" label="Live fit while dragging" helpAnchor="cbLiveFit" onHelp={openHelpAt} title="While you drag or spin a scan, dots on it show how far each part sits from the nearest point of another scan (green where they meet, red 15 cm or more), and a badge says how much of the overlap is within 5 cm. Worked out in the browser from the preview points; nothing is saved." />
        </Pad>
        <Heading>Snapping</Heading>
        <Pad>
          <MenuTg id="cbWallSnap" label="Magnetic wall snapping" helpAnchor="cbWallSnap" onHelp={openHelpAt} title="While you drag a scan in Plan view, a wall of it that comes within 15 cm and 3 degrees of another scan's wall snaps flush to it, and a second wall at an angle locks the other direction; spinning snaps the turn to the nearest matching wall direction. A dashed line shows what it snapped to. Hold Alt to drag freely." />
        </Pad>
      </div>
    </div>
  );
}

// [id, label, body, dropdown width]: the View menu has two columns, so it gets a fixed width; the rest fit their labels.
const MENUS = [
  ["menuFile", "File", FileMenu],
  ["menuEdit", "Edit", EditMenu],
  ["menuView", "View", ViewMenu, 700],
  ["menuMeasure", "Measure", MeasureMenu],
  ["menuRun", "Run", RunMenu],
  ["menuSettings", "Settings", SettingsMenu],
  ["menuHelp", "Help", HelpMenu],
];

export default function MenuBar() {
  const [open, setOpen] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState("resources");
  const [helpOpen, setHelpOpen] = useState(false);
  const [helpAnchor, setHelpAnchor] = useState(null);
  const [windowOpen, setWindowOpen] = useState(null);   // "releaseNotes", "licences", "terms", "update" or "bug"
  const openSettings = (tab) => { setSettingsTab(tab); setSettingsOpen(true); };
  const openHelp = (anchor) => { setHelpAnchor(anchor); setHelpOpen(true); };

  useEffect(() => {
    const close = () => setOpen(null);
    window.addEventListener("workspace:closemenus", close);
    // A setting's "?" asks for the Help modal to open at that setting's entry. Settings and Help are separate roots,
    // so this goes through a window event, like "workspace:closemenus".
    const openHelp = (e) => { setHelpAnchor(e.detail?.anchor ?? null); setHelpOpen(true); };
    window.addEventListener("workspace:openHelp", openHelp);
    return () => {
      window.removeEventListener("workspace:closemenus", close);
      window.removeEventListener("workspace:openHelp", openHelp);
    };
  }, []);

  return (
    <Group gap={0} wrap="nowrap">
      {/* The app name only; the page script puts the open project's name in the browser tab title. */}
      <Text component="span" id="topbarTitle" className="topbar-title">OpenPointStitcher</Text>
      {MENUS.map(([id, label, Body, width]) => (
        <Popover
          key={id}
          opened={open === id}
          onChange={(o) => { if (!o) setOpen((cur) => (cur === id ? null : cur)); }}
          position="bottom-start"
          offset={2}
          shadow="lg"
          radius="xs"
          withinPortal
          keepMounted
          trapFocus={false}
          returnFocus={false}
          transitionProps={{ duration: 0 }}
        >
          <Popover.Target>
            <Button
              className="menubtn"
              data-menu={id}
              variant={open === id ? "light" : "subtle"}
              color="gray"
              size="compact-sm"
              px={6}
              onClick={() => setOpen((cur) => (cur === id ? null : id))}
            >
              {label}
            </Button>
          </Popover.Target>
          <Popover.Dropdown id={id} data-menu-panel p={0} w={width ? `calc(${width}px * var(--ui-zoom))` : "max-content"} miw={220}
            style={{ maxHeight: "calc(100vh - 60px)", maxWidth: "calc(100vw - 16px)", overflowY: "auto" }}>
            {/* The text size zooms what is inside: Mantine places the panel itself, in window pixels. */}
            <div style={{ zoom: "var(--ui-zoom)" }}><Body openSettings={openSettings} openHelp={openHelp} openWindow={setWindowOpen} /></div>
          </Popover.Dropdown>
        </Popover>
      ))}
      <SettingsModal
        opened={settingsOpen}
        tab={settingsTab}
        onTab={setSettingsTab}
        onClose={() => setSettingsOpen(false)}
        onHelp={(anchor) => { setSettingsOpen(false); setHelpAnchor(settingsHelpTopic(anchor, settingsTab)); setHelpOpen(true); }}
      />
      <HelpModal opened={helpOpen} onClose={() => setHelpOpen(false)} anchor={helpAnchor} />
      <ReleaseNotesModal opened={windowOpen === "releaseNotes"} onClose={() => setWindowOpen(null)} />
      <TermsModal opened={windowOpen === "terms"} onClose={() => setWindowOpen(null)} />
      <LicencesModal opened={windowOpen === "licences"} onClose={() => setWindowOpen(null)} />
      <SoftwareUpdateModal opened={windowOpen === "update"} onClose={() => setWindowOpen(null)} />
      <BugReportModal opened={windowOpen === "bug"} onClose={() => setWindowOpen(null)} />
    </Group>
  );
}

// Run, Cancel, Save, Export, Undo and Redo at the right of the top bar. No disabled props: the page script owns .disabled,
// and Mantine's disabled prop sets data-disabled, which the script would never clear.
// Each button keeps its icon; a narrow window hides the words (.tb-word, layout.css), so the hover text names it.
const TbIcon = ({ icon: Icon }) => <Icon size={14} stroke={1.8} />;
export function TopBarRight() {
  const [runOpen, setRunOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  return (
    <Group gap={6} wrap="nowrap">
      <Button id="bRunMenu" size="compact-xs" title="Run: choose a kind of run and start it" leftSection={<TbIcon icon={IconPlayerPlay} />}
        onClick={() => setRunOpen(true)}><span className="tb-word">Run&hellip;</span></Button>
      <Button id="bCancelJob" variant="default" size="compact-xs" leftSection={<TbIcon icon={IconPlayerStop} />}
        title="Cancel run: stops the running job at once, whatever it is doing. If it is already saving its results it finishes that first, about a second. Nothing from a stopped run is kept, and your placement is not changed.">
        <span className="tb-word">Cancel run</span></Button>
      <Button id="bSave" variant="default" size="compact-xs" leftSection={<TbIcon icon={IconDeviceFloppy} />}
        title="Save placement: save where every scan is, plus your anchors and exclusions">
        <span className="tb-word">Save placement</span></Button>
      <Button id="bExportMenu" variant="default" size="compact-xs" leftSection={<TbIcon icon={IconFileExport} />}
        title="Export: write the placed scans as points, a plan drawing or 3D surfaces" onClick={() => setExportOpen(true)}>
        <span className="tb-word">Export&hellip;</span></Button>
      <RunModal opened={runOpen} onClose={() => setRunOpen(false)} />
      <ExportModal opened={exportOpen} onClose={() => setExportOpen(false)} />
      <Button id="bUndo" variant="default" size="compact-xs" title="Undo (Ctrl+Z)" leftSection={<TbIcon icon={IconArrowBackUp} />}>
        <span className="tb-word">Undo</span></Button>
      <Button id="bRedo" variant="default" size="compact-xs" title="Redo (Ctrl+Shift+Z)" leftSection={<TbIcon icon={IconArrowForwardUp} />}>
        <span className="tb-word">Redo</span></Button>
    </Group>
  );
}
