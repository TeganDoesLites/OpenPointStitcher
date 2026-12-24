import { useEffect, useState } from "react";
import { Button, Group, Popover, Text } from "@mantine/core";
import {
  IconAnchorOff, IconArrowBackUp, IconArrowForwardUp, IconCube, IconDeselect, IconDeviceFloppy, IconEye,
  IconFileExport, IconFileImport, IconFolders, IconHistory, IconListDetails, IconLock, IconPlayerPlay, IconPlayerStop,
  IconRefresh, IconRestore, IconRuler, IconRulerMeasure, IconSelectAll, IconTarget, IconTrash, IconVectorTriangle,
  IconArrowsMinimize, IconZoomScan,
} from "@tabler/icons-react";
import { Item, MenuDivider, Tg, SliderRow, Heading, Pad, openHelpAt } from "./MenuControls.jsx";
import { workspaceReady } from "./bridge.js";
import SettingsModal from "./SettingsModal.jsx";
import HelpModal from "./HelpModal.jsx";
import RunModal, { ExportLayer } from "./RunModal.jsx";

// Top bar menus. React owns markup and open/close; the page script owns what most items do and binds to the ids
// here. Popovers stay mounted (keepMounted) because the page script clicks menu items from code. Settings and Help
// are modals (SettingsModal.jsx, HelpModal.jsx); Run... opens RunModal.jsx.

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

function FileMenu() {
  return (
    <List>
      <Item id="mSwitchProject" icon={IconFolders} title="Back to the project picker, where you can start a new project or open another. Nothing in this project is lost, it is all on disk">New or switch project&hellip;</Item>
      <Item id="mImportScans" icon={IconFileImport} title="Copy more .pts scans into this project, from anywhere on this computer. Your own files are never changed">Import scans&hellip;</Item>
      <MenuDivider />
      <Item id="mSave" icon={IconDeviceFloppy} title="Save where every scan is, plus your anchors and exclusions">Save placement</Item>
      <Item id="mRestoreBackup" icon={IconHistory} title="Every save keeps a timestamped copy of whatever it overwrote, going back to when the project was created. Pick one to bring back. Restoring is itself a save, so it can be undone the same way.">Restore a backup&hellip;</Item>
      <MenuDivider />
      <Item id="mRescan" icon={IconRefresh} title="Reloads the workspace. If a scan file in this project was added or changed, or a preview failed to build, those previews are built again; the rest are kept as they are.">Rebuild previews</Item>
    </List>
  );
}

function EditMenu() {
  return (
    <List>
      <Item id="mUndo" icon={IconArrowBackUp} shortcut="Ctrl+Z" title="Take back the last change to the layout: a move, a turn, a run's result, an anchor">Undo</Item>
      <Item id="mRedo" icon={IconArrowForwardUp} shortcut="Ctrl+Shift+Z" title="Put back the change Undo just took back">Redo</Item>
      <MenuDivider />
      <Item id="mSelectAll" icon={IconSelectAll} shortcut="Ctrl+A" title="Select every scan in view, so a move, lock or hide applies to all of them. Scans removed from view are left out">Select all scans</Item>
      <Item id="mDeselect" icon={IconDeselect} shortcut="Ctrl+D" title="Collapses the selection back to just the one scan already focused: something must always be selected. Esc does the same">Deselect the rest</Item>
      <MenuDivider />
      <Item id="mBatchVis" icon={IconEye} title="Shows or hides every selected scan together, whichever state most of them are not already in">Hide/show selected</Item>
      <Item id="mBatchLock" icon={IconLock} title="Locks or unlocks every selected scan together, whichever state most of them are not already in">Lock/unlock selected</Item>
      <Item id="mBatchReset" icon={IconRestore} title="Puts every selected scan back exactly where you last placed it by hand, undoing anything an automatic align moved">Reset selected to my placement</Item>
      <Item id="mBatchRemove" icon={IconTrash} title="Takes the selected scans out of the sidebar and viewport for the rest of this session (undoable). Does not exclude them from a Run: every scan in the folder is still stitched regardless of this">Remove selected from view</Item>
    </List>
  );
}

function ScanMenu() {
  return (
    <List>
      <Item id="mReviewScan" icon={IconZoomScan} title="Look at the selected scan on its own and take out what does not belong: people, pets, mirror reflections, glass, stray points. With several scans selected, review walks through them one after another">Review and clean up scan&hellip;</Item>
      <MenuDivider />
      <Item id="mClearLinks" icon={IconAnchorOff} title="Remove every anchor you drew. Undo brings them back until you save">Clear all anchors</Item>
    </List>
  );
}

