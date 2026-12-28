import { useRef } from "react";
import { Slider } from "@mantine/core";
import { useEveryFrame, useQuietState } from "./bridge.js";

// Mantine face for a hidden native <input type=range> that stays the source of truth; drags fire a real input event.
// The page script writes the label into an empty span rendered here: do not give it children.
// mirrors: the id of another SettingSlider's input, for a second slider on the same setting.
export default function SettingSlider({ id, mirrors, min, max, step = 1, defaultValue, title }) {
  const inputRef = useRef(null);
  const [v, setV] = useQuietState(defaultValue);
  const [disabled, setDisabled] = useQuietState(false);

  const input = () => (mirrors ? document.getElementById(mirrors) : inputRef.current);

  useEveryFrame(() => {
    const el = input();
    if (el) {
      const n = Number(el.value);
      setV(n);
      setDisabled(el.disabled);
    }
  });

  return (
    <>
      {!mirrors && <input ref={inputRef} type="range" id={id} min={min} max={max} step={step} defaultValue={defaultValue} hidden />}
      <Slider
        min={min}
        max={max}
        step={step}
        value={v}
        size="xs"
        label={null}
        disabled={disabled}
        title={title}
        id={mirrors && id}
        onChange={(n) => {
          const el = input();
          el.value = String(n);
          el.dispatchEvent(new Event("input", { bubbles: true }));
          setV(n);
        }}
      />
    </>
  );
}
