import { useLayoutEffect, useRef } from "react";
import { ActionIcon, Button, Checkbox, NativeSelect, TextInput } from "@mantine/core";
import { useUI } from "./bridge.js";
import SettingSlider from "./SettingSlider.jsx";

// What floats on the view: the notices along its top (review bar, measure form, the notice bars), the panel collapse
// tabs and the right-click menu. Same contract as Panels.jsx: rendered once with the ids the page script binds at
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

function ReviewBar() {
  return (
    <div id="reviewBar" style={hidden}>
      <b>Reviewing <span id="rvName"></span></b>
      <span className="rvGroup">
        <B data-rvtool="navigate" title="Move the view; nothing is selected">View</B>
        <B data-rvtool="box" title="Drag a box over points to select them">Box</B>
        <B data-rvtool="lasso" title="Draw round points to select them">Lasso</B>
        <B data-rvtool="brush" title="Paint over points to select them">Brush</B>
        <B data-rvtool="walls" title="In Plan view: click a wall to pick it, drag it in or out, drag its orange end dots to set where it starts and ends, Delete removes it; drag on empty space to draw a wall the tool missed">Walls</B>
        <B id="rvWallRemove" disabled title="Remove the wall you picked (Delete does the same). Undo puts it back">Remove wall</B>
        <span id="rvWallTags" className="rvGroup" style={hidden}
          title="What the picked wall has in it, somewhere along it: kept with your corrections, and used to score how well the tool finds them">
          contains at least one: <WallTags />
        </span>
        <span id="rvBrushWrap" style={{ width: 90 }} title="Brush size">
          <SettingSlider id="rvBrush" min={4} max={80} defaultValue={20} title="Brush size" />
        </span>
      </span>
      <B id="rvRemove" disabled title="Leave the selected points out of alignment and export (Delete)">Remove selected</B>
      <B id="rvClearSel" title="Escape">Clear selection</B>
      <B id="rvUndo">Undo</B><B id="rvRedo">Redo</B>
      <Tick id="rvShowRemoved" label="show removed" title="Show removed points in grey instead of hiding them" />
      <span className="rvGroup rvNotLabel" title="Heights above this scan's detected floor. Drag the labels on the planes in the side or angled view, type a height, or select points and mark them">
        floor <TextInput id="rvFloor" type="number" step="0.01" size="xs" w={70} classNames={{ input: "numeric" }} /> m
        <B id="rvFloorSel">selected points are floor</B>
        ceiling <TextInput id="rvCeil" type="number" step="0.01" size="xs" w={70} classNames={{ input: "numeric" }} /> m
        <B id="rvCeilSel">selected points are ceiling</B>
        <B id="rvMarksReset" title="Back to the floor and ceiling the tool found">as found</B>
      </span>
      <span className="rvGroup rvNotLabel" title="Stairs stay in the scan; once it is re-processed they are not taken for a wall or a floor">
        <B id="rvStairs">selected points are stairs</B>
        <B id="rvStairsClear">clear stairs</B>
      </span>
      {/* A named feature; the same name in two scans links them. */}
      <span className="rvGroup rvNotLabel" title="Slice and select a feature (a window, doorway, half wall, drop ceiling, column), then name it. Give the same feature the same name in another scan and the two scans are linked on it">
        <B id="rvLandmark" title="Name the selected points as a landmark; the same name in another scan links the two scans on it">selected points are a landmark...</B>
        <span id="rvLandmarkForm" className="rvGroup" style={hidden}>
          <TextInput id="rvLmName" size="xs" w={170} placeholder="name, e.g. stage left column"
            title="A name you choose. Use exactly the same name for the same feature in every scan that sees it" list="lmNames" />
          <datalist id="lmNames" />
          <NativeSelect id="rvLmKind" size="xs" title="What kind of feature this is"
            data={["window", "doorway", "half wall", "drop ceiling", "column", "other"]} />
          <B id="rvLmSave">name it</B><B id="rvLmCancel">cancel</B>
        </span>
      </span>
      {/* Labels on selected points: the answer key the wall finders are scored against. */}
      <span className="rvGroup" id="rvLabelGroup" title="Label the selected points with what they really are, people and pets included. Used to score how well the tool finds walls, doors, windows and furniture, and to train the point classifier (tools/train_point_labels.py); changes nothing about alignment or export">
        <B id="rvLabelOpen" title="Open the labelling tools (they fold away so the bar stays small)">label points...</B>
        <span id="rvLabelTools" className="rvGroup" style={hidden}>
          <B id="rvHideCeiling" title="Slice this scan just under its ceiling and just above its floor, so you look down at the room from above">slice off the ceiling</B>
          label as: <NativeSelect id="rvLabelPick" size="xs" data={[]} title="What the selected points really are" />
          <B id="rvLabelApply" title="Label the selected points as the kind picked beside it">label selected</B>
          <Tick id="rvShowLabels" label="show labels" defaultChecked title="Colour labelled points by their label" />
        </span>
      </span>
      <B className="rvNotLabel" id="rvReprocess" title="Save, then find this scan's level, floor heights and walls again with the removed points left out, and say what changed">Re-process this scan</B>
      <span className="rvNotLabel"><Tick id="rvKeepLevel" label="keep the iPhone's level"
        title="Off by default: the scan is levelled to its own floor. On: keep the level the iPhone recorded and do not straighten the scan to its floor, for a raked or sloped floor. Saves, then rebuilds this scan's preview and says how far off level its floor is" /></span>
      <B className="rvNotLabel" id="rvRecheck" title="Run from my alignment on this scan's links only; every other scan stays where it is">Re-check its links</B>
      <Tick id="rvReviewed" label="I have reviewed this scan" />
      <B id="rvNext" title="On to the next of the scans you picked, or, reviewing one, the next scan you have not reviewed yet">Next scan</B>
      <B id="rvDone" variant="filled">Done</B>
      <div id="rvInfo" className="mini"></div>
    </div>
  );
}

// Scans that did not connect after a run: the page hands over [{label, review}] buttons and a line of text.
function ConnectNudge() {
  const n = useUI("connectNudge");
  return (
    <div id="connectNudge" className="stage-bar" style={n ? undefined : hidden}>
      {n && <>
        <span>{n.text}</span>
        {n.buttons.map((b, i) => <B key={i} color="workspace" variant="outline" onClick={b.run}>{b.label}</B>)}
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

// Mounted into #stageNotices. Order is the order the notices stack in.
export function StageNotices() {
  return (
    <>
      <ReviewBar />
      <div id="reviewNudge" className="stage-bar" style={hidden}><span id="reviewNudgeText"></span>
        <B id="reviewNudgeGo" color="workspace" variant="outline">Review the next one</B></div>
      <div id="jobNotice" style={hidden}></div>
      <ConnectNudge />
      <div id="layerPreview" className="stage-bar" style={hidden}><span>Previewing the floor move.</span>
        <B id="layerPreviewApply" color="workspace" variant="outline">Apply</B>
        <B id="layerPreviewBack">Put back</B></div>
      <div id="staleWarn" style={hidden}></div>
      <div id="stateLine" title="What the current placement file actually is - read from the saved data, not remembered"></div>
      <div id="seedSummary" style={hidden} title="What the last automatic align was seeded from, and how the adjacency filter narrowed the pairs it attempted"></div>
      <div id="hint" style={hidden}></div>
      <MeasureForm />
    </>
  );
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

