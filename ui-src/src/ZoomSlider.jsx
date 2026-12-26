import { useRef } from "react";
import { ActionIcon, Group, Slider } from "@mantine/core";
import { IconMinus, IconPlus } from "@tabler/icons-react";
import { useEveryFrame, useQuietState } from "./bridge.js";

// On-screen zoom, docked on the stage. Polls the page's CAM_S_MIN/MAX: that script runs after this bundle, and
// reading them once would fall back to 2-160 for good.
const FALLBACK_MIN_S = 2, FALLBACK_MAX_S = 160;

export default function ZoomSlider() {
  const [value, setValue] = useQuietState(() => (typeof cam !== "undefined" ? cam.s : 14));
  const [range, setRange] = useQuietState([FALLBACK_MIN_S, FALLBACK_MAX_S]);
  // While a drag is in progress the poll below must not overwrite it. Reset on onChangeEnd, so it covers a drag of
  // any length.
  const draggingRef = useRef(false);

  useEveryFrame(() => {
    if (!draggingRef.current && typeof cam !== "undefined" && cam.s !== undefined) {
      setValue(cam.s);
    }
    if (typeof CAM_S_MIN !== "undefined" && typeof CAM_S_MAX !== "undefined") {
      setRange([CAM_S_MIN, CAM_S_MAX]);
    }
  });
  const [MIN_S, MAX_S] = range;

  // Zoom about the viewport middle via the shared zoomTo(); never write cam directly.
  const applyZoom = (v) => {
    if (typeof zoomTo !== "function" || typeof cv === "undefined") return;
    zoomTo(v, cv.width / 2, cv.height / 2);
  };

  const step = (by, Icon, name) => (
    <ActionIcon variant="default" size="sm" title={name} aria-label={name} data-zoomstep={by}
      onClick={() => applyZoom(Math.max(MIN_S, Math.min(MAX_S, cam.s * by)))}><Icon size={14} stroke={2} /></ActionIcon>
  );
  return (
    <Group gap={8} wrap="nowrap">
      {step(1 / 1.25, IconMinus, "Zoom out")}
      <Slider
        style={{ flex: 1 }}
        thumbLabel="Zoom"
        min={MIN_S}
        max={MAX_S}
        step={0.5}
        value={value}
        label={(v) => `${v.toFixed(0)} px/m`}
        onChange={(v) => {
          draggingRef.current = true;
          setValue(v);
          applyZoom(v);
        }}
        onChangeEnd={() => {
          draggingRef.current = false;
        }}
        size="sm"
      />
      {step(1.25, IconPlus, "Zoom in")}
    </Group>
  );
}
