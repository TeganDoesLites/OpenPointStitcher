import { useEffect, useRef } from "react";
import { Button, Group, Progress, Text } from "@mantine/core";
import FloatingPanel from "./FloatingPanel.jsx";
import { useQuietState, workspaceReady } from "./bridge.js";

// The progress window: the running job's messages (the same lines as the Messages tab), a bar, and Cancel. It opens
// by itself when a job starts and closes when it ends. Hide keeps the job running; the status bar's job part brings
// it back ("workspace:showprogress"). A FloatingPanel: it does not block the workspace, and moves and resizes.
const TICK_MS = 250;
const LOG_LINES = 400;

// "registering pairs 12/40: ..." gives a share of the current step; a step with no count shows a moving bar.
function stepShare(detail) {
  const m = /(\d+)\s*\/\s*(\d+)/.exec(detail || "");
  return m && +m[2] > 0 ? Math.min(100, (100 * +m[1]) / +m[2]) : null;
}

export default function ProgressModal() {
  const [job, setJob] = useQuietState(null);
  const [log, setLog] = useQuietState("");
  const [open, setOpen] = useQuietState(false);
  const hiddenFor = useRef(null);  // the job the user hid the window for
  const logRef = useRef(null);

  useEffect(() => {
    const show = () => { hiddenFor.current = null; setOpen(true); };
    window.addEventListener("workspace:showprogress", show);
    const id = setInterval(() => {
      if (!workspaceReady()) return;
      const j = jobStatus;
      setJob(j ? { id: j.id, phase: j.phase, detail: j.detail, stalled: !!j.stalled,
        cancelOff: !!document.getElementById("bCancelJob")?.disabled } : null);
      setOpen(!!j && hiddenFor.current !== j.id);
      const out = document.getElementById("out");
      if (j && out) setLog(out.value.split("\n").slice(-LOG_LINES).join("\n"));
    }, TICK_MS);
    return () => { clearInterval(id); window.removeEventListener("workspace:showprogress", show); };
  }, []);
  // Keep the newest line in view.
  useEffect(() => { const el = logRef.current; if (el) el.scrollTop = el.scrollHeight; }, [log]);

  const share = job ? stepShare(job.detail) : null;
  if (!open || !job) return null;
  const hide = () => { hiddenFor.current = job.id; setOpen(false); };
  return (
    <FloatingPanel name="progress" id="progressWindow" title="Progress" width={760} height={420} minHeight={220}
      onClose={hide} closeTitle="Hide this window; the job keeps running" data-progress-window>
      <Text size="sm" mb={6} c={job.stalled ? "var(--warn)" : undefined}>
        {`${job.stalled ? "Stuck? " : ""}${job.phase}${job.detail ? `: ${job.detail}` : ""}`}
      </Text>
      <div className="progress-log" ref={logRef} id="progressLog">{log}</div>
      <Progress mt={10} size="md" value={share ?? 100} striped={share === null} animated={share === null}
        aria-label={share === null ? "Working" : `${Math.round(share)}% of this step`} />
      <Group justify="space-between" mt={10} wrap="wrap" gap={6}>
        <Text size="xs" c="dimmed">{share === null ? "This step has no count to show." : `${Math.round(share)}% of this step`}</Text>
        <Group gap={6}>
          <Button variant="default" size="xs" onClick={hide}
            title="Hide this window; the job keeps running. Click the job in the status bar to see it again">Hide</Button>
          <Button id="progressCancel" size="xs" variant="default" disabled={job.cancelOff}
            title="Stops the running job at once. Nothing from a stopped run is kept, and your placement is not changed."
            onClick={() => document.getElementById("bCancelJob")?.click()}>Cancel run</Button>
        </Group>
      </Group>
    </FloatingPanel>
  );
}
