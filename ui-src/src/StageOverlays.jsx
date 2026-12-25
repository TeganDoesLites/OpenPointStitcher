import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ActionIcon, Button, Checkbox, CloseButton, Group, Menu, NativeSelect, Text, TextInput } from "@mantine/core";
import { useUI } from "./bridge.js";
import SettingSlider from "./SettingSlider.jsx";

// The review panel and the notice bars docked above the view, the panel collapse tabs on its edges and the
// right-click menu. Same contract as Panels.jsx: rendered once with the ids the page script binds at
// load, and never re-rendered, because the page script shows, hides, fills and relabels these elements itself.
// Parts that take their contents from the page (wall tags, the scans that did not connect, the right-click menu) read
// them with useUI and redraw on their own.

const B = (props) => <Button type="button" variant="default" size="compact-xs" {...props} />;
const Tick = ({ id, label, title, ...rest }) => (
  <span title={title}><Checkbox id={id} size="xs" label={label} {...rest} /></span>
);
const hidden = { display: "none" };

// Wall tags: the page hands over its WALL_TAGS list ([key, name] pairs) and binds one change handler on #rvWallTags.
function WallTags() {
  const tags = useUI("wallTags") || [];
  return tags.map(([k, name]) => <Checkbox key={k} size="xs" data-walltag={k} label={name} />);
}

// Docked above the view (#stageDock), never over it. Rows in the order a person works: the scan and the finishing
// buttons; the tool, the controls for that tool only, and history; then whole-scan jobs (or the labelling tools).
// The page script owns the two Remove buttons' .disabled: no disabled prop here, or Mantine keeps them grey for good.
// The page script sets data-tool and data-has-sel on #reviewBar; layout.css hides the sections that do not apply.
const Sec = ({ label, className = "", children, ...rest }) => (
  <Group gap={6} wrap="wrap" className={`rvSection ${className}`} {...rest}>
    <Text component="span" className="rvHeading">{label}</Text>{children}
  </Group>
);

// The whole-scan row folds away so a small window keeps its view. Until the user picks, it is open only while the
// window is wide; once they pick, that choice is remembered.
const MORE_KEY = "reviewWholeScanRow";
const WIDE_PX = 1280;

