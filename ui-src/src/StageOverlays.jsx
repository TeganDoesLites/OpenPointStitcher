import { useLayoutEffect, useRef, useState } from "react";
import { ActionIcon, Button, Checkbox, CloseButton, Group, Menu, NativeSelect, Text, TextInput } from "@mantine/core";
import { IconAdjustmentsHorizontal } from "@tabler/icons-react";
import { useUI } from "./bridge.js";
import { SliderRow } from "./MenuControls.jsx";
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

// Docked above the view (#stageDock), never over it. The top row holds the scan, the three steps and the finishing
// buttons; the second the tool that picks points, then the controls of the step you are on, then history.
// The page script owns the two Remove buttons' .disabled: no disabled prop here, or Mantine keeps them grey for good.
// The page script sets data-tool and data-has-sel on #reviewBar; workspace.css hides the sections that do not apply.
const Sec = ({ label, className = "", children, ...rest }) => (
  <Group gap={6} wrap="wrap" className={`rvSection ${className}`} {...rest}>
    {label && <Text component="span" className="rvHeading">{label}</Text>}{children}
  </Group>
);

// Which step shows is the page script's (window.opsUI "reviewStep", setReviewStep): it starts at the first one, and
// Next scan keeps the one you are on.
const LongShort = ({ long, short }) => <><span className="rvLong">{long}</span><span className="rvShort">{short}</span></>;
const STEPS = [
  ["clean", "1. Clean up", "Clean", "Take out what does not belong: people, reflections, stray points, walls that are not there"],
  ["floor", "2. Floor and ceiling", "Floor", "Say where the floor and ceiling are, and which points are stairs"],
  ["labels", "3. Labels", "Labels", "Name features and label points. Optional: labels only teach and score the wall finder"],
];

