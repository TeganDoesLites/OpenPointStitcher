import { useEffect, useRef } from "react";
import { Button, Dialog, Group, Progress, Text } from "@mantine/core";
import { useQuietState, workspaceReady } from "./bridge.js";

// The progress window: the running job's messages (the same lines as Messages in the right panel), a bar, and
// Cancel. It opens by itself when a job starts and closes when it ends. Hide keeps the job running; the status bar's
// job part brings the window back ("workspace:showprogress"). A Dialog, not a Modal: it does not block the workspace.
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
  return (
    <Dialog id="progressWindow" opened={open && !!job} withCloseButton
      onClose={() => { hiddenFor.current = job?.id ?? null; setOpen(false); }}
      position={{ bottom: 200, right: 270 }} size={520} radius="md" shadow="xl" withBorder
      transitionProps={{ duration: 0 }} data-progress-window>
      <Text className="dialogTitle" mb={8}>Progress</Text>
      <Text size="sm" mb={6} c={job?.stalled ? "var(--warn)" : undefined}>
        {job ? `${job.stalled ? "Stuck? " : ""}${job.phase}${job.detail ? `: ${job.detail}` : ""}` : ""}
      </Text>
      <div className="progress-log" ref={logRef} id="progressLog">{log}</div>
      <Progress mt={10} size="md" value={share ?? 100} striped={share === null} animated={share === null}
        aria-label={share === null ? "Working" : `${Math.round(share)}% of this step`} />
      <Group justify="space-between" mt={10}>
        <Text size="xs" c="dimmed">{share === null ? "This step has no count to show." : `${Math.round(share)}% of this step`}</Text>
        <Group gap={6}>
          <Button variant="default" size="xs" onClick={() => { hiddenFor.current = job?.id ?? null; setOpen(false); }}
            title="Hide this window; the job keeps running. Click the job in the status bar to see it again">Hide</Button>
          <Button id="progressCancel" size="xs" color="red" disabled={!job || job.cancelOff}
            title="Stops the running job at once. Nothing from a stopped run is kept, and your placement is not changed."
            onClick={() => document.getElementById("bCancelJob")?.click()}>Cancel run</Button>
        </Group>
      </Group>
    </Dialog>
  );
}