export function ReviewBar() {
  const [pref, setPref] = useState(() => localStorage.getItem(MORE_KEY));
  const [wide, setWide] = useState(() => innerWidth >= WIDE_PX);
  useEffect(() => {
    const fit = () => setWide(innerWidth >= WIDE_PX);
    addEventListener("resize", fit);
    return () => removeEventListener("resize", fit);
  }, []);
  const more = pref === null ? wide : pref === "1";
  const flip = () => { const next = more ? "0" : "1"; localStorage.setItem(MORE_KEY, next); setPref(next); };
  return (
    <div id="reviewBar" style={hidden}>
      <Group justify="space-between" wrap="nowrap" gap={8} className="rvRow">
        <Group gap={8} wrap="nowrap" miw={0} style={{ flex: "1 1 0" }}>
          <Text component="b" size="sm" truncate miw={40} className="rvTitle" style={{ flex: "0 1 auto" }}><span className="rvLong">Reviewing </span><span id="rvName"></span></Text>
          <B id="rvMoreToggle" aria-expanded={more} onClick={flip} style={{ flex: "none" }}
            title="Show or fold away the jobs for the whole scan: floor, ceiling, stairs, landmarks, labels, re-process">
            <span className="rvLong">{more ? "Fewer jobs" : "Floor, ceiling, more"}</span>
            <span className="rvShort">{more ? "Less" : "More"}</span>&nbsp;{more ? "\u25B4" : "\u25BE"}</B>
          <Tick id="rvOthers" style={{ whiteSpace: "nowrap" }} title="Show the other scans faintly behind this one"
            label={<><span className="rvLong">show other scans</span><span className="rvShort">Others</span></>} />
          <span id="rvOthersWrap" style={{ width: 80, flex: "none", display: "none" }} title="How strongly the other scans show">
            <SettingSlider id="rvOthersLevel" min={10} max={80} step={5} defaultValue={35} title="How strongly the other scans show" />
          </span>
        </Group>
        <Group gap={8} wrap="nowrap" className="rvFinish">
          <Tick id="rvReviewed" title="I have reviewed this scan"
            label={<><span className="rvLong">I have reviewed this scan</span><span className="rvShort">Reviewed</span></>} />
          <B id="rvPrev" style={hidden} title="Back to the one before it in the scans you picked">
            <span className="rvLong">Previous</span><span className="rvShort">Prev</span></B>
          <B id="rvNext" title="On to the next of the scans you picked, or, reviewing one, the next scan you have not reviewed yet">
            <span className="rvLong">Next scan</span><span className="rvShort">Next</span></B>
          <B id="rvDone" variant="filled" title="Leave review and bring back the scans you had showing">Done</B>
        </Group>
      </Group>
      <Group gap={14} wrap="wrap" className="rvRow rvTools">
        <Sec label="Tool">
          <B data-rvtool="navigate" title="Move the view; nothing is selected">View</B>
          <B data-rvtool="box" title="Drag a box over points to select them">Box</B>
          <B data-rvtool="lasso" title="Draw round points to select them">Lasso</B>
          <B data-rvtool="brush" title="Paint over points to select them">Brush</B>
          <B data-rvtool="walls" title="In Plan view: click a wall to pick it, drag it in or out, drag its orange end dots to set where it starts and ends, Delete removes it; drag on empty space to draw a wall the tool missed">Walls</B>
        </Sec>
        <Sec label="Selection" className="rv-select">
          <span id="rvBrushWrap" style={{ width: 90 }} title="Brush size">
            <SettingSlider id="rvBrush" min={4} max={80} defaultValue={20} title="Brush size" />
          </span>
          <B id="rvRemove" variant="filled" title="Leave the selected points out of alignment and export (Delete)">Remove selected</B>
          <B id="rvClearSel" title="Escape">Clear selection</B>
        </Sec>
        <Sec label="Wall" className="rv-walls">
          <B id="rvWallRemove" variant="filled" title="Remove the wall you picked (Delete does the same). Undo puts it back">Remove wall</B>
          <Group id="rvWallTags" gap={12} wrap="wrap" style={hidden}
            title="What the picked wall has in it, somewhere along it: kept with your corrections, and used to score how well the tool finds them">
            <Text component="span" size="xs" c="dimmed">contains:</Text><WallTags />
          </Group>
        </Sec>
        <Sec label="History" className="rvHistory">
          <B id="rvUndo">Undo</B><B id="rvRedo">Redo</B>
          <Tick id="rvShowRemoved" label="show removed" title="Show removed points in grey instead of hiding them" />
        </Sec>
      </Group>
      <Group gap={14} wrap="wrap" className="rvRow" id="rvWholeScan" style={more ? undefined : hidden}>
        <Sec label="Floor" className="rvNotLabel" title="Heights above this scan's detected floor. Drag the labels on the planes in the side or angled view, type a height, or select points and mark them">
          <TextInput id="rvFloor" type="number" step="0.01" size="xs" w={70} classNames={{ input: "numeric" }} /> m
          <B id="rvFloorSel">selected points are floor</B>
        </Sec>
        <Sec label="Ceiling" className="rvNotLabel">
          <TextInput id="rvCeil" type="number" step="0.01" size="xs" w={70} classNames={{ input: "numeric" }} /> m
          <B id="rvCeilSel">selected points are ceiling</B>
          <B id="rvMarksReset" title="Back to the floor and ceiling the tool found">as found</B>
        </Sec>
        <Sec label="Mark" className="rvNotLabel" title="Stairs stay in the scan; once it is re-processed they are not taken for a wall or a floor. A landmark is a named feature; the same name in another scan links the two scans on it">
          <B id="rvStairs">selected points are stairs</B>
          <B id="rvStairsClear">clear stairs</B>
          <B id="rvLandmark" title="Name the selected points as a landmark; the same name in another scan links the two scans on it">selected points are a landmark...</B>
          <Group id="rvLandmarkForm" gap={6} wrap="wrap" style={hidden}>
            <TextInput id="rvLmName" size="xs" w={170} placeholder="name, e.g. stage left column"
              title="A name you choose. Use exactly the same name for the same feature in every scan that sees it" list="lmNames" />
            <datalist id="lmNames" />
            <NativeSelect id="rvLmKind" size="xs" title="What kind of feature this is"
              data={["window", "doorway", "half wall", "drop ceiling", "column", "other"]} />
            <B id="rvLmSave">name it</B><B id="rvLmCancel">cancel</B>
          </Group>
        </Sec>
        {/* Labels on selected points: the answer key the wall finders are scored against. */}
        <Sec label="Labels" id="rvLabelGroup" title="Label the selected points with what they really are, people and pets included. Used to score how well the tool finds walls, doors, windows and furniture, and to train the point classifier (tools/train_point_labels.py); changes nothing about alignment or export">
          <B id="rvLabelOpen" title="Open the labelling tools; they take the place of this row's other jobs until closed">label points...</B>
          <Group id="rvLabelTools" gap={6} wrap="wrap" style={hidden}>
            <Text component="span" size="xs">label as:</Text>
            <NativeSelect id="rvLabelPick" size="xs" data={[]} title="What the selected points really are" />
            <B id="rvLabelApply" title="Label the selected points as the kind picked beside it">label selected</B>
            <Tick id="rvShowLabels" label="show labels" defaultChecked title="Colour labelled points by their label" />
            <B id="rvHideCeiling" title="Slice this scan just under its ceiling and just above its floor, so you look down at the room from above">slice off the ceiling</B>
          </Group>
        </Sec>
        <Sec label="Scan" className="rvNotLabel">
          <B id="rvReprocess" title="Save, then find this scan's level, floor heights and walls again with the removed points left out, and say what changed">Re-process this scan</B>
          <Tick id="rvKeepLevel" label="keep the iPhone's level"
            title="Off by default: the scan is levelled to its own floor. On: keep the level the iPhone recorded and do not straighten the scan to its floor, for a raked or sloped floor. Saves, then rebuilds this scan's preview and says how far off level its floor is" />
          <B id="rvRecheck" title="Run from my alignment on this scan's links only; every other scan stays where it is">Re-check its links</B>
        </Sec>
      </Group>
      <div id="rvInfo" className="mini"></div>
    </div>
  );
}

