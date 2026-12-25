import { Button, Checkbox, Group, Paper, Text, Title } from "@mantine/core";
import { useUI } from "./bridge.js";
import SettingSlider from "./SettingSlider.jsx";
import FloatingPanel from "./FloatingPanel.jsx";

// The workspace's own small windows (suggested tilt, line up floors, backups, before the first run) and the
// held-back move panel. The page script shows and hides each window by its outer element's display and fills the
// parts with no React children (the *Body ids); the buttons are bound by id at load. Lists the page hands over
// (backups, the held-back move) come through window.opsUI.

const hidden = { display: "none" };

function Window({ id, title, width = 440, children, buttons }) {
  return (
    <div id={id} className="startOverlay" style={hidden}>
      <Paper className="startOverlayBox" style={{ width }} withBorder shadow="xl">
        <Title order={2} className="dialogTitle">{title}</Title>
        {children}
        <Group gap={8} mt="md">{buttons}</Group>
      </Paper>
    </div>
  );
}
const Body = ({ id }) => <div id={id} className="note dialogBody" />;
const Ghost = (props) => <Button variant="default" size="xs" {...props} />;
const Main = (props) => <Button size="xs" {...props} />;

// Backups: the page hands over its list; it binds each row's Pin and Restore by data attribute after set().
function BackupsList() {
  const list = useUI("backups");
  if (list === undefined) return <div className="gateEmpty">loading…</div>;
  if (typeof list === "string") return <div className="gateEmpty">{list}</div>;
  if (!list.length) return <div className="gateEmpty">No backups yet - one is made every time something saves over an earlier save.</div>;
  return list.map((b) => (
    <div key={b.id} className="modalRow" data-backup={b.id}>
      <div className="pinfo">
        <div className="pname">{b.when}{b.pinned ? " · pinned" : ""}</div>
        <div className="pmeta">{(b.size / 1024).toFixed(1)} KB</div>
      </div>
      <Ghost data-pin={b.id} data-pinned={b.pinned ? 1 : 0}
        title={b.pinned ? "Unpin: tidying may remove it again" : "Keep this one: tidying never removes a pinned version"}>
        {b.pinned ? "Unpin" : "Pin"}</Ghost>
      <Ghost data-restore={b.id}>Restore</Ghost>
    </div>
  ));
}

// Scans to clean: the page hands over {rows, picked} (openReviewPicker) and reads picked back when Start is pressed.
function ReviewPickList() {
  const { rows, picked } = useUI("reviewPick") || { rows: [], picked: [] };
  const pick = (ids) => window.opsUI.set("reviewPick", { rows, picked: ids });
  const pickWhere = (test) => pick(rows.filter((r) => r.ready && test(r)).map((r) => r.i));
  return (
    <>
      <Group gap={6} mb={8}>
        <Ghost data-pick="all" onClick={() => pickWhere(() => true)}>All</Ghost>
        <Ghost data-pick="todo" onClick={() => pickWhere((r) => !r.reviewed)}>Not reviewed yet</Ghost>
        <Ghost data-pick="done" onClick={() => pickWhere((r) => r.reviewed)}>Already reviewed</Ghost>
        <Ghost data-pick="none" onClick={() => pick([])}>None</Ghost>
        <Text component="span" size="xs" c="dimmed" id="reviewPickCount">{picked.length} of {rows.length} picked</Text>
      </Group>
      {rows.map((r) => (
        <Checkbox key={r.i} size="xs" mb={6} data-pickscan={r.i} disabled={!r.ready} checked={picked.includes(r.i)}
          onChange={(e) => pick(e.currentTarget.checked ? [...picked, r.i] : picked.filter((k) => k !== r.i))}
          label={<>{r.name}<Text component="span" size="xs" c="dimmed">
            {r.layer ? ` · ${r.layer}` : ""}{r.ready ? (r.reviewed ? " · ✓ reviewed" : "") : " · preview not ready"}</Text></>} />
      ))}
    </>
  );
}
function ReviewPickGo() {
  const { picked } = useUI("reviewPick") || { picked: [] };
  return <Main id="reviewPickGo" disabled={!picked.length}>
    {picked.length > 1 ? `Clean these ${picked.length} scans` : "Clean this scan"}</Main>;
}

