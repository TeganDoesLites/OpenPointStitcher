import { Fragment, createContext, useContext, useEffect, useState } from "react";
import { ActionIcon, Box, Button, Checkbox, ColorSwatch, Group, Stack, Table, Tabs, Text, Textarea } from "@mantine/core";
import { useWorkspaceChanges, workspaceReady } from "./bridge.js";
import { AxisRows, SelectedMore, SelectedName } from "./PropsPanel.jsx";
import SettingSlider from "./SettingSlider.jsx";
import { FloorBands, ExclusionsList, LandmarksList, LabelsList, MeasurementsList } from "./SmallLists.jsx";

// The right sidebar, the bottom links table and the scan panel's Select all / Deselect all header. Same contract as
// MenuBar.jsx: the ids the page script binds at load are kept, the bundle runs before it, and anything the page
// script writes into (labels, the status textarea) has no React-managed children.

// ---- collapsible "?" explanations ------------------------------------------
// One open/closed state per group, saved in localStorage. Every note in a group is always rendered (just hidden):
// the tests read .note[data-notegroup] nodes whether or not they show.
const NoteCtx = createContext({ group: null, open: false });

// One of the right sidebar's two zones: a title bar with the zone's "?" and its hide button, and the scrolling part.
function Zone({ id, title, group, children }) {
  const key = `openpoint_note_open_${group}`;
  const [open, setOpen] = useState(() => {
    try { return localStorage.getItem(key) === "1"; } catch (e) { return false; }
  });
  const toggle = () => {
    const next = !open;
    setOpen(next);
    try { localStorage.setItem(key, next ? "1" : "0"); } catch (e) { /* private window: just do not persist */ }
  };
  return (
    <NoteCtx.Provider value={{ group, open }}>
      <div id={id} className="side-zone">
        <div className="side-zone-head">
          <h2>{title}</h2>
          <Group gap={6} wrap="nowrap">
            <ActionIcon className={`noteToggle${open ? " on" : ""}`} data-notegroup={group} variant={open ? "filled" : "default"}
              size="xs" radius="xl" title="Show/hide the explanation" onClick={toggle}>?</ActionIcon>
            <ActionIcon id={`${id}Toggle`} variant="default" size="xs" title={`Hide ${title}`} aria-label={`Hide ${title}`}>▾</ActionIcon>
          </Group>
        </div>
        <div className="side-zone-body"><div style={{ padding: "10px 12px" }}>{children}</div></div>
      </div>
    </NoteCtx.Provider>
  );
}

function Note({ children, mt, mb }) {
  const { group, open } = useContext(NoteCtx);
  return (
    <Text className="note" data-notegroup={group} hidden={!open} size="xs" c="dimmed" mt={mt} mb={mb} style={{ lineHeight: 1.5 }}>
      {children}
    </Text>
  );
}

function Labelled({ label, labId, labInitial }) {
  return (
    <Group justify="space-between" mb={2}>
      <Text size="xs">{label}</Text>
      <Text
        component="span"
        id={labId}
        size="xs"
        ff="var(--mono)"
        ref={(el) => { if (el && !el.dataset.init) { el.textContent = labInitial; el.dataset.init = "1"; } }}
      />
    </Group>
  );
}

// ---- right sidebar ----------------------------------------------------------
// Two zones, A (the selected scan, with the move and turn steps beside what they step) and B (floor height), each resizable against the other with #zoneSplit
// and each hideable with its title bar button. The page script owns their size and hidden state (applyZones).
export function RightSidebar() {
  return (
    <>
      <Zone id="zoneA" title="Selected" group="moveStep"><SelectedSections /></Zone>
      <div id="zoneSplit" role="separator" aria-orientation="horizontal" tabIndex={0}
        title="Drag to share the right panel between Selected and Floor height, or focus and use the up and down arrows. Double-click for the usual split." />
      <Zone id="zoneB" title="Floor height" group="floorHeight"><FloorHeightSection /></Zone>
    </>
  );
}

