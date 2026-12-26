import { useState } from "react";
import { Button, Collapse, Group, NumberInput, Slider, Stack, Text } from "@mantine/core";
import { useWorkspaceChanges, workspaceReady } from "./bridge.js";

// The right sidebar's "Selected" panel. Reads S/sel/selection/AXES; every edit goes through the page's functions
// (applyAxisDelta, nudgeSelected, ...) so the multi-select and lock guards live in one place.
const fmt = (v) => Number(v.toFixed(2));

function Row({ label, children }) {
  return (
    <Group justify="space-between" wrap="nowrap" gap={8}>
      <Text size="xs">{label}</Text>
      {children}
    </Group>
  );
}

function AxisRow({ a, s, dis }) {
  const live = a.get(s);
  // While the box has focus its own text is the truth; otherwise it mirrors
  // the scan. Committed on blur/Enter (the old input's native `change`), not
  // per keystroke, so typing "12" does not apply 1 then 12.
  const [draft, setDraft] = useState(null);
  const commit = (raw) => {
    setDraft(null);
    // An emptied or invalid box is a no-op, not a delta of 0; the box falls back to the scan's real value.
    if (raw === "" || raw == null || Number.isNaN(+raw)) { renderProps(); return; }
    applyAxisDelta(a, +raw);
    renderProps();
    draw();
  };
  return (
    <>
      <Row label={a.label}>
        <Group gap={4} wrap="nowrap">
          <NumberInput
            id={`in_${a.key}`}
            classNames={{ input: "num" }}
            size="xs"
            w={84}
            hideControls
            step={a.step}
            value={draft ?? fmt(live)}
            disabled={dis}
            onChange={(v) => setDraft(v === "" ? "" : v)}
            onBlur={(ev) => { if (draft !== null) commit(ev.currentTarget.value); }}
            onKeyDown={(ev) => { if (ev.key === "Enter") { ev.preventDefault(); commit(ev.currentTarget.value); } }}
          />
          <Text size="xs" ff="var(--mono)" c="dimmed" w={14}>{a.unit === "deg" ? "°" : a.unit}</Text>
        </Group>
      </Row>
      <Slider
        id={`sl_${a.key}`}
        min={a.min}
        max={a.max}
        step={a.step}
        value={Math.min(a.max, Math.max(a.min, live))}
        disabled={dis}
        size="xs"
        label={null}
        onChange={(v) => { applyAxisDelta(a, v); notifyUI(true); draw(); }}
      />
      {a.nudges && (
        <Group gap={4} justify="flex-end" wrap="wrap">
          {a.nudges.map((n) => (
            <Button
              key={n}
              size="compact-xs"
              variant="default"
              data-nudge-axis={a.key}
              data-nudge={n}
              disabled={dis}
              onClick={() => nudgeSelected(a.key, n)}
            >
              <span className="numeric">{n > 0 ? "+" : ""}{n}</span>
            </Button>
          ))}
        </Group>
      )}
    </>
  );
}

// The pieces of the "Selected" panel, drawn by Panels.jsx around the two step sliders. Each is empty until a scan loads.
const chosen = () => (workspaceReady() && S.length && S[sel] ? S[sel] : null);
// Greyed out while the as-imported view is showing, like a locked scan: setPose() refuses edits then.
const fixed = (s) => !!(s.lock || viewAsImported);

export function SelectedName() {
  useWorkspaceChanges();
  const s = chosen();
  if (!s) return null;
  return (
    <Stack gap={4}>
      <Group gap={8} wrap="nowrap">
        <input
          type="color"
          id="in_col"
          value={_rgbToHex(s.col)}
          aria-label="Scan colour"
          title="The scan's colour here - picking which two clouds are which colour is how a person compares a pair. Never touches exported data, which always keeps the real captured colour."
          onChange={(ev) => setSelectedColour(_hexToRgb(ev.target.value))}
        />
        <Text size="sm" fw={600} style={{ wordBreak: "break-word", minWidth: 0 }}>{displayName(s)}</Text>
      </Group>
      {s.lock && <Text size="xs" c="dimmed">Locked: not movable</Text>}
    </Stack>
  );
}

export function AxisRows({ keys }) {
  useWorkspaceChanges();
  const s = chosen();
  if (!s) return null;
  return (
    <Stack gap={6} mt={8}>
      {AXES.filter((a) => keys.includes(a.key)).map((a) => <AxisRow key={`${a.key}:${s.i}`} a={a} s={s} dis={fixed(s)} />)}
    </Stack>
  );
}

// Everything used now and then: pitch, roll and the scan's facts fold away; the way back from a run shows when one moved it.
const MORE_KEY = "openpoint_selected_more";
export function SelectedMore() {
  useWorkspaceChanges();
  const [open, setOpen] = useState(() => localStorage.getItem(MORE_KEY) === "1");
  const s = chosen();
  if (!s) return null;
  const dis = fixed(s);
  const movedByAlign = s.alignMovedM > 0.001 && !viewAsImported;
  const flip = () => { localStorage.setItem(MORE_KEY, open ? "0" : "1"); setOpen(!open); };
  return (
    <Stack gap={6} mt={10}>
      <Button
        id="bResetRot"
        variant="default"
        fullWidth
        size="xs"
        disabled={dis}
        title="Sets yaw, pitch and roll to exactly 0 degrees for every selected scan (Alt+R). The scan turns about its own centre, so the centre stays put and the stored x/y move with it."
        onClick={() => resetRotationSelected()}
      >
        Reset rotation (0&deg;)
      </Button>
      {movedByAlign && (
        <>
          <Row label="Moved by align">
            <Text size="xs" ff="var(--mono)" c="var(--warn)">{s.alignMovedM.toFixed(2)} m, {s.alignMovedDeg.toFixed(1)}&deg;</Text>
          </Row>
          <Button id="bRevertOne" variant="default" fullWidth size="xs" onClick={() => revertSelectedToPlacement()}>
            Revert to my placement
          </Button>
        </>
      )}
      <Button id="selectedMore" variant="subtle" size="xs" fullWidth justify="space-between" px={4} aria-expanded={open} onClick={flip}
        title="Pitch, roll, and what the tool found in this scan" rightSection={open ? "\u25B4" : "\u25BE"}>Tilt and details</Button>
      <Collapse in={open} transitionDuration={0}>
        <Stack gap={6}>
          {AXES.filter((a) => a.key === "pitch" || a.key === "roll").map((a) => <AxisRow key={`${a.key}:${s.i}`} a={a} s={s} dis={dis} />)}
          {s.alias && <Row label="File"><Text size="xs" ta="right" style={{ wordBreak: "break-word" }}>{s.name}</Text></Row>}
          <Row label="Levelled by"><Text size="xs" ff="var(--mono)">{s.tilt}&deg;</Text></Row>
          <Row label="Walls found"><Text size="xs" ff="var(--mono)">{s.walls.length}</Text></Row>
          <Row label="Footprint"><Text size="xs" ff="var(--mono)">{s.area} m&sup2;</Text></Row>
          {!isAtAsImported(s) && !viewAsImported && (
            <Button
              id="bRevertAsImported"
              variant="default"
              fullWidth
              size="xs"
              title="Goes all the way back to how this scan looked the moment it came in - further back than 'revert to my placement'."
              onClick={() => revertSelectedToAsImported()}
            >
              Revert to as imported
            </Button>
          )}
        </Stack>
      </Collapse>
    </Stack>
  );
}
