import { useEffect, useState } from "react";
import { Button, Group, Stack, Table, Text, UnstyledButton } from "@mantine/core";
import { useWorkspaceChanges, workspaceReady } from "./bridge.js";
import { HelpLink, openHelpAt } from "./MenuControls.jsx";

// The small dynamic lists in the right sidebar.

// "Floor height": the heights where the selected scan has the most flat points (floor, seats, stage lip, ceiling).
// Its "floor" and "ceiling" buttons set the same marks as the review view, which height settle uses.
export function FloorBands() {
  useWorkspaceChanges();
  if (!workspaceReady() || !S.length || !S[sel]) return null;
  const s = S[sel];
  const max = Math.max(...s.bands.map((b) => b.n), 1);
  const near = (h, v) => v !== null && v !== undefined && Math.abs(h - v) < 0.03;
  return (
    <Stack gap={2}>
      {[...s.bands].sort((a, b) => b.h - a.h).map((b, k) => {
        const isFloor = near(b.h, floorOf(s)), isCeil = near(b.h, ceilingOf(s));
        return (
          <Group key={k} gap={4} wrap="nowrap" data-b={k}>
            <div className={`band ${isFloor || isCeil ? "pick" : ""}`} style={{ flex: 1, minWidth: 0 }}>
              <div className="bfill" style={{ width: `${((b.n / max) * 100).toFixed(0)}%` }} />
              <div className="blab">{b.h.toFixed(2)} m</div>
            </div>
            <UnstyledButton className="bandset" data-set="floor" aria-pressed={isFloor} title="This height is the floor"
                            onClick={() => setMark(s, "floor_h_m", b.h)}>Floor</UnstyledButton>
            <UnstyledButton className="bandset" data-set="ceiling" aria-pressed={isCeil} title="This height is the ceiling"
                            onClick={() => setMark(s, "ceiling_h_m", b.h)}>Ceiling</UnstyledButton>
          </Group>
        );
      })}
    </Stack>
  );
}

// Named landmarks grouped by name: which scans carry each and whether it links them.
export function LandmarksList() {
  useWorkspaceChanges();
  if (!workspaceReady()) return null;
  if (!landmarks.length) return <Text size="xs" c="dimmed" py={4}>No landmarks yet. In Review, select a window, door or column, open the Labels step and press Name selected. The same name in two scans links them.</Text>;
  const groups = new Map();
  for (const e of landmarks) {
    const k = landmarkKey(e.name);
    if (!groups.has(k)) groups.set(k, { name: e.name, kind: e.kind, marks: [] });
    groups.get(k).marks.push(e);
  }
  return (
    <Stack gap={4}>
      {[...groups.values()].map((g) => {
        const scans = [...new Set(g.marks.map((e) => e.scan))];
        return (
          <Group key={g.name} className="projectRow" justify="space-between" wrap="nowrap" gap={8} data-landmark={g.name}>
            <div style={{ minWidth: 0, flex: 1 }}>
              <Text size="xs" fw={600} c="var(--good)">{g.name} ({g.kind})</Text>
              <Text size="xs" c="dimmed">
                {scans.length > 1 ? `Links ${scans.length} scans: ` : "In one scan only, name it in another to link them: "}
                {scans.map(shownScan).join(", ")}
              </Text>
            </div>
            <Group gap={4} wrap="nowrap" style={{ flexShrink: 0 }}>
              {g.marks.map((e) => (
                <Button key={e.id} size="compact-xs" variant="default" data-droplandmark={e.id}
                  title={`Take this name off ${shownScan(e.scan)}. Undo puts it back`}
                  onClick={() => removeLandmark(e.id)}>Drop from {shownScan(e.scan)}</Button>
              ))}
            </Group>
          </Group>
        );
      })}
    </Stack>
  );
}