// The step sliders sit beside the values they step. They are drawn from the start, scans or not: the page script binds
// them once at load.
function SelectedSections() {
  return (
    <Box id="props">
      <SelectedName />
      <div style={{ marginTop: 10 }}>
        <Labelled label="Move step" labId="granLab" labInitial="1 cm" />
        <SettingSlider id="granularity" min={0} max={1000} defaultValue={500}
          title="How far one press of an arrow key moves the selected scans" />
      </div>
      <Note mt={4}>
        How far arrow keys / Ctrl+Up/Down move the selected scan(s) per key press.
        Logarithmic: the low end is fine millimetre nudges, the high end is a metre at a time.
      </Note>
      <AxisRows keys={["x", "y", "dz"]} />
      <div style={{ marginTop: 14 }}>
        <Labelled label="Turn step" labId="rotGranLab" labInitial={"1\u00B0"} />
        <SettingSlider id="rotGranularity" min={0} max={6} step={1} defaultValue={2}
          title="How far one key press turns the selected scans" />
      </div>
      <Note mt={4}>
        Seven fixed steps, coarse to fine: 10, 5, 1, 0.5, 0.25, 0.1, 0.05 degrees. Not continuous
        on purpose, so a turn can be repeated exactly. Drives
        Ctrl+Left/Right (yaw) and Alt+arrows (pitch/roll) on the keyboard.
      </Note>
      <AxisRows keys={["yaw"]} />
      <SelectedMore />
    </Box>
  );
}

function FloorHeightSection() {
  return (
    <>
      <Note mb={7}>
        Flat surfaces found in this scan, by height. The tool picked the lowest strong one as the
        floor. Click another if it guessed wrong.
      </Note>
      <Box id="bands"><FloorBands /></Box>
    </>
  );
}

// ---- scan panel header ------------------------------------------------------
export function SelBar() {
  return (
    <Group gap={6} px="sm" pb={6} wrap="wrap">
      <Button id="sbSelectAll" variant="default" size="compact-xs" title="Select every scan in the list (Ctrl+A)">Select all</Button>
      <Button id="sbSelectNone" variant="default" size="compact-xs" title="Clear the selection. Clicking empty space in the list does the same">Deselect all</Button>
      <Button id="sbReviewSelected" variant="default" size="compact-xs"
        title="Review and clean up the selected scans one after another (Next scan moves on)">Review selected</Button>
      <Text component="span" id="selcount" size="xs" c="dimmed" />
    </Group>
  );
}

// ---- bottom links table -------------------------------------------------------
// 'declined' (the tool looked and kept the placement, a success), 'stale' (a scan on this row moved since the
// number was measured) and 'refined' (the placement was nudged and the result failed a quality check) each get
// their own look.
const STATE_LABEL = { none: "Not run", ok: "Matched", weak: "Rejected", declined: "Kept placement", refined: "Kept, fine-tuned",
  stale: "Out of date, run again" };
const STATE_COLOR = { ok: "var(--good)", weak: "var(--warn)", declined: "var(--accent)", refined: "var(--warn)", stale: "var(--dim)" };

// The hover text is shared with the Edit menu's items of the same name.
export const UNLINK_SELECTED_TIP = "Forget every match a run made that involves a selected scan (a scan highlighted in the "
  + "scan list or the view), so the next run tries those pairs again from scratch. No scan moves. Undo brings the matches back";
export const UNLINK_ALL_TIP = "Forget every match in this table, hidden rows included, so the next run tries every pair again from scratch. "
  + "No scan moves. Undo brings the matches back";

// Shown by default: links a run is using (matched, kept placement, fine-tuned) and stale ones that want a rerun, plus
// rows unlinked in this session, so Undo and "link" stay in reach. Hidden: rejected, not linked and not run.
const IN_USE = new Set(["ok", "declined", "refined", "stale"]);
const linkInUse = (L) => (L.on && IN_USE.has(L.state)) || !!L.recent;
const SHOW_ALL_KEY = "openpoint_links_show_all";