// Measure items call the page directly; none has a page-script binding.
function MeasureMenu() {
  const showList = () => {
    closeMenus();
    if (workspaceReady() && bottomCollapsed) click("#bottomCollapseTab");
    window.dispatchEvent(new CustomEvent("workspace:showtab", { detail: "measurements" }));
  };
  return (
    <List>
      <Item id="mMeasureTool" icon={IconRuler} title="Plan view: click a wall, then the wall at the other end of a run you measured on site, and type the distance"
        onClick={() => { closeMenus(); click('[data-tool="measure"]'); }}>Measure tool</Item>
      <Item id="mSettle" icon={IconArrowsMinimize} title="Move scans (turn and x, y) so your site measurements read as taped. The reference scan and locked scans stay still. One Undo puts every scan back" helpAnchor="settle"
        onClick={() => { closeMenus(); if (workspaceReady()) settleToMeasurements(); }}>Settle to measurements</Item>
      <Item id="mMeasureList" icon={IconListDetails} title="Open the Measurements tab under the view: each distance you measured, against what the layout reads"
        onClick={showList}>Show measurements list</Item>
      <MenuDivider />
      <Item id="mWallReport" icon={IconRulerMeasure} title="Measures how thick each wall reads where several scans saw it, in inches, and which scan is off by how much. Uses every point of the saved placement. A wall that reads under 2 inches is one sheet you can draw on; a thick band means the scans disagree." helpAnchor="wallReport">Check wall thickness (inches)</Item>
    </List>
  );
}

// Run and Cancel press the top bar's own buttons, so their disabled state stays the page script's.
function RunMenu() {
  const off = (id) => !!document.getElementById(id)?.disabled;
  return (
    <List>
      <Item id="mRun" icon={IconPlayerPlay} title="Choose a kind of run and start it" disabled={off("bRunMenu")}
        onClick={() => { closeMenus(); click("#bRunMenu"); }}>Run&hellip;</Item>
      <Item id="mHeldBack" icon={IconTarget} title="The last run kept some scans where they were because moving them would have made a good match with a neighbour worse. Step through those moves, flip each scan between where it is (A) and where the run wanted it (B), and accept the ones you like" helpAnchor="heldBack">Review held-back moves&hellip;</Item>
      <MenuDivider />
      <Item id="mCancelRun" icon={IconPlayerStop} title="Stops the running job at once. Nothing from a stopped run is kept, and your placement is not changed." disabled={off("bCancelJob")}
        onClick={() => { closeMenus(); click("#bCancelJob"); }}>Cancel run</Item>
    </List>
  );
}

function ExportMenu() {
  return (
    <List>
      <ExportLayer id="exportLayerMenu" mx={8} mb={6} />
      <Item id="mExport" icon={IconFileExport} title="Writes every placed scan (or every scan in the layer chosen above) into one point file, full resolution and full colour">Merged points (.pts)</Item>
      <Item id="mExportPlan" icon={IconVectorTriangle} title="Cuts the placed scans at full resolution and draws the outlines as a DXF in metres, plus a picture to check it by. Doors and windows, and walls seen from one side only, are on layers of their own. Uses the band of your Z clip if it is on, otherwise 1.0 to 1.6 m above the typical floor. Saved in the project's exports folder with the date and time in its name, so an earlier drawing is never overwritten.">Plan view (DXF)</Item>
      <Item id="mExport3d" icon={IconCube} title="Every floor, ceiling piece (flat, lowered or sloped) and wall of the placed scans as a 3D plane, in one DXF in metres, plus a picture from above to check it by. Where several scans saw the same surface it is drawn once and its label says how closely they agreed. Saved in the project's exports folder with the date and time in its name.">Floors, ceilings and walls in 3D (DXF)</Item>
      <Item id="mExportSurfaces" icon={IconCube} title="Every flat surface the scans saw, walls, floors, ceilings and furniture faces, as flat polygons in metres: a low-detail OBJ with the big surfaces and simple outlines, and a mid-detail OBJ with every surface bigger than about 20 by 20 cm. Gaps in the scans stay open. Each also comes as a DXF of 3D faces and a picture to check it by, in the project's exports folder.">Surfaces (OBJ): low / mid</Item>
    </List>
  );
}

// View menu checkboxes: menu-sized labels.
const MenuTg = (props) => <Tg fz={13} {...props} />;

