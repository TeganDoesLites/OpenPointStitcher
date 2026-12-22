import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

// How React learns the page changed: notifyUI() bumps this store and components re-read globals. The listener
// attaches at bundle load, not in an effect, because the bundle runs before the main script.
// hard = synchronous re-render; soft = one bump per animation frame (canvas drags).
let version = 0;
const listeners = new Set();
let softPending = false;

function emit() {
  version += 1;
  listeners.forEach((l) => l());
}

window.addEventListener("workspace:changed", (e) => {
  if (e.detail && e.detail.soft) {
    if (softPending) return;
    softPending = true;
    requestAnimationFrame(() => {
      softPending = false;
      emit();
    });
  } else {
    emit();
  }
});

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
const getVersion = () => version;

// True once the page script has defined its globals (it sets window.workspaceReady just before boot()). Before that a
// component could read a let still in its temporal dead zone, which throws even for typeof, so components render
// defaults until this is true.
export const workspaceReady = () => window.workspaceReady === true;

export function useWorkspaceChanges() {
  useSyncExternalStore(subscribe, getVersion);
}

// useState whose setter does nothing when the value is unchanged (arrays and plain objects compare by their items).
// A per-frame poll that calls a plain setter queues a React update every frame, even when nothing changed.
const sameValue = (a, b) => {
  if (Object.is(a, b)) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  const ka = Object.keys(a), kb = Object.keys(b);
  return Array.isArray(a) === Array.isArray(b) && ka.length === kb.length && ka.every((k) => Object.is(a[k], b[k]));
};
export function useQuietState(initial) {
  const [value, setValue] = useState(initial);
  const last = useRef(value);
  const set = useCallback((next) => {
    if (sameValue(last.current, next)) return;
    last.current = next;
    setValue(next);
  }, []);
  return [value, set];
}

// Runs fn once per animation frame while mounted (restarting when deps change): how a component follows page state
// that changes without a "workspace:changed" event, such as the camera or a slider the page script moves.
export function useEveryFrame(fn, deps = []) {
  useEffect(() => {
    let raf;
    const tick = () => {
      fn();
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, deps);
}
