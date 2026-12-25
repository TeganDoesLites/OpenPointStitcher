import { useRef } from "react";
import { Box } from "@mantine/core";

// Range slider for one clip axis, vertical (higher value up) or horizontal (higher value right), drawn as one bar.
// Dragging the middle moves the slice; dragging an end cap moves that end only. Every drag moves by the pointer's
// travel since the press, never to the pointer. The caps sit outside the slice's true ends and the middle is padded by
// a fixed amount, so a thin slice keeps three separate grab zones and the end not dragged never moves on screen.
// Keep role="slider" and aria-value* on each cap, lower first: the browser tests find the ends by them.
const EDGE = 12, MID_MIN = 16, PAD = EDGE + MID_MIN / 2;
const q = (cm) => Math.round(cm * 2) / 2;              // slices are kept to the half centimetre

export default function ClipRangeTrack({
  min, max, value, onChange, onChangeEnd, vertical = true, length = 160, dimmed = false, format = (v) => String(v),
}) {
  // Read at use time: Settings, Appearance, Slicing can change them while the view is open. Values are cm.
  const minGap = () => +(window.clipMinGapCm ?? 5);
  const stepBy = (sliceCm) => (window.clipStepCm === "slice" || window.clipStepCm == null ? sliceCm : +window.clipStepCm);
  const [lo, hi] = value;
  const span = max - min || 1;
  const inner = Math.max(1, length - 2 * PAD);          // px between the lowest and highest value
  const latest = useRef(value);
  latest.current = value;
  const grab = useRef(null);                             // {zone, px, lo, hi}: the slice as it was at the press
  const root = useRef(null);
  const edgeCursor = vertical ? "ns-resize" : "ew-resize";

  const toPx = (v) => PAD + (vertical ? 1 - (v - min) / span : (v - min) / span) * inner;
  const pointerPx = (e) => {
    const r = root.current.getBoundingClientRect();
    return vertical ? e.clientY - r.top : e.clientX - r.left;
  };
  const clampSlice = (a, b) => {
    const w = Math.min(b - a, max - min);
    if (a < min) return [min, min + w];
    if (a + w > max) return [max - w, max];
    return [a, a + w];
  };
  const place = (g, dv) => {
    const gap = minGap();
    if (g.zone === "band") return clampSlice(q(g.lo + dv), q(g.lo + dv) + (g.hi - g.lo));
    if (g.zone === "lo") return [Math.max(min, Math.min(q(g.lo + dv), g.hi - gap)), g.hi];
    return [g.lo, Math.min(max, Math.max(q(g.hi + dv), g.lo + gap))];
  };

  const onPointerDown = (e) => {
    const px = pointerPx(e);
    let zone = e.target.closest?.("[data-zone]")?.dataset.zone;
    let [curLo, curHi] = latest.current;
    if (!zone) {
      // Off the bar: centre the slice on the pointer, then the drag carries on moving it.
      const f = Math.min(1, Math.max(0, (px - PAD) / inner));
      const a = q(min + (vertical ? 1 - f : f) * span - (curHi - curLo) / 2);
      [curLo, curHi] = clampSlice(a, a + (curHi - curLo));
      onChange([curLo, curHi]);
      zone = "band";
    }
    grab.current = { zone, px, lo: curLo, hi: curHi };
    root.current.setPointerCapture(e.pointerId);
    root.current.style.cursor = zone === "band" ? "move" : edgeCursor;
    e.preventDefault();
  };
  const onPointerMove = (e) => {
    const g = grab.current;
    if (!g) return;
    const dv = ((pointerPx(e) - g.px) / inner) * span * (vertical ? -1 : 1);
    const next = place(g, dv);
    const [curLo, curHi] = latest.current;
    if (next[0] !== curLo || next[1] !== curHi) onChange(next);
  };
  const onPointerUp = (e) => {
    if (!grab.current) return;
    grab.current = null;
    root.current.releasePointerCapture(e.pointerId);
    root.current.style.cursor = "pointer";
    if (onChangeEnd) onChangeEnd(latest.current);
  };
  // Arrows here step the slice and stop there, so they never also nudge a scan (the page listens on window).
  const onKeyDown = (e) => {
    const up = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key];
    if (!up) return;
    e.preventDefault();
    e.stopPropagation();
    const [curLo, curHi] = latest.current;
    const step = e.shiftKey ? 1 : Math.max(0.5, stepBy(curHi - curLo));
    onChange(clampSlice(curLo + up * step, curHi + up * step));
    if (onChangeEnd) onChangeEnd(latest.current);
  };

  const along = vertical ? "top" : "left";
  const across = vertical ? "left" : "top";
  const size = vertical ? "height" : "width";
  const thick = vertical ? "width" : "height";
  // The padding depends only on the thinnest-slice setting, never on the ends, so moving one end leaves the other put.
  const pad = Math.max(0, (MID_MIN - (minGap() / span) * inner) / 2);
  const p0 = Math.min(toPx(lo), toPx(hi)), p1 = Math.max(toPx(lo), toPx(hi));
  const bandAt = p0 - pad, bandLen = p1 - p0 + 2 * pad;
  // The lower value sits at the bottom of a vertical track and the left of a horizontal one.
  const caps = [["lo", lo, vertical ? p1 + pad : bandAt - EDGE], ["hi", hi, vertical ? bandAt - EDGE : p1 + pad]];
  const crossCentre = { [across]: "50%", transform: vertical ? "translateX(-50%)" : "translateY(-50%)" };
  return (
    <Box
      ref={root}
      className="clipTrack"
      tabIndex={0}
      title="Drag the middle to move the slice, drag an end to move just that end, or use the arrow keys to step through"
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onKeyDown={onKeyDown}
      style={{
        position: "relative", [thick]: 20, [size]: length,
        cursor: "pointer", opacity: dimmed ? 0.5 : 1, touchAction: "none", userSelect: "none", outline: "none",
      }}
    >
      <Box style={{
        position: "absolute", ...crossCentre, [along]: PAD, [vertical ? "bottom" : "right"]: PAD,
        [thick]: 4, borderRadius: 2, background: "var(--mantine-color-dark-5)",
      }} />
      <Box className="clipBand" data-zone="band" style={{
        position: "absolute", ...crossCentre, [along]: bandAt, [size]: bandLen, [thick]: 12,
        borderRadius: 2, background: "var(--mantine-color-workspace-8)", cursor: "move",
      }}>
        {/* The true thickness, which is what the cut uses; the bar around it is padded to stay grabbable. */}
        <Box className="clipTrue" style={{
          position: "absolute", [along]: pad, [size]: Math.max(2, p1 - p0), [thick]: "100%",
          background: "var(--mantine-color-workspace-5)", pointerEvents: "none",
        }} />
      </Box>
      {caps.map(([id, v, at]) => (
        <Box
          key={id}
          data-zone={id}
          role="slider"
          aria-orientation={vertical ? "vertical" : "horizontal"}
          aria-label={id === "lo" ? "lower edge" : "upper edge"}
          aria-valuemin={min}
          aria-valuemax={max}
          aria-valuenow={v}
          aria-valuetext={format(v)}
          title={`${format(v)}. Drag to move this end of the slice; the other end stays put`}
          style={{
            position: "absolute", ...crossCentre, [along]: at, [size]: EDGE, [thick]: 16, cursor: edgeCursor,
            boxSizing: "border-box", borderRadius: 3, background: "var(--mantine-color-workspace-2)",
            border: "1px solid var(--mantine-color-dark-8)",
          }}
        />
      ))}
    </Box>
  );
}
