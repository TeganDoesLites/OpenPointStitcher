import { useRef, useState } from "react";
import { ActionIcon, Button, TextInput } from "@mantine/core";
import { useWorkspaceChanges, workspaceReady } from "./bridge.js";

// Scan rows. Re-reads the page globals (S, drawOrder, sel, selection) each render; copies no state.

// Feather icon paths (MIT), inline so nothing is fetched at runtime.
const svgProps = { viewBox: "0 0 24 24", width: 13, height: 13, fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round" };
const IconLocked = () => (<svg {...svgProps}><rect x="3" y="11" width="18" height="11" rx="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>);
const IconUnlocked = () => (<svg {...svgProps}><rect x="3" y="11" width="18" height="11" rx="2" /><path d="M7 11V7a5 5 0 0 1 9.9-1" /></svg>);
const IconShown = () => (<svg {...svgProps}><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" /><circle cx="12" cy="12" r="3" /></svg>);
const IconHidden = () => (
  <svg {...svgProps}>
    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
    <line x1="1" y1="1" x2="23" y2="23" />
  </svg>
);

function ScanRow({ s, pos, renaming, setRenaming, dragPos }) {
  const cls = s.i === sel ? "sel" : selection.has(s.i) ? "multisel" : "";
  const commitRename = (value) => {
    const name = value.trim();
    s.alias = name === s.name ? "" : name;   // left as the file name, or emptied: no name of its own
    setRenaming(null);
    renderAll();
  };

  return (
    <div
      className={`scan ${cls}`}
      data-i={s.i}
      data-pos={pos}
      draggable={renaming !== s.i}   // while renaming, a drag selects text in the box
      onClick={(ev) => {
        // The whole row is the click target, name included; a double-click to rename selects first.
        selectScan(s.i, ev.shiftKey, ev.ctrlKey || ev.metaKey);
        renderAll();
      }}
      onContextMenu={(ev) => {
        ev.preventDefault();
        openScanContextMenu(s.i, ev.clientX, ev.clientY);
      }}
      onDragStart={() => { dragPos.current = pos; }}
      onDragOver={(ev) => ev.preventDefault()}
      onDrop={(ev) => {
        // Drag to reorder: changes draw order and which scan is the reference only. It splices drawOrder, never S,
        // links or exclusions, so no geometry moves because a row moved. Dropped on a row of another layer, the
        // dragged scans join that layer.
        ev.preventDefault();
        if (dragPos.current === null || dragPos.current === pos) return;
        const dragged = draggedScans(dragPos.current);
        const moved = drawOrder.splice(dragPos.current, 1)[0];
        drawOrder.splice(pos, 0, moved);
        if (pos === 0 || dragPos.current === 0) referenceChosen = true;   // the top changed: the user chose a reference
        dragPos.current = null;
        if (dragged.some((d) => d.layer !== s.layer)) moveToLayer(dragged, s.layer);
        else renderAll();
      }}
    >
      <div className="sw" style={{ background: `rgb(${s.col})` }} />
      <div className="nm">
        {pos === 0 && <span title={referenceChosen
          ? "reference: every run keeps this scan still and aligns the rest to it. Drag another scan to the top to change it"
          : "reference: runs keep this scan (the first by name) still. Drag another scan to the top to choose your own"}>&#9733; </span>}
        {renaming === s.i ? (
          <TextInput
            autoFocus
            size="xs"
            defaultValue={displayName(s)}
            placeholder={s.name}
            classNames={{ input: "num" }}
            onClick={(ev) => ev.stopPropagation()}
            onFocus={(ev) => { const el = ev.currentTarget; el.setSelectionRange(el.value.length, el.value.length); }}
            onBlur={(ev) => commitRename(ev.currentTarget.value)}
            onKeyDown={(ev) => {
              if (ev.key === "Enter") { ev.preventDefault(); ev.currentTarget.blur(); }
              else if (ev.key === "Escape") { ev.preventDefault(); setRenaming(null); renderAll(); }
            }}
          />
        ) : (
          <span
            className="scanname"
            data-rename={s.i}
            title={s.alias ? `file: ${s.name} (double click to rename)` : "double click to rename"}
            onDoubleClick={(ev) => { ev.stopPropagation(); setRenaming(s.i); }}
          >
            {displayName(s)}
          </span>
        )}
        {s.alignMovedM > 0.001 && (
          <span
            className="scan-moved-badge"
            title={`moved by align: ${s.alignMovedM.toFixed(2)}m, ${s.alignMovedDeg.toFixed(1)}deg from where you placed it`}
          >
            &#9650; {s.alignMovedM.toFixed(2)}m
          </span>
        )}
        <div className="mini">
          <span className="numeric">{s.points.toLocaleString()}</span> pts{" "}
          {s.buildError ? (
            <span style={{ color: "var(--bad)" }} title={s.buildError}>Preview failed</span>
          ) : !s.ready ? (
            <span style={{ color: "var(--accent)" }}>Building preview&hellip;</span>
          ) : s.tilt > 3 ? (
            <span style={{ color: "var(--warn)" }}>Tilt <span className="numeric">{s.tilt}&deg;</span></span>
          ) : null}
          {s.reviewed && <span className="reviewed" title="You have reviewed this scan. You can still clean it again at any time">{" "}&#10003;</span>}
        </div>
      </div>
      <RowToggle warn={s.lock} data-lock={s.i} aria-label={s.lock ? "Locked" : "Unlocked"}
        title={s.lock ? "Locked: align will not move this scan. Click to unlock" : "Unlocked: align may move this scan. Click to lock"}
        act={() => { s.lock = !s.lock; }}>
        {s.lock ? <IconLocked /> : <IconUnlocked />}
      </RowToggle>
      <RowToggle warn={!s.vis} data-vis={s.i} aria-label={s.vis ? "Shown" : "Hidden"}
        title={s.vis ? "Shown. Click to hide" : "Hidden. Click to show"}
        act={() => { s.vis = !s.vis; glRebuildPoints(); }}>
        {s.vis ? <IconShown /> : <IconHidden />}
      </RowToggle>
    </div>
  );
}

// The scans a drag carries: the whole selection when the dragged row is part of it, else that row alone.
function draggedScans(pos) {
  const s = S[drawOrder[pos]];
  return selection.has(s.i) ? selectedScansList() : [s];
}

const IconChevron = ({ open }) => (<svg {...svgProps} style={{ transform: open ? "none" : "rotate(-90deg)" }}><polyline points="6 9 12 15 18 9" /></svg>);
const IconDelete = () => (<svg {...svgProps}><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>);
const hex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");

// One layer's header: open/close, colour, name (double click to rename), and an eye and lock that act on every scan
// in it. Dropping scans on it moves them into the layer. name "" is the default layer, which cannot be renamed,
// recoloured or deleted.
function LayerHeader({ name, open, toggleOpen, renaming, setRenaming, dragPos }) {
  const layer = scanLayers.find((l) => l.name === name);
  const scans = layerMembers(name);
  const shown = scans.some((s) => s.vis), locked = scans.length > 0 && scans.every((s) => s.lock);
  const label = name || DEFAULT_LAYER;
  return (
    <div className="layerhead" data-layer={label} onClick={() => selectLayer(name)}
      onDragOver={(ev) => ev.preventDefault()}
      onDrop={(ev) => {
        ev.preventDefault();
        if (dragPos.current === null) return;
        const dragged = draggedScans(dragPos.current);
        dragPos.current = null;
        moveToLayer(dragged, name);
      }}
      title={name ? "A layer: scans meant to line up with each other, such as one floor. Click to select its scans, drop scans here to move them in" : "Scans in no layer of their own. Click to select them, drop scans here to take them out of a layer"}
      style={{ display: "flex", alignItems: "center", gap: 6, padding: "5px 8px", borderBottom: "1px solid var(--line)",
        background: "var(--panel2, rgba(255,255,255,.04))", fontSize: 13, cursor: "pointer" }}>
      <ActionIcon variant="subtle" color="gray" size="sm" aria-label={open ? "Close layer" : "Open layer"} data-layer-open={label}
        onClick={(ev) => { ev.stopPropagation(); toggleOpen(); }}>
        <IconChevron open={open} />
      </ActionIcon>
      {layer ? (
        <input type="color" value={hex(layer.col)} data-layer-colour={label} title="Layer colour, used when View > Colour scans by layer is on"
          onClick={(ev) => ev.stopPropagation()}
          onChange={(ev) => { const v = ev.currentTarget.value; setLayerColour(name, [1, 3, 5].map((k) => parseInt(v.slice(k, k + 2), 16))); }}
          style={{ width: 14, height: 14, padding: 0, border: "none", background: "none", cursor: "pointer" }} />
      ) : <div className="sw" style={{ background: "var(--dim)" }} />}
      <div style={{ flex: 1, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
        {renaming === label ? (
          <TextInput autoFocus size="xs" defaultValue={name} classNames={{ input: "num" }} data-layer-name-input={label}
            onClick={(ev) => ev.stopPropagation()}
            onFocus={(ev) => ev.currentTarget.select()}
            onBlur={(ev) => { setRenaming(null); renameLayer(name, ev.currentTarget.value); }}
            onKeyDown={(ev) => {
              if (ev.key === "Enter") { ev.preventDefault(); ev.currentTarget.blur(); }
              else if (ev.key === "Escape") { ev.preventDefault(); setRenaming(null); }
            }} />
        ) : (
          <span data-layer-name={label} title={name ? "double click to rename" : undefined}
            onDoubleClick={(ev) => { ev.stopPropagation(); if (name) setRenaming(label); }}>
            {label} <span className="mini">({scans.length})</span>
          </span>
        )}
      </div>
      <RowToggle warn={locked} data-layer-lock={label} aria-label={locked ? "Layer locked" : "Layer unlocked"}
        title={locked ? "Every scan in this layer is locked: it stays put while you place the others. Click to unlock them" : "Click to lock every scan in this layer, so it stays put while you place the others"}
        act={() => toggleLayer(name, "lock")}>
        {locked ? <IconLocked /> : <IconUnlocked />}
      </RowToggle>
      <RowToggle warn={!shown && scans.length > 0} data-layer-vis={label} aria-label={shown ? "Layer shown" : "Layer hidden"}
        title={shown ? "Click to hide every scan in this layer, in every view" : "Click to show every scan in this layer"}
        act={() => toggleLayer(name, "vis")}>
        {shown || !scans.length ? <IconShown /> : <IconHidden />}
      </RowToggle>
      {layer && (
        <RowToggle data-layer-delete={label} aria-label="Delete layer"
          title="Delete this layer. Its scans are kept and move to the layer above it"
          act={() => deleteLayer(name)}>
          <IconDelete />
        </RowToggle>
      )}
    </div>
  );
}

// A row's lock or eye button, yellow while the scan is in its unusual state (locked, hidden). A click runs act and
// redraws, without selecting the row.
function RowToggle({ warn, act, children, ...props }) {
  return (
    <ActionIcon variant={warn ? "light" : "subtle"} color={warn ? "yellow" : "gray"} size="sm" {...props}
      onClick={(ev) => { ev.stopPropagation(); act(); renderAll(); }}>
      {children}
    </ActionIcon>
  );
}

export default function ScanList() {
  useWorkspaceChanges();
  const [renaming, setRenaming] = useState(null);
  const [defaultOpen, setDefaultOpen] = useState(true);
  const dragPos = useRef(null);
  if (!workspaceReady()) return null;

  // Hidden scans are skipped, not spliced out of drawOrder, so pos stays a true index for the drag handler.
  const rows = (layer) => drawOrder.map((idx, pos) => {
    const s = S[idx];
    if (!s || s.deleted || (layer !== null && s.layer !== layer)) return null;
    return <ScanRow key={s.i} s={s} pos={pos} renaming={renaming} setRenaming={setRenaming} dragPos={dragPos} />;
  });
  // With no layers the list is flat, as it always was.
  const groups = scanLayers.length ? ["", ...scanLayers.map((l) => l.name)] : [];
  return (
    <>
      {groups.length ? groups.map((name) => {
        const layer = scanLayers.find((l) => l.name === name);
        const open = layer ? layer.open !== false : defaultOpen;
        const toggleOpen = () => { if (layer) { layer.open = !open; renderAll(); } else setDefaultOpen(!open); };
        return (
          <div key={name || DEFAULT_LAYER} data-layer-group={name || DEFAULT_LAYER}>
            <LayerHeader name={name} open={open} toggleOpen={toggleOpen} renaming={renaming} setRenaming={setRenaming} dragPos={dragPos} />
            {open && rows(name)}
          </div>
        );
      }) : rows(null)}
      <Button id="bNewLayer" variant="subtle" size="compact-xs" m={6}
        title="Make a new layer: a group of scans meant to line up with each other, such as one floor of a building. Runs only match scans within one layer, unless you draw a link between two"
        onClick={() => newLayer()}>+ New layer</Button>
      {scanLayers.length > 0 && (
        <Button id="bLineUpFloors" variant="subtle" size="compact-xs" m={6}
          title="Turns and shifts each layer as one piece so its full-height walls sit over the walls of the layers already placed. Shows what would move first; nothing moves until you press Apply, and Ctrl+Z undoes it"
          onClick={() => runLineUpFloors()}>Line up floors</Button>
      )}
    </>
  );
}