// Scans that did not connect after a run: the page hands over [{label, review}] buttons and a line of text.
// One line whatever the count: one scan gets Review it; several get a list to pick from, opened on demand.
function ConnectNudge() {
  const n = useUI("connectNudge");
  return (
    <div id="connectNudge" className="stage-bar" style={n ? undefined : hidden}>
      {n && <>
        <span>{n.text}</span>
        {n.buttons.length === 1
          ? <B color="workspace" variant="outline" onClick={n.buttons[0].run}>{n.buttons[0].label}</B>
          : <Menu position="bottom" shadow="md" withinPortal>
              <Menu.Target>
                <B data-connect-pick color="workspace" variant="outline" title="Pick a scan to review">Review one... ▾</B>
              </Menu.Target>
              <Menu.Dropdown mah="50vh" style={{ overflowY: "auto" }}>
                {n.buttons.map((b, i) => <Menu.Item key={i} onClick={b.run}>{b.label}</Menu.Item>)}
              </Menu.Dropdown>
            </Menu>}
        <CloseButton size="sm" onClick={n.close} title="Close this notice" aria-label="Close this notice" />
      </>}
    </div>
  );
}

function MeasureForm() {
  return (
    <div id="measureForm" className="stage-bar" style={hidden}>
      <span id="msBetween"></span>
      <TextInput id="msValue" size="xs" w={150} placeholder={"30' 1 1/4\"  or  9.176 m"} classNames={{ input: "numeric" }}
        title={"What the tape or laser read between the two walls. Feet and inches (30' 1 1/4\", 30ft 1.25in), inches (361.25\"), metres (9.176 m), centimetres or millimetres"} />
      <NativeSelect id="msUnit" size="xs" data={["ft", "in", "m", "mm"]}
        title="The unit of a plain number typed with no unit. Remembered in this browser" />
      <TextInput id="msNote" size="xs" w={130} placeholder="note (optional)"
        title="Anything worth remembering about this run, e.g. under the bulkhead, laser at chest height" />
      <span id="msEnds" className="rvGroup" style={hidden}>ends pinned to
        <NativeSelect id="msEndA" size="xs" data={[]} title="Which scan's copy of the first wall this end is pinned to. Only scans other than the other end's are offered" />
        and <NativeSelect id="msEndB" size="xs" data={[]} title="Which scan's copy of the second wall this end is pinned to. Only scans other than the other end's are offered" />
      </span>
      <B id="msAdd" variant="filled" title="Keep this measurement (Enter)">add</B>
      <B id="msDrop" style={hidden} title="Take this measurement off. Undo puts it back">drop</B>
      <B id="msCancel" title="Drop a new measurement, or put an edited one back as it was (Esc)">cancel</B>
    </div>
  );
}