function ViewMenu() {
  const k = (id) => hotkey(`#${id}`);
  return (
    <>
      <Heading first>Views</Heading>
      <Pad>
        <Group gap={3} wrap="nowrap">
          {[["plan", "Plan"], ["iso", "Iso"], ["side", "Side"]].map(([v, l]) => (
            <Button key={v} data-menuview={v} variant="default" size="xs" style={{ flex: 1 }} title={`Switch to the ${l} view`}>{l}</Button>
          ))}
        </Group>
      </Pad>
      <Heading>Scans</Heading>
      <Pad>
        <MenuTg id="cbCol" label="True colour" shortcut={k("cbCol")}
          title="On: each point in the colour the phone recorded. Off: each scan in its own flat colour, so you can tell the scans apart. Display only." />
        <MenuTg id="cbLayerCol" label="Colour scans by layer" title="With True colour off, each scan draws in its layer's colour instead of its own, so you can tell the floors apart. Display only. Scans in no layer keep their own colour." />
        <MenuTg id="cbAdd" label="Glow where scans agree" defaultChecked shortcut={k("cbAdd")}
          title="Overlapping points add their light together, so where scans lie on top of each other the view glows brighter. Display only." />
        <MenuTg id="cbDepthCue" label="Depth cue (fade points farther from you)" title="Points farther from the viewer fade, so near and far are easier to tell apart in an angled view. Display only: nothing about the scans changes. With 'Glow where scans agree' on, heavily overlapped points still add up to white, so turn the glow off to see the fade fully." />
        <SliderRow label="Opacity (everything)" labId="opLab" labInitial="55%" id="opacity" min={8} max={100} defaultValue={55}
          title="How see-through the points draw, for every scan at once. Display only." />
        <SliderRow label="Point size" labId="ptSizeLab" labInitial="1.4 px" id="pointSize" min={5} max={50} defaultValue={14}
          title="How big each point draws on screen; the selected scan draws a little bigger. Display only." />
        <SliderRow label="Brightness outside the clip slice" labId="outOfClipLab" labInitial="0%" id="outOfClipOpacity" min={0} max={100} defaultValue={0}
          title="With the X/Y/Z clip tool on, points outside the active slice are hidden by default (0%). Raise this to show them dimly instead, as a ghost of the rest of the building." />
      </Pad>
      <Heading>Overlays</Heading>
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
        <MenuTg id="cbGrid" label="1 m grid, floor only (Z=0)" defaultChecked
          title="Lines one metre apart on the floor plane, for judging distances by eye." />
        <SliderRow label="Grid brightness" labId="gridOpLab" labInitial="100%" id="gridOpacity" min={0} max={100} defaultValue={100}
          title="How bright the floor grid draws. Display only, does not change the grid itself." />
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
    </>
  );
}

// [id, label, body, dropdown width]: the View menu holds sliders, so it gets a fixed width; the rest fit their labels.
const MENUS = [
  ["menuFile", "File", FileMenu],
  ["menuEdit", "Edit", EditMenu],
  ["menuScan", "Scan", ScanMenu],
  ["menuMeasure", "Measure", MeasureMenu],
  ["menuRun", "Run", RunMenu],
  ["menuExport", "Export", ExportMenu],
  ["menuView", "View", ViewMenu, 350],
];

export default function MenuBar() {
  const [open, setOpen] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [helpAnchor, setHelpAnchor] = useState(null);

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
      {/* Empty of React children on purpose: the vanilla script writes the
          project name into it (`$('topbarTitle').textContent = ...`). */}
      <Text component="span" id="topbarTitle" className="topbar-title" size="xs" ff="var(--mono)" c="dimmed"
        ref={(el) => { if (el && !el.dataset.init) { el.textContent = "OpenPointStitcher"; el.dataset.init = "1"; } }} />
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
              px={4}
              onClick={() => setOpen((cur) => (cur === id ? null : id))}
            >
              {label}
            </Button>
          </Popover.Target>
          <Popover.Dropdown id={id} data-menu-panel p={0} w={width ?? "max-content"} miw={220}
            style={{ maxHeight: "75vh", overflowY: "auto", zoom: "var(--ui-zoom)" }}>
            <Body />
          </Popover.Dropdown>
        </Popover>
      ))}
      {[["menuSettings", "Settings", settingsOpen, () => setSettingsOpen(true)],
        ["menuHelp", "Help", helpOpen, () => { setHelpAnchor(null); setHelpOpen(true); }]].map(([menu, label, on, show]) => (
        <Button key={menu} className="menubtn" data-menu={menu} variant={on ? "light" : "subtle"} color="gray"
          size="compact-sm" px={4} onClick={() => { setOpen(null); show(); }}>
          {label}
        </Button>
      ))}
      <SettingsModal
        opened={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onHelp={(anchor) => { setSettingsOpen(false); setHelpAnchor(anchor); setHelpOpen(true); }}
      />
      <HelpModal opened={helpOpen} onClose={() => setHelpOpen(false)} anchor={helpAnchor} />
    </Group>
  );
}

// Undo/Redo, Run, Cancel and Save at the right of the top bar. No disabled props: the page script owns .disabled,
// and Mantine's disabled prop sets data-disabled, which the script would never clear.
export function TopBarRight() {
  const [runOpen, setRunOpen] = useState(false);
  return (
    <Group gap={6} wrap="nowrap">
      <Button id="bRunMenu" size="compact-xs" title="Choose a kind of run and start it"
        onClick={() => setRunOpen(true)}>Run&hellip;</Button>
      <Button id="bCancelJob" variant="default" size="compact-xs"
        title="Stops the running job at once, whatever it is doing. If it is already saving its results it finishes that first, about a second. Nothing from a stopped run is kept, and your placement is not changed.">
        Cancel run</Button>
      <Button id="bSave" variant="default" size="compact-xs" title="Save where every scan is, plus your anchors and exclusions">
        Save placement</Button>
      <RunModal opened={runOpen} onClose={() => setRunOpen(false)} />
      <Button id="bUndo" variant="default" size="compact-xs" title="Ctrl+Z">&#8630; Undo</Button>
      <Button id="bRedo" variant="default" size="compact-xs" title="Ctrl+Shift+Z">&#8631; Redo</Button>
    </Group>
  );
}