function UnlinkButtons({ ready, showAll, setShowAll }) {
  const nSel = ready ? linkedRowsTouching(selectedScansList()).length : 0;
  const nAll = ready ? linkedRowsTouching(null).length : 0;
  const nHidden = ready ? LINKS.filter((L) => !linkInUse(L)).length : 0;
  const toggle = (e) => {
    const on = e.currentTarget.checked;
    setShowAll(on);
    try { localStorage.setItem(SHOW_ALL_KEY, on ? "1" : "0"); } catch (err) { /* private window: just do not persist */ }
  };
  return (
    <Group gap={6} px="sm" pt={6} pb={4} wrap="nowrap">
      <Checkbox id="cbLinksShowAll" size="xs" checked={showAll} onChange={toggle} mr={6}
        label={`Show all pairs (${nHidden} ${showAll ? "not in use" : "hidden"})`}
        title="Off: only the links runs are using (matched, kept placement, fine-tuned, or stale and waiting for a rerun). On: also the pairs a run rejected, unlinked pairs and pairs no run has tried. Remembered in this browser" />
      <Button id="bUnlinkSelected" variant="default" size="compact-xs" disabled={!nSel} title={UNLINK_SELECTED_TIP}
        onClick={() => unlinkSelected()}>Unlink selected{nSel ? ` (${nSel})` : ""}</Button>
      <Button id="bUnlinkAll" variant="default" size="compact-xs" disabled={!nAll} title={UNLINK_ALL_TIP}
        onClick={() => unlinkAll()}>Unlink all{nAll ? ` (${nAll})` : ""}</Button>
    </Group>
  );
}