export function Dialogs() {
  return (
    <>
      <Window id="tiltModal" title="Suggested tilt and height" width={640}
        buttons={<><Main id="tiltApply">Apply suggestion</Main><Ghost id="tiltCancel">Cancel</Ghost></>}>
        <Body id="tiltModalBody" />
      </Window>
      <Window id="layerModal" title="Line up floors" width={700}
        buttons={<>
          <Main id="layerApply">Apply</Main>
          <Ghost id="layerPreviewBtn" title="Shows the move on the views, with a bar to apply it or put it back">Preview</Ghost>
          <Ghost id="layerCancel">Cancel</Ghost>
        </>}>
        <Body id="layerModalBody" />
      </Window>
      <Window id="backupsModal" title="Restore a backup" width={620}
        buttons={<>
          <Ghost id="backupsTidy" title="Shows what would be removed first; nothing goes until you confirm">Tidy up…</Ghost>
          <Main id="backupsTidyConfirm" style={hidden}>Remove them</Main>
          <Ghost id="backupsCancel">Close</Ghost>
        </>}>
        <Text className="note" mb={10}>Every save keeps a timestamped copy of whatever it overwrote. Restoring one is
          itself a save, so if it turns out to be the wrong one, it can be undone the same way: pick the backup made
          just before it.</Text>
        <div id="backupsList"><BackupsList /></div>
        <div id="backupsTidyPreview" className="note" style={{ display: "none", marginTop: 10 }}></div>
      </Window>
      <Window id="reviewPickModal" title="Choose scans to clean" width={520}
        buttons={<><ReviewPickGo /><Ghost id="reviewPickCancel">Cancel</Ghost></>}>
        <Text className="note" mb={10}>Tick as many as you like, including scans you have already reviewed. They open
          one after another, and nothing you removed before is lost.</Text>
        <ReviewPickList />
      </Window>
      <Window id="reviewNudgeModal" title="Before the first run" width={520}
        buttons={<>
          <Main id="reviewNudgeReview">Review scans first</Main>
          <Ghost id="reviewNudgeRun">Run anyway</Ghost>
          <Ghost id="reviewNudgeNever">Don't ask again for this project</Ghost>
        </>}>
        <Body id="reviewNudgeBody" />
      </Window>
      <HeldBackPanel />
    </>
  );
}

// The held-back move panel. The page hands over what to say ({title, about, lines}) and binds the buttons by id after
// set(); hbTLabel, hbFits and hbAdvice it fills itself. It opens at the top right, over the Selected panel, so the
// scans being compared, the scan list and the slice bars stay in view; it moves and resizes like the progress window.
function HeldBackPanel() {
  const hb = useUI("heldBack");
  if (!hb) return null;
  const B = (props) => <Button variant="default" size="compact-sm" fw={400} {...props} />;
  const dim = { color: "var(--dim)", fontSize: 12 };
  return (
    <FloatingPanel name="heldBack" id="hbPanel" titleId="hbTitle" title={hb.title} width={sideWidth} minHeight={160} start={topRight}
      onClose={() => document.getElementById("hbClose")?.click()} closeTitle="Close (Esc)">
      <div>{hb.about}</div>
      <div style={{ marginTop: 6 }}>
        {hb.lines.length ? hb.lines.map((l, i) => <div key={i} style={{ color: l.color }}>{l.text}</div>)
          : <div>no fit changes recorded</div>}
      </div>
      <div style={{ ...dim, marginTop: 4 }}>Fits as measured when the run finished.</div>
      <div className="hbRow"><span>A</span>
        <div style={{ flex: 1 }}><SettingSlider id="hbT" min={0} max={1000} defaultValue={0}
          title="Slide the scan between A (kept) and B (suggested)" /></div><span>B</span></div>
      <div id="hbTLabel" style={{ ...dim, textAlign: "center" }}></div>
      <div className="hbRow">
        <B id="hbA" title="Where it is now (kept)">A</B>
        <B id="hbHalf" title="Halfway between A and B">50/50</B>
        <B id="hbBest" title="The pose between A and B that fits the neighbours best, trusting crisp surfaces more than thick, fuzzy ones">Best blend</B>
        <B id="hbB" title="Where the run wanted it">B</B>
        <Checkbox id="hbFlip" size="xs" label="flip A/B every second" />
      </div>
      <div style={{ fontSize: 12, marginTop: 6 }}>Fit at this pose, now:</div>
      <div id="hbFits" style={{ fontSize: 12 }}></div>
      <div id="hbAdvice" style={{ display: "none", marginTop: 6, padding: "6px 8px", border: "1px solid var(--bad)", borderRadius: 5, fontSize: 12 }}></div>
      <div className="hbRow">
        <B id="hbAccept" variant="filled" title="Move the scan to this pose. Undo brings it back">Accept this</B>
        <B id="hbKeep" title="Leave it at A">Keep A</B>
        <B id="hbSame" title="Neither looks better. Leaves it at A">No difference</B>
        <B id="hbPrev" aria-label="Previous held-back move">◀</B>
        <B id="hbNext" aria-label="Next held-back move">▶</B>
        <B id="hbClose">Close</B>
      </div>
      <div style={{ ...dim, marginTop: 6 }} title="Green outline: the scan it fits better at B; red: the one it fits worse. Green fit rows are better than at A, red ones worse.">
        Keys: A / B or Space to flip, Esc to close.</div>
    </FloatingPanel>
  );
}
// Over the right panel, as wide as it, so it clears the view and its slice bars (unless that panel is shut).
const sideWidth = () => Math.max(260, (document.getElementById("right")?.offsetWidth || 0) - 8);
const topRight = (w) => ({ left: innerWidth - w - 8, top: (document.getElementById("topbar")?.offsetHeight || 44) + 8 });