// Labels, the answer key the wall finders are scored against.
export function LabelsList() {
  useWorkspaceChanges();
  if (!workspaceReady()) return null;
  if (!labels.length) return <Text size="xs" c="dimmed" py={4}>No labels yet, and you do not need any to align or export. In Review, select points, open the Labels step and press Label selected.</Text>;
  const nameOf = (cls) => (LABEL_CLASSES.find((c) => c[0] === cls) || [cls, cls, [200, 200, 200]]);
  return (
    <Stack gap={4}>
      {[...labels].sort((x, y) => (x.source === "suggestion") - (y.source === "suggestion")).map((e) => {
        const [, name, c] = nameOf(e.cls);
        const suggested = e.source === "suggestion";
        return (
          <Group key={e.id} className="projectRow" justify="space-between" wrap="nowrap" gap={8} data-label-row={e.cls}
            data-suggested={suggested ? "1" : undefined}>
            <Text size="xs" style={{ flex: 1, minWidth: 0 }}>
              {suggested && <span style={{ fontStyle: "italic" }}>Suggested: </span>}
              <span className="sw" style={{ display: "inline-block", marginRight: 6, background: `rgb(${c})` }} />
              <span style={{ fontWeight: 600 }}>{name}</span>
              {` in ${shownScan(e.scan)}, ${e.n_points.toLocaleString()} preview points`}
              {suggested && e.confidence != null && `, ${Math.round(e.confidence * 100)}% sure`}
            </Text>
            {suggested && (
              <Button size="compact-xs" variant="default" data-keeplabel={e.id}
                title="Right: make it an ordinary label, which training then uses" onClick={() => keepLabel(e.id)}>Keep</Button>
            )}
            <Button size="compact-xs" variant="default" data-droplabel={e.id} title="Take this label off. Undo puts it back"
              onClick={() => removeLabel(e.id)}>Drop</Button>
          </Group>
        );
      })}
    </Stack>
  );
}

