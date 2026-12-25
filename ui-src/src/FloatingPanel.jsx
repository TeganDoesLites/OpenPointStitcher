import { useLayoutEffect, useRef } from "react";
import { ActionIcon, CloseButton, Group, Paper, Text } from "@mantine/core";

// A window over the workspace: drag it by its title bar, resize it from its bottom-right corner (CSS resize). Where
// the user put it and the size they gave it are remembered per name; a window smaller than that is fitted to it for
// now without forgetting them. ↺ in the title bar, or a double-click on the title, puts it back where it starts.
// start(w, h) gives the first place ({left, top}), the middle by default; width may be a function, asked each time.
const MARGIN = 8;
const key = (name) => `floatingPanel:${name}`;
const centred = (w, h) => ({ left: (innerWidth - w) / 2, top: (innerHeight - h) / 2 });

export function load(name) {
  try { return JSON.parse(localStorage.getItem(key(name))) || {}; } catch (e) { return {}; }
}
export function forget(name) {
  try { localStorage.removeItem(key(name)); } catch (e) { /* private mode */ }
}
export function save(name, patch) {
  try { localStorage.setItem(key(name), JSON.stringify({ ...load(name), ...patch })); } catch (e) { /* private mode */ }
}

export default function FloatingPanel({ name, id, title, titleId, onClose, closeTitle, start = centred, width = 420, height,
  minWidth = 260, minHeight = 120, children, className = "", ...rest }) {
  const ref = useRef(null);

  // Size first (saved, or the default), shrunk to the window; then the place, kept fully on screen.
  const place = () => {
    const el = ref.current;
    if (!el) return;
    const saved = load(name);
    const w = saved.w || (typeof width === "function" ? width() : width);
    el.style.width = `${Math.min(w, innerWidth - 2 * MARGIN)}px`;
    const h = saved.h || height;
    el.style.height = h ? `${Math.min(h, innerHeight - 2 * MARGIN)}px` : "";
    const r = el.getBoundingClientRect();
    const p = saved.left != null ? saved : start(r.width, r.height);
    el.style.left = `${Math.max(MARGIN, Math.min(p.left, innerWidth - r.width - MARGIN))}px`;
    el.style.top = `${Math.max(MARGIN, Math.min(p.top, innerHeight - r.height - MARGIN))}px`;
  };
  useLayoutEffect(() => {
    place();
    const el = ref.current;
    addEventListener("resize", place);
    // A resize from the corner ends with the pointer let go: remember the size only if it changed.
    let before = null;
    const down = () => { before = [el.offsetWidth, el.offsetHeight]; };
    const up = () => {
      if (before && (before[0] !== el.offsetWidth || before[1] !== el.offsetHeight))
        save(name, { w: el.offsetWidth, h: el.offsetHeight });
      before = null;
    };
    el.addEventListener("pointerdown", down);
    addEventListener("pointerup", up);
    return () => { removeEventListener("resize", place); removeEventListener("pointerup", up); el.removeEventListener("pointerdown", down); };
  }, []);

  const drag = (e) => {
    if (e.button !== 0 || e.target.closest("button,input,select,textarea,a")) return;
    const el = ref.current, r = el.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    const move = (m) => {
      el.style.left = `${Math.max(MARGIN, Math.min(m.clientX - dx, innerWidth - r.width - MARGIN))}px`;
      el.style.top = `${Math.max(MARGIN, Math.min(m.clientY - dy, innerHeight - r.height - MARGIN))}px`;
    };
    const stop = () => {
      removeEventListener("pointermove", move); removeEventListener("pointerup", stop);
      save(name, { left: parseFloat(el.style.left), top: parseFloat(el.style.top) });
    };
    addEventListener("pointermove", move); addEventListener("pointerup", stop);
    e.preventDefault();
  };
  const reset = () => { forget(name); place(); };

  return (
    <Paper ref={ref} id={id} className={`floatingPanel ${className}`} withBorder shadow="xl" radius="md"
      style={{ minWidth, minHeight }} data-floating-panel={name} {...rest}>
      <Group className="floatingPanelHead" justify="space-between" wrap="nowrap" gap={6} onPointerDown={drag}
        onDoubleClick={(e) => { if (!e.target.closest("button")) reset(); }}
        title="Drag to move. Drag the bottom-right corner to resize. Double-click to put it back where it starts">
        <Text id={titleId} className="dialogTitle" truncate>{title}</Text>
        <Group gap={2} wrap="nowrap">
          <ActionIcon variant="subtle" size="sm" onClick={reset} aria-label="Put this window back where it starts"
            title="Put this window back where it starts, at its first size">↺</ActionIcon>
          {onClose && <CloseButton size="sm" onClick={onClose} title={closeTitle} aria-label={closeTitle || "Close"} />}
        </Group>
      </Group>
      <div className="floatingPanelBody">{children}</div>
    </Paper>
  );
}