// The bars with buttons, docked above the view under the review panel. Order is the order they stack in. The
// one-line readouts (placement state, tool hint, job notice) are on the status bar instead (StatusBar.jsx).
function StageNotices() {
  return (
    <div id="stageNotices">
      <div id="reviewNudge" className="stage-bar" style={hidden}><span id="reviewNudgeText"></span>
        <B id="reviewNudgeGo" color="workspace" variant="outline">Review the next one</B></div>
      <ConnectNudge />
      <div id="layerPreview" className="stage-bar" style={hidden}><span>Previewing the floor move.</span>
        <B id="layerPreviewApply" color="workspace" variant="outline">Apply</B>
        <B id="layerPreviewBack">Put back</B></div>
      <MeasureForm />
    </div>
  );
}

// Mounted into #stageDock: nothing in it ever covers the view, which shrinks to make room.
export function StageDock() {
  return <><ReviewBar /><StageNotices /></>;
}

// The three tabs that hide and show the side panels and the links table. The page script sets their glyph and title.
export function CollapseTabs() {
  return [["leftCollapseTab", "Hide the scan list", "‹"], ["rightCollapseTab", "Hide the right panel", "›"],
    ["bottomCollapseTab", "Hide the links table", "▾"]].map(([id, title, glyph]) => (
    <ActionIcon key={id} id={id} className="collapse-tab" variant="default" size="xs" title={title} aria-label={title}>{glyph}</ActionIcon>
  ));
}

// The right-click menu: the page hands over {actions, x, y} (an action is {label, run, disabled} or null for a line).
export function ContextMenu() {
  const m = useUI("ctxMenu");
  const ref = useRef(null);
  // Clamp to the window once drawn, then start keyboard focus inside the menu.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!m || !el) return;
    el.style.left = `${Math.max(4, Math.min(m.x, innerWidth - el.offsetWidth - 4))}px`;
    el.style.top = `${Math.max(4, Math.min(m.y, innerHeight - el.offsetHeight - 4))}px`;
    el.querySelector("button:not(:disabled)")?.focus();
  }, [m]);
  return (
    <div id="ctxMenu" className="ctxmenu" hidden={!m} ref={ref}>
      {m && m.actions.map((a, idx) => (a === null ? <div key={idx} className="ctxsep" /> : (
        <Button key={idx} data-ctx-idx={idx} disabled={!!a.disabled} variant="subtle" color="gray" fullWidth size="xs"
          justify="flex-start" fw={400} onClick={() => { window.opsUI.set("ctxMenu", null); if (!a.disabled) a.run(); }}>
          {a.label}
        </Button>
      )))}
    </div>
  );
}