// Distances measured on site against what the layout reads now.
const mm = (m) => `${m >= 0 ? "+" : ""}${(m * 1000).toFixed(0)} mm`;
const inch = (m) => `${m >= 0 ? "+" : ""}${(m / 0.0254).toFixed(2)}"`;
function typical(rows) {
  const v = rows.map((r) => Math.abs(r.diff_m)).sort((a, b) => a - b);
  return v.length ? v[Math.floor((v.length - 1) / 2)] : null;
}
// "check accuracy": the layout against the tape as it stands, and with each measurement left out of the settle in turn.
const median = (s) => (s ? `${(s.median_m * 1000).toFixed(1)} mm` : "n/a");
function accuracyLine(a) {
  if (!a.diff) return "No measurement between two scans to check";
  const within = (s) => `${s.within} of ${s.n} within ¼ in`;
  const loo = a.loo ? `left out of the settle: median ${median(a.loo)}, 90% within ${(a.loo.p90_m * 1000).toFixed(1)} mm, ${within(a.loo)}`
    : "needs at least two measurements between scans to leave one out";
  return `As placed: median ${median(a.diff)}, ${within(a.diff)};  ${loo}`;
}
export function MeasurementsList() {
  useWorkspaceChanges();
  const [accuracy, setAccuracy] = useState(null);
  // A shown accuracy line is worked out again once a measurement changes (after an edit is kept, not while dragging).
  const sig = workspaceReady() ? measurementsSig() : "";
  const editing = workspaceReady() && !!measureEdit;
  useEffect(() => {
    if (accuracy && accuracy.sig !== sig && !editing) setAccuracy({ sig, a: accuracyReport() });
  }, [sig, editing]);
  if (!workspaceReady()) return null;
  if (!measurements.length) return <Text size="xs" c="dimmed" py={4}>No measurements yet. Pick Measure on the toolbar in the Plan view, click a wall, then the wall at the other end, and type what the tape read.</Text>;
  // Both ends pinned to one scan: saved before the two-scan rule. Kept, but it checks only that scan, not how the
  // scans were put together, and settling leaves it out.
  const rows = measurements.map((m) => ({ m, r: measureReading(m), one: m.a.scan === m.b.scan }));
  const ok = rows.filter(({ r }) => !r.gone && !r.sameWall);
  const groups = [["Across scans", ok.filter((x) => !x.one).map((x) => x.r)], ["One scan", ok.filter((x) => x.one).map((x) => x.r)]];
  return (
    <Stack gap={4}>
      <Group gap={8} wrap="nowrap">
        <Button size="compact-xs" variant="default" data-settle-measurements onClick={() => settleToMeasurements()}
          title="Move scans (turn and x, y) so these measurements read as taped, keeping each wall's copies from different scans together. The reference scan and locked scans stay still. Undo puts them back; the workspace saves it a few seconds later, as after any move">
          Settle to measurements</Button>
        <HelpLink anchor="settle" onHelp={openHelpAt} />
        {settleStale() && <Text size="xs" c="var(--dim)" data-settle-stale
          title="A measurement changed since the last settle, so the scans are settled to the old figures">
          Out of date: settle again</Text>}
      </Group>
      <Group gap={8} wrap="nowrap">
        <Button size="compact-xs" variant="default" data-check-accuracy onClick={() => setAccuracy({ sig, a: accuracyReport() })}
          title="How close the layout is to your tape measurements, judged fairly: each measurement is also read after settling to all the others, so one the settle fitted cannot mark its own work. Moves nothing.">
          Check accuracy
        </Button>
        <HelpLink anchor="checkAccuracy" onHelp={openHelpAt} />
        {accuracy && <Text size="xs" c="dimmed" data-accuracy-summary>{accuracyLine(accuracy.a)}</Text>}
      </Group>
      <Text size="xs" c="dimmed" data-measure-summary>
        {groups.filter(([, g]) => g.length).map(([name, g]) =>
          `${name}: ${g.length}, typically ${(typical(g) * 1000).toFixed(0)} mm off`).join(";  ")}
      </Text>
      <Table verticalSpacing={3} horizontalSpacing="sm" fz="xs">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>#</Table.Th><Table.Th>Between</Table.Th><Table.Th>On site</Table.Th><Table.Th>Layout</Table.Th>
            <Table.Th>Difference</Table.Th><Table.Th>Pinned to</Table.Th><Table.Th>Note</Table.Th><Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map(({ m, r, one }, i) => (
            <Table.Tr key={m.id} data-measure-row={i} data-measure-editing={editing && measureEdit.id === m.id ? "1" : undefined}
              style={editing && measureEdit.id === m.id ? { outline: "1px solid #4dd0e1" } : undefined}>
              <Table.Td>M{i + 1}</Table.Td>
              <Table.Td title="The scans that saw each wall">
                {r.gone ? `${shownScan(m.a.scan)} to ${shownScan(m.b.scan)}`
                  : `${r.scansA.map(shownScan).join(" + ")}  to  ${r.scansB.map(shownScan).join(" + ")}`}
              </Table.Td>
              <Table.Td className="numeric" title={`Typed as ${m.entered}`}>{m.site_m.toFixed(3)} m ({feetInches(m.site_m)})</Table.Td>
              {r.gone ? (
                <Table.Td colSpan={3} style={{ color: "var(--warn)" }}>
                  A wall it was pinned to is gone (deleted in review, or its scan was removed)
                </Table.Td>
              ) : r.sameWall ? (
                <Table.Td colSpan={3} style={{ color: "var(--warn)" }}>Both ends are now on one joined wall</Table.Td>
              ) : (
                <>
                  <Table.Td className="numeric">{r.layout_m.toFixed(3)} m</Table.Td>
                  <Table.Td className="numeric" data-measure-diff title={r.parallel ? "" : `the two walls are ${r.angle.toFixed(1)} degrees apart, so the distance depends on where along the wall you clicked`}
                    style={{ color: r.parallel ? undefined : "var(--warn)" }}>
                    {mm(r.diff_m)} ({inch(r.diff_m)}, {((r.diff_m / m.site_m) * 100).toFixed(1)}%){r.parallel ? "" : ` walls ${r.angle.toFixed(0)}° apart`}
                  </Table.Td>
                  <Table.Td>
                    {one ? <span data-measure-one-scan="1" style={{ color: "var(--warn)" }}
                      title="Both ends are on walls of one scan, so this checks only that scan, not how the scans were put together. Settle leaves it out. Measure it again between walls of two scans">
                      One scan: doesn't check placement</span> : `${shownScan(m.a.scan)} and ${shownScan(m.b.scan)}`}
                    {r.crossLayer && <span data-measure-cross-layer="1"
                      title="The two walls are in different layers (floors). That is fine when you meant it, such as a stair landing to the floor below; settle then pulls the two layers together">
                      , across layers</span>}
                    {r.facesAway && <span title="A clicked wall was seen from the room behind it: a tape across the room meets its other face, a wall's thickness away"
                      data-faces-away="1">, a wall seen from behind</span>}
                    {r.copiesDisagree && <span data-copies-disagree="1" style={{ color: "var(--warn)" }}
                      title={`Read on the two copies you clicked. The scans' copies of a joined wall sit ${(r.spread_m * 1000).toFixed(0)} mm apart, so read on the joined walls this would be ${r.joined_m.toFixed(3)} m`}>
                      , copies disagree by {(r.spread_m * 1000).toFixed(0)} mm</span>}</Table.Td>
                </>
              )}
              <Table.Td>{m.note}</Table.Td>
              <Table.Td style={{ whiteSpace: "nowrap" }}>
                <Button size="compact-xs" variant="default" data-editmeasure={m.id} mr={4}
                  title="Fix this measurement: drag either end to another spot or wall in the Plan view, pick which scan each end is pinned to, or change the distance. Enter keeps it, Esc puts it back"
                  onClick={() => startMeasureEdit(m.id)}>Edit</Button>
                <Button size="compact-xs" variant="default" data-dropmeasure={m.id} title="Take this measurement off. Undo puts it back"
                  onClick={() => removeMeasurement(m.id)}>Drop</Button>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  );
}

// One kind each: exclude regions (out of alignment, kept in the export by default) or, with removals, points removed
// in review (out of everything). Restore goes through removeExclusion() and pushUndo().
export function ExclusionsList({ removals = false }) {
  useWorkspaceChanges();
  if (!workspaceReady()) return null;
  const rows = exclusions.map((e, i) => [e, i]).filter(([e]) => (e.source === "review") === removals);
  if (!rows.length) {
    return <Text size="xs" c="dimmed" py={4}>
      {removals ? "Nothing removed yet. Right-click a scan and choose Review to take out people, reflections and stray points."
        : "No exclusions yet. Pick Exclude region on the toolbar, click a scan in the list, then drag a box over the part to leave out."}</Text>;
  }
  return (
    <Stack gap={4}>
      {rows.map(([e, i]) => (
        <Group key={e.id} className="projectRow" justify="space-between" wrap="nowrap" gap={8}>
          <div style={{ minWidth: 0, flex: 1 }}>
            <Text size="xs" fw={600} c="var(--bad)">{e.scan}</Text>
            <Text size="xs" c="dimmed">
              {removals
                ? `${e.n_points.toLocaleString()} preview pt(s) removed`
                : `${e.n_points.toLocaleString()} pt(s), ${e.extent.map((v) => v.toFixed(2)).join(" x ")} m`}
            </Text>
          </div>
          <Button
            size="compact-xs"
            variant="default"
            style={{ flexShrink: 0 }}
            data-restore={i}
            title={removals ? "Put these points back" : "Use this region for alignment again"}
            onClick={() => { pushUndo(); removeExclusion(e.id); }}
          >
            Restore
          </Button>
        </Group>
      ))}
    </Stack>
  );
}