export function ReviewBar() {
  const step = useUI("reviewStep") || "clean";
  return (
    <div id="reviewBar" data-step={step} style={hidden}>
      <Group justify="space-between" wrap="nowrap" gap={12} className="rvRow">
        <Text component="b" size="sm" truncate miw={40} className="rvTitle" style={{ flex: "0 1 auto" }}><span className="rvLong">Reviewing </span><span id="rvName"></span></Text>
        <Button.Group id="rvSteps" style={{ flex: "none" }}>
          {STEPS.map(([key, long, short, title]) => (
            <B key={key} data-rvstep={key} variant={step === key ? "filled" : "default"} aria-pressed={step === key} title={title}
              onClick={() => setReviewStep(key)}><LongShort long={long} short={short} /></B>
          ))}
        </Button.Group>
        <Group gap={8} wrap="nowrap" className="rvFinish" style={{ flex: "none" }}>
          <Tick id="rvOthers" style={{ whiteSpace: "nowrap" }} title="Show the other scans faintly behind this one"
            label={<LongShort long="Show other scans" short="Others" />} />
          <span id="rvOthersWrap" style={{ width: 80, flex: "none", display: "none" }} title="How strongly the other scans show">
            <SettingSlider id="rvOthersLevel" min={10} max={80} step={5} defaultValue={35} title="How strongly the other scans show" />
          </span>
          <Tick id="rvReviewed" title="I have reviewed this scan" label={<LongShort long="I have reviewed this scan" short="Reviewed" />} />
          <B id="rvPrev" style={hidden} title="Back to the one before it in the scans you picked"><LongShort long="Previous" short="Prev" /></B>
          <B id="rvNext" title="On to the next of the scans you picked, or, reviewing one, the next scan you have not reviewed yet">
            <LongShort long="Next scan" short="Next" /></B>
          <B id="rvDone" variant="filled" title="Leave review and bring back the scans you had showing">Done</B>
        </Group>
      </Group>
      <Group gap={14} wrap="wrap" className="rvRow rvTools">
        <Sec label="Pick points with">
          <B data-rvtool="navigate" title="Move the view; nothing is selected">View</B>
          <B data-rvtool="box" title="Drag a box over points to select them">Box</B>
          <B data-rvtool="lasso" title="Draw round points to select them">Lasso</B>
          <B data-rvtool="brush" title="Paint over points to select them">Brush</B>
          <span id="rvBrushWrap" style={{ width: 90 }} title="Brush size">
            <SettingSlider id="rvBrush" min={4} max={80} defaultValue={20} title="Brush size" />
          </span>
          <B className="rv-select" id="rvClearSel" title="Escape">Clear selection</B>
          <B className="rvStep-clean" data-rvtool="walls" title="In Plan view: click a wall to pick it, drag it in or out, drag its orange end dots to set where it starts and ends, Delete removes it; drag on empty space to draw a wall the tool missed">Walls</B>
        </Sec>
        <Sec className="rvStep-clean">
          <Sec className="rv-select">
            <B id="rvRemove" variant="filled" title="Leave the selected points out of alignment and export (Delete)">Remove selected</B>
          </Sec>
          <Sec className="rv-walls">
            <B id="rvWallRemove" variant="filled" title="Remove the wall you picked (Delete does the same). Undo puts it back">Remove wall</B>
            <Group id="rvWallTags" gap={12} wrap="wrap" style={hidden}
              title="What the picked wall has in it, somewhere along it: kept with your corrections, and used to score how well the tool finds them">
              <Text component="span" size="xs" c="dimmed">Contains:</Text><WallTags />
            </Group>
          </Sec>
          <Tick id="rvShowRemoved" label="Show removed" title="Show removed points in grey instead of hiding them" />
        </Sec>
        <Sec label="Floor" className="rvStep-floor" title="Heights above this scan's detected floor. Drag the labels on the planes in the side or angled view, type a height, or select points and mark them">
          <TextInput id="rvFloor" type="number" step="0.01" size="xs" w={70} classNames={{ input: "numeric" }} /> m
          <B id="rvFloorSel" title="The selected points are the floor">Selected is floor</B>
        </Sec>
        <Sec label="Ceiling" className="rvStep-floor">
          <TextInput id="rvCeil" type="number" step="0.01" size="xs" w={70} classNames={{ input: "numeric" }} /> m
          <B id="rvCeilSel" title="The selected points are the ceiling">Selected is ceiling</B>
          <B id="rvMarksReset" title="Back to the floor and ceiling the tool found">As found</B>
        </Sec>
        <Sec label="Stairs" className="rvStep-floor" title="Stairs stay in the scan; once it is re-processed they are not taken for a wall or a floor">
          <B id="rvStairs" title="The selected points are stairs">Selected is stairs</B>
          <B id="rvStairsClear" title="Take the stairs mark off this scan">Clear stairs</B>
        </Sec>
        <Sec className="rvStep-floor">
          <Tick id="rvKeepLevel" label="Keep the iPhone's level"
            title="Off by default: the scan is levelled to its own floor. On: keep the level the iPhone recorded and do not straighten the scan to its floor, for a raked or sloped floor. Saves, then rebuilds this scan's preview and says how far off level its floor is" />
        </Sec>
        {/* Labels on selected points: the answer key the wall finders are scored against. */}
        <Sec label="Label as" id="rvLabelTools" className="rvStep-labels" title="Label the selected points with what they really are, people and pets included. Used to score how well the tool finds walls, doors, windows and furniture, and to train the point classifier (tools/train_point_labels.py); changes nothing about alignment or export">
          <NativeSelect id="rvLabelPick" size="xs" w={150} data={[]} title="What the selected points really are" />
          <B id="rvLabelApply" title="Label the selected points as the kind picked beside it">Label selected</B>
          <Tick id="rvShowLabels" label="Show labels" defaultChecked title="Colour labelled points by their label" />
          <B id="rvHideCeiling" title="Slice this scan just under its ceiling and just above its floor, so you look down at the room from above">Slice off the ceiling</B>
        </Sec>
        <Sec label="Landmark" className="rvStep-labels" title="A landmark is a named feature; the same name in another scan links the two scans on it">
          <B id="rvLandmark" title="Name the selected points as a landmark; the same name in another scan links the two scans on it">Name selected...</B>
          <Group id="rvLandmarkForm" gap={6} wrap="wrap" style={hidden}>
            <TextInput id="rvLmName" size="xs" w={170} placeholder="Name, e.g. stage left column"
              title="A name you choose. Use exactly the same name for the same feature in every scan that sees it" list="lmNames" />
            <datalist id="lmNames" />
            <NativeSelect id="rvLmKind" size="xs" title="What kind of feature this is"
              data={["window", "doorway", "half wall", "drop ceiling", "column", "other"]} />
            <B id="rvLmSave">Name it</B><B id="rvLmCancel">Cancel</B>
          </Group>
        </Sec>
        <Sec className="rvHistory" style={{ marginLeft: "auto" }}>
          <B id="rvUndo" title="Undo (Ctrl+Z)">Undo</B><B id="rvRedo" title="Redo (Ctrl+Shift+Z)">Redo</B>
          <Menu position="bottom-end" shadow="md" withinPortal keepMounted transitionProps={{ duration: 0 }}>
            <Menu.Target><B data-rvafter title="What to do with this scan once it is cleaned and marked"><LongShort long="When finished ▾" short="After ▾" /></B></Menu.Target>
            <Menu.Dropdown>
              <Menu.Item id="rvReprocess" title="Save, then find this scan's level, floor heights and walls again with the removed points left out, and say what changed">Re-process this scan</Menu.Item>
              <Menu.Item id="rvRecheck" title="Run from my alignment on this scan's links only; every other scan stays where it is">Re-check its links</Menu.Item>
            </Menu.Dropdown>
          </Menu>
        </Sec>
      </Group>
      <div id="rvInfo"></div>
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
      <TextInput id="msNote" size="xs" w={130} placeholder="Note (optional)"
        title="Anything worth remembering about this run, e.g. under the bulkhead, laser at chest height" />
      <span id="msEnds" className="rvGroup" style={hidden}>Ends pinned to
        <NativeSelect id="msEndA" size="xs" data={[]} title="Which scan's copy of the first wall this end is pinned to. Only scans other than the other end's are offered" />
        and <NativeSelect id="msEndB" size="xs" data={[]} title="Which scan's copy of the second wall this end is pinned to. Only scans other than the other end's are offered" />
      </span>
      <B id="msAdd" variant="filled" title="Keep this measurement (Enter)">Add</B>
      <B id="msDrop" style={hidden} title="Take this measurement off. Undo puts it back">Drop</B>
      <B id="msCancel" title="Drop a new measurement, or put an edited one back as it was (Esc)">Cancel</B>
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

// Top left of the view: how the points draw, beside the points they change. The panel stays in the page while folded,
// because the page script binds the sliders once at load.
const DISPLAY_KEY = "openpoint_display_open";
export function DisplayPanel() {
  const [open, setOpen] = useState(() => localStorage.getItem(DISPLAY_KEY) === "1");
  const flip = () => { localStorage.setItem(DISPLAY_KEY, open ? "0" : "1"); setOpen(!open); };
  return (
    <>
      <B id="displayToggle" aria-expanded={open} onClick={flip} leftSection={<IconAdjustmentsHorizontal size={14} stroke={1.8} />}
        title="How the points draw: how see-through, how big, and how bright outside the slice and on the grid">Display {open ? "\u25B4" : "\u25BE"}</B>
      <div id="displayPanel" style={open ? undefined : hidden}>
        <SliderRow label="Opacity" labId="opLab" labInitial="55%" id="opacity" min={8} max={100} defaultValue={55}
          title="How see-through the points draw, for every scan at once. Display only." />
        <SliderRow label="Point size" labId="ptSizeLab" labInitial="1.4 px" id="pointSize" min={5} max={50} defaultValue={14}
          title="How big each point draws on screen; the selected scan draws a little bigger. Display only." />
        <SliderRow label="Brightness outside the slice" labId="outOfClipLab" labInitial="0%" id="outOfClipOpacity" min={0} max={100} defaultValue={0}
          title="With Clip on, points outside the slice are hidden by default (0%). Raise this to show them dimly instead, as a ghost of the rest of the building." />
        <SliderRow label="Grid brightness" labId="gridOpLab" labInitial="100%" id="gridOpacity" min={0} max={100} defaultValue={100}
          title="How bright the floor grid draws. Display only, does not change the grid itself." />
      </div>
    </>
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
    // The menu is zoomed by the Text size setting, so its own pixels are that much bigger than the window's.
    const z = parseFloat(getComputedStyle(el).zoom) || 1;
    el.style.left = `${Math.max(4, Math.min(m.x, innerWidth - el.offsetWidth * z - 4)) / z}px`;
    el.style.top = `${Math.max(4, Math.min(m.y, innerHeight - el.offsetHeight * z - 4)) / z}px`;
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

