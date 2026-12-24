import { useRef } from "react";
import { Box } from "@mantine/core";

// Range slider for one clip axis, vertical (higher value up) or horizontal (higher value right), drawn as one bar.
// Dragging the middle moves the slice; dragging an edge grows or shrinks it around its centre (Shift: that end only).
// Every drag moves by the pointer's travel since the press, never to the pointer. However thin the slice, the bar is
// drawn at least MIN_BAR px long so its middle and both edges stay grabbable. Keep role="slider" and aria-value* on
// each edge, lower first: the browser tests find the edges by them.
const MIN_BAR = 40, EDGE = 10, PAD = MIN_BAR / 2;
const q = (cm) => Math.round(cm * 2) / 2;              // slices are kept to the half centimetre

export default function ClipRangeTrack({
  min, max, value, onChange, onChangeEnd, vertical = true, length = 160, dimmed = false, format = (v) => String(v),
}) {
  // Read at use time: Settings, Appearance, Slicing can change them while the view is open. Values are cm.
  const minGap = () => +(window.clipMinGapCm ?? 5);
  const stepBy = (sliceCm) => (window.clipStepCm === "slice" || window.clipStepCm == null ? sliceCm : +window.clipStepCm);
  const [lo, hi] = value;
  const span = max - min || 1;
  const inner = Math.max(1, length - 2 * PAD);          // travel of the slice's centre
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
  const place = (g, dv, oneEnd) => {
    const gap = minGap();
    if (g.zone === "band") return clampSlice(q(g.lo + dv), q(g.lo + dv) + (g.hi - g.lo));
    if (oneEnd && g.zone === "lo") return [Math.max(min, Math.min(q(g.lo + dv), g.hi - gap)), g.hi];
    if (oneEnd) return [g.lo, Math.min(max, Math.max(q(g.hi + dv), g.lo + gap))];
    const w = Math.max(gap, q(g.hi - g.lo + 2 * (g.zone === "hi" ? dv : -dv)));
    const a = q((g.lo + g.hi) / 2 - w / 2);
    return clampSlice(a, a + w);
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
    const next = place(g, dv, e.shiftKey);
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
  const centre = (toPx(lo) + toPx(hi)) / 2, trueLen = Math.abs(toPx(hi) - toPx(lo));
  const barLen = Math.max(MIN_BAR, trueLen), shown = Math.max(2, trueLen);
  // The lower value sits at the bottom of a vertical track and the left of a horizontal one.
  const edges = [["lo", lo, vertical ? barLen - EDGE : 0], ["hi", hi, vertical ? 0 : barLen - EDGE]];
  return (
    <Box
      ref={root}
      className="clipTrack"
      tabIndex={0}
      title="Drag the middle to move the slice, drag an end to make it thicker or thinner, or use the arrow keys to step through"
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onKeyDown={onKeyDown}
      style={{
        position: "relative", [thick]: 20, [size]: length,
        cursor: "pointer", opacity: dimmed ? 0.5 : 1, touchAction: "none", userSelect: "none", outline: "none",
      }}
    >
      <Box style={{
        position: "absolute", [across]: "50%", [along]: PAD, [vertical ? "bottom" : "right"]: PAD,
        [thick]: 4, transform: vertical ? "translateX(-50%)" : "translateY(-50%)",
        borderRadius: 2, background: "var(--mantine-color-dark-5)",
      }} />
      <Box className="clipBand" data-zone="band" style={{
        position: "absolute", [across]: "50%", [along]: centre - barLen / 2, [size]: barLen,
        [thick]: 12, transform: vertical ? "translateX(-50%)" : "translateY(-50%)",
        borderRadius: 3, background: "var(--mantine-color-workspace-8)", cursor: "move",
      }}>
        {/* The true thickness, which is what the cut uses; the bar around it may be drawn longer. */}
        <Box className="clipTrue" style={{
          position: "absolute", [along]: (barLen - shown) / 2, [size]: shown, [thick]: "100%",
          background: "var(--mantine-color-workspace-5)", pointerEvents: "none",
        }} />
        {edges.map(([id, v, at]) => (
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
            title={`${format(v)}. Drag to make the slice thicker or thinner around its middle; Shift-drag moves this end only`}
            style={{
              position: "absolute", [along]: at, [size]: EDGE, [thick]: "100%", cursor: edgeCursor, boxSizing: "border-box",
              borderRadius: 3, background: "var(--mantine-color-workspace-2)", border: "1px solid var(--mantine-color-dark-8)",
            }}
          />
        ))}
      </Box>
    </Box>
  );
}
