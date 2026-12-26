import { useEffect, useRef, useState } from "react";
import { Checkbox, Text } from "@mantine/core";
import ClipRangeTrack from "./ClipRangeTrack.jsx";
import { useEveryFrame, useQuietState } from "./bridge.js";

// About two thirds of the view's edge, less room for the box and the readout. A short view fits the vertical bars,
// box and readout included (V_CHROME), between the zoom slider (TOP_CLEAR) and the X bar (BOTTOM_CLEAR); main.jsx
// centres them in that band. Below MIN_VERTICAL only when the view is too short for both (fitPanels keeps it taller).
const EDGE_SHARE = 0.66, CHROME_PX = 90, MIN_LENGTH = 120, MIN_VERTICAL = 80, MIN_SQUEEZED = 40;
export const TOP_CLEAR = 30, BOTTOM_CLEAR = 48;
const V_CHROME = 66;
function useEdgeLength(vertical) {
  const measure = () => {
    const st = document.getElementById("stage");
    const edge = st ? (vertical ? st.clientHeight : st.clientWidth) : 0;
    const fit = vertical ? edge - TOP_CLEAR - BOTTOM_CLEAR - V_CHROME : Infinity;
    const long = Math.max(MIN_LENGTH, Math.round(edge * EDGE_SHARE) - CHROME_PX);
    return vertical ? Math.max(MIN_SQUEEZED, Math.min(Math.max(long, MIN_VERTICAL), fit)) : Math.max(MIN_LENGTH, long);
  };
  const [len, setLen] = useState(measure);
  useEffect(() => {
    const st = document.getElementById("stage");
    if (!st || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => setLen(measure()));
    ro.observe(st);
    return () => ro.disconnect();
  }, [vertical]);
  return len;
}

// One clip axis (slider pair) per instance, mounted on a viewport edge; a view onto the shared clip global.
export default function ClipAxisSlider({ axis, orientation, style = {} }) {
  const length = useEdgeLength(orientation === "vertical");
  // The bars show only while Clip is on (the toolbar button, V, or turning an axis on with X, Y or Z).
  const [shown, setShown] = useQuietState(() => (typeof clipMasterOn !== "undefined" ? clipMasterOn : false));
  const [on, setOn] = useQuietState(() => (typeof clip !== "undefined" ? clip[axis].on : false));
  const [range, setRange] = useQuietState(() => {
    if (typeof clip === "undefined") return [0, 100];
    const c = clip[axis];
    return [c.lo ?? 0, c.hi ?? 100];
  });
  const [bounds, setBounds] = useQuietState(() => {
    if (typeof clip === "undefined") return [0, 100];
    const c = clip[axis];
    return [c.rangeMin ?? 0, c.rangeMax ?? 100];
  });
  // Don't fight an in-progress drag: the poll below must not overwrite what the drag just set, and
  // updateClipRange() can move rangeMin/rangeMax as scans stream in.
  const draggingRef = useRef(false);

  useEveryFrame(() => {
    if (typeof clipMasterOn !== "undefined") setShown(clipMasterOn);
    if (!draggingRef.current && typeof clip !== "undefined") {
      const c = clip[axis];
      setOn(c.on);
      if (c.lo != null && c.hi != null) setRange([c.lo, c.hi]);
      if (c.rangeMin != null && c.rangeMax != null) setBounds([c.rangeMin, c.rangeMax]);
    }
  }, [axis]);

  const writeOn = (checked) => {
    if (typeof clip === "undefined") return;
    clip[axis].on = checked;
    setOn(checked);
    if (typeof updateClipToggleBtnVisual === "function") updateClipToggleBtnVisual();
    if (typeof draw === "function") draw();
    // A clicked checkbox keeps focus and swallows every hotkey, so give focus back.
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
  };

  const writeRange = (v) => {
    if (typeof clip === "undefined") return;
    clip[axis].lo = v[0];
    clip[axis].hi = v[1];
    setRange(v);
    if (typeof draw === "function") draw();
  };

  const toMetres = (cm) => (cm / 100).toFixed(cm % 1 ? 3 : 2);  // a half-centimetre end shows its third decimal

  return (
    <div data-clip-bar={axis} style={{ position: "absolute", zIndex: 6, ...style, display: shown ? undefined : "none" }}>
      <div
        style={{
          display: "flex",
          flexDirection: orientation === "vertical" ? "column" : "row",
          alignItems: "center",
          gap: 6,
        }}
      >
        <Checkbox
          checked={on}
          onChange={(e) => writeOn(e.currentTarget.checked)}
          size="xs"
          label={axis.toUpperCase()}
          title={`Clip along ${axis.toUpperCase()} on or off (shortcut: ${axis.toUpperCase()})`}
          styles={{ label: { color: "var(--ink)", fontSize: 13, fontWeight: 600 } }}
        />
        <ClipRangeTrack
          min={bounds[0]}
          max={bounds[1]}
          value={range}
          vertical={orientation === "vertical"}
          length={length}
          onChange={(v) => {
            draggingRef.current = true;
            writeRange(v);
          }}
          onChangeEnd={() => {
            draggingRef.current = false;
          }}
          dimmed={!on}
          format={(v) => `${toMetres(v)} m`}
        />
        {/* A fixed width with the number font, so the bar centred on this box never shifts as the numbers change. */}
        <Text size="xs" c="dimmed" ff="var(--mono)" ta="center" w={orientation === "vertical" ? "11ch" : "21ch"}
          style={{ whiteSpace: "nowrap" }}>
          {toMetres(range[0])} to{orientation === "vertical" ? <br /> : " "}{toMetres(range[1])} m
        </Text>
      </div>
    </div>
  );
}