// Four tabs. Building a link switches to Anchors, where its finish and cancel buttons are.
export function BottomPanel() {
  useWorkspaceChanges();
  const ready = workspaceReady();
  const [tab, setTab] = useState("links");
  const [showAll, setShowAll] = useState(() => {
    try { return localStorage.getItem(SHOW_ALL_KEY) === "1"; } catch (e) { return false; }
  });
  const building = ready && !!pendingAnchor;
  useEffect(() => { if (building) setTab("anchors"); }, [building]);
  const measuring = ready && tool === "measure";
  useEffect(() => { if (measuring) setTab("measurements"); }, [measuring]);
  // A menu asks for a tab by name ("workspace:showtab", detail = the tab's value).
  useEffect(() => {
    const show = (e) => setTab(e.detail);
    window.addEventListener("workspace:showtab", show);
    return () => window.removeEventListener("workspace:showtab", show);
  }, []);
  const nOf = (removals) => (ready ? exclusions.filter((e) => (e.source === "review") === removals).length : 0);
  return (
    <Tabs id="bottomTabs" value={tab} onChange={setTab} keepMounted>
      <Tabs.List px="sm">
        <Tabs.Tab value="links" title="What each run found between pairs of scans">Links from runs</Tabs.Tab>
        <Tabs.Tab value="messages" title="Everything the tool has said this session: runs, saves, exports. The newest line is also on the status bar">Messages</Tabs.Tab>
        <Tabs.Tab value="anchors" title="Boxes you drew on the same feature in two or more scans, with the Anchor tool">Anchors ({ready ? anchors.length : 0})</Tabs.Tab>
        <Tabs.Tab value="exclusions" title="Mostly right but flawed areas kept out of alignment">Exclusions ({nOf(false)})</Tabs.Tab>
        <Tabs.Tab value="removals" title="People, drift and other junk removed in review">Removed in review ({nOf(true)})</Tabs.Tab>
        <Tabs.Tab value="landmarks" title="Features you named in review; the same name in two scans links them">
          Landmarks ({ready ? new Set(landmarks.map((e) => landmarkKey(e.name))).size : 0})</Tabs.Tab>
        <Tabs.Tab value="labels" title="What you labelled points as in review: the answer key the tool's finders are scored against">
          Labels ({ready ? labels.length : 0})</Tabs.Tab>
        <Tabs.Tab value="measurements" title="Distances you measured on site, against what the layout reads">
          Measurements ({ready ? measurements.length : 0})</Tabs.Tab>
      </Tabs.List>
      <Tabs.Panel value="messages" px="sm" pb={6}>
        {/* What the last automatic align was seeded from; the page script fills and shows it (renderSeedSummary). */}
        <div id="seedSummary" className="mini" style={{ display: "none", padding: "4px 0" }}
          title="What the last automatic align was seeded from, and how the adjacency filter narrowed the pairs it attempted" />
        {/* The page script appends to this textarea's .value (appendStatus); the progress window shows its tail. */}
        <Textarea id="out" readOnly rows={6}
          styles={{ input: { fontFamily: "var(--mono)", fontSize: 13 } }} aria-label="Messages" />
      </Tabs.Panel>
      <Tabs.Panel value="links">
      <UnlinkButtons ready={ready} showAll={showAll} setShowAll={setShowAll} />
      {/* Scans the last automatic run found may be bent. Text comes from the page's describeBentScans. */}
      {ready && bentScanFlags.length > 0 && (
        <Stack id="bentScans" gap={2} px="sm" pb={4}>
          {describeBentScans(bentScanFlags).map((line, i) => (
            <Text key={i} size="xs" style={{ color: i ? "var(--warn)" : "var(--dim)" }}>{line.trim()}</Text>
          ))}
        </Stack>
      )}
      <Table verticalSpacing={3} horizontalSpacing="sm" fz="xs" >
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Pair</Table.Th><Table.Th>State</Table.Th>
            <Table.Th title="How much of the two scans lies on top of each other, from 0 to 1. Higher is better">Fit</Table.Th>
            <Table.Th title="How far apart the matching surfaces of the two scans sit, in metres. Smaller is better">Typical gap</Table.Th>
            <Table.Th title="How far the match would tilt the scan, in degrees">Tilt</Table.Th><Table.Th>Moved from where you put it</Table.Th><Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody id="links">
          {ready && !LINKS.some((L) => showAll || linkInUse(L)) && (
            <Table.Tr data-links-empty><Table.Td colSpan={7} style={{ color: "var(--dim)" }}>
              {LINKS.some((L) => L.state !== "none")
                ? "No match is in use. Tick Show all pairs to see what the last run turned down, and why."
                : "No run yet. Move the scans roughly into place, then press Run and choose Run from my alignment. What it finds between each pair of scans shows here."}
            </Table.Td></Table.Tr>
          )}
          {ready && LINKS.map((L, k) => {
            if (!showAll && !linkInUse(L)) return null;
            const c = STATE_COLOR[L.state] || "var(--dim)";
            return (
              <Fragment key={`l${k}`}>
              <Table.Tr style={{ opacity: L.on ? 1 : 0.42 }} title={L.why || undefined}>
                <Table.Td>
                  <Group gap={6} wrap="nowrap">
                    <ColorSwatch size={8} color={L.on ? c : "#39414d"} />
                    <span>{S[L.a].name} &rarr; {S[L.b].name}</span>
                  </Group>
                </Table.Td>
                <Table.Td style={{ color: L.on ? c : "var(--dim)" }}>{L.on ? (STATE_LABEL[L.state] || L.state) : "Not linked"}</Table.Td>
                <Table.Td className="numeric">{L.fit ?? "-"}</Table.Td>
                <Table.Td className="numeric">{L.rmse != null ? `${L.rmse} m` : "-"}</Table.Td>
                <Table.Td className="numeric">{L.tilt ?? "-"}</Table.Td>
                <Table.Td className="numeric">{L.moved ?? "-"}</Table.Td>
                <Table.Td>
                  <Button size="compact-xs" variant="default" data-link={k} onClick={() => toggleLink(k)}
                    title={L.on ? "Forget this match so the next run tries the pair again. No scan moves. Undo brings it back"
                      : "Draw this pair's line again. It holds no result until a run fills it in"}>
                    {L.on ? "Unlink" : "Link"}
                  </Button>
                </Table.Td>
              </Table.Tr>
              {/* What happened to this pair, in plain words. */}
              {L.on && L.why && (
                <Table.Tr className="linkWhy" style={{ opacity: 0.85 }}>
                  <Table.Td colSpan={7} style={{ paddingTop: 0, color: "var(--dim)", whiteSpace: "normal" }}>
                    {L.why}
                  </Table.Td>
                </Table.Tr>
              )}
              </Fragment>
            );
          })}
        </Table.Tbody>
      </Table>
      </Tabs.Panel>
      <Tabs.Panel value="anchors">
        <Group justify="space-between" px="sm" pt={6} pb={4} wrap="nowrap">
          <Text size="xs" c="dimmed">{ready && !anchors.length && !pendingAnchor
            ? "No anchors yet. Pick Anchor region on the toolbar, click two scans in the list, then drag a box on the same feature in each."
            : "Two boxes on the same feature in two scans, drawn with the Anchor region tool."}</Text>
          {/* No `disabled`: the vanilla script owns it (job running / as-imported). */}
          <Button id="bClearLinks" variant="default" size="compact-xs" style={{ flexShrink: 0 }}
            title="Remove every anchor you drew. Undo brings them back">Clear all anchors</Button>
        </Group>
        <Table verticalSpacing={3} horizontalSpacing="sm" fz="xs">
        <Table.Tbody id="anchorsList">
          {ready && anchors.map((a, i) => (
            <Table.Tr key={`a${i}`}>
              <Table.Td>
                <Group gap={6} wrap="nowrap">
                  <ColorSwatch size={8} color="var(--ink)" />
                  <span>Anchor {i + 1}{a.label ? ` (${a.label})` : ""}: {a.members.map((m) => m.scan).join(" + ")}</span>
                </Group>
              </Table.Td>
              <Table.Td >Drawn by you</Table.Td>
              <Table.Td>-</Table.Td><Table.Td>-</Table.Td><Table.Td>-</Table.Td><Table.Td>-</Table.Td>
              <Table.Td>
                <Group gap={4} wrap="nowrap">
                  {a.members.map((m, k) => (
                    <Button key={k} size="compact-xs" variant="default" data-redraw={`${i}:${k}`}
                      title={`Redraw ${m.scan}'s end of this anchor: drag a new box over the right place; the rest of the anchor is kept`}
                      onClick={() => redrawAnchorMember(i, k)}>Redraw {k + 1}</Button>
                  ))}
                  <Button size="compact-xs" variant="default" data-delanchor={i} onClick={() => dropAnchor(i)}>Drop</Button>
                </Group>
              </Table.Td>
            </Table.Tr>
          ))}
          {ready && pendingAnchor && (
            <Table.Tr key="pending" style={{ opacity: 0.65 }}>
              <Table.Td colSpan={5}>
                Building anchor: {pendingAnchor.members.map((m) => m.scan).join(" + ") || "(drag a box on the selected scan)"}
              </Table.Td>
              <Table.Td colSpan={2}>
                <Group gap={4} wrap="nowrap">
                  <Button id="bFinishAnchor" size="compact-xs" variant="default" disabled={pendingAnchor.members.length < 2} onClick={() => finishPendingAnchor()}>Finish</Button>
                  <Button id="bCancelAnchor" size="compact-xs" variant="default" onClick={() => cancelPendingAnchor()}>Cancel</Button>
                </Group>
              </Table.Td>
            </Table.Tr>
          )}
        </Table.Tbody>
      </Table>
      </Tabs.Panel>
      <Tabs.Panel value="exclusions" px="sm" pt={6}>
        <Text size="xs" c="dimmed" mb={6}>
          Mostly right but flawed areas (say a wall that scanned as a thick band instead of a thin line), drawn with the
          Exclude region tool. Left out of alignment; kept in the export unless Settings, Exporting says otherwise.
          Restoring one never touches the scan file.
        </Text>
        <Box id="exclusionsList"><ExclusionsList /></Box>
      </Tabs.Panel>
      <Tabs.Panel value="removals" px="sm" pt={6}>
        <Text size="xs" c="dimmed" mb={6}>
          People, drift and other junk you removed in the review view. Left out of alignment and the export.
          Restoring puts the points back; the scan file is never touched.
        </Text>
        <Box id="removalsList"><ExclusionsList removals /></Box>
      </Tabs.Panel>
      <Tabs.Panel value="landmarks" px="sm" pt={6}>
        <Text size="xs" c="dimmed" mb={6}>
          Features you named in review (select the points, then the Labels step, "Name selected"). The same name in
          two or more scans links those scans on it, in every run that uses anchors.
        </Text>
        <Box id="landmarksList"><LandmarksList /></Box>
      </Tabs.Panel>
      <Tabs.Panel value="labels" px="sm" pt={6}>
        <Text size="xs" c="dimmed" mb={6}>
          What you said points really are (review: select, then the Labels step, "Label selected"). They change nothing about
          alignment or export; they are the answer key the tool's wall, door, window and furniture finding is scored on.
        </Text>
        <Box id="labelsList"><LabelsList /></Box>
      </Tabs.Panel>
      <Tabs.Panel value="measurements" px="sm" pt={6}>
        <Text size="xs" c="dimmed" mb={6}>
          Distances you measured at the venue. With the Measure tool, in the Plan view, click a wall, then the wall at the
          other end of the run, and type what the tape or laser read. Each row is what the layout reads between the
          venue's walls right now (several scans' copies of one wall joined into one), so it updates as scans move.
        </Text>
        <Box id="measurementsList"><MeasurementsList /></Box>
      </Tabs.Panel>
    </Tabs>
  );
}
