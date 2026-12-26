import { Button, NativeSelect, Stack, Text } from "@mantine/core";
import { IconPlayerPlay } from "@tabler/icons-react";
import { MenuModal } from "./MenuControls.jsx";
import { useWorkspaceChanges, workspaceReady } from "./bridge.js";

// The top bar's Run and Export open these to pick the kind of run. Choosing one sets the hidden #runKind and presses the
// hidden #bRun, so the page script's run code and disabled state are unchanged. keepMounted: the page script binds
// #runKind and #bRun once, at load.
const USUAL =
  ["align_auto_seeded", "Run from my alignment",
    "Starts from where you put each scan and fine-tunes from there. The usual choice."];
const OTHER_WAYS = [
  ["align_auto_seeded_anchors", "Run from my alignment, using my anchors too",
    "The same, and the anchors you drew must line up as well."],
  ["align", "Align from my anchors only",
    "Moves scans so the anchors you drew line up. Nothing else is used."],
  ["align_auto", "Automatic align",
    "Ignores where you put the scans and solves from their own walls, floors and corners. The slowest."],
  ["tilt", "Suggest tilt and height",
    "Matches floors and ceilings between scans and suggests small tilt and height fixes for you to accept or not."],
];
const CHECKS = [
  ["wall_report", "Check wall thickness (inches)",
    "Measures how thick each wall reads where several scans saw it."],
  ["revert", "Put everything back where I placed it",
    "Every scan returns to your own placement, undoing what runs moved."],
];
const EXPORTS = [
  ["export", "Export merged points (.pts)",
    "Writes every placed scan into one point file, full resolution and full colour."],
  ["plan_dxf", "Export plan view (DXF)",
    "Cuts the placed scans at full resolution and draws the outlines as a DXF in metres, with doors, windows and walls seen from one side marked."],
  ["surfaces_3d", "Export floors, ceilings and walls in 3D (DXF)",
    "Every floor, ceiling piece (flat, lowered or sloped) and wall as a 3D plane in metres, drawn once where scans overlap."],
  ["surfaces_obj", "Export surfaces (OBJ): low / mid",
    "Every flat surface the scans saw, walls, floors, ceilings and furniture faces, as flat polygons in metres. Low detail keeps the big surfaces with simple outlines; mid detail keeps every surface bigger than about 20 by 20 cm, with finer outlines."],
];
export const RUN_KINDS = [USUAL, ...OTHER_WAYS, ...EXPORTS, ...CHECKS];

// Which layer the exports draw, shown once the project has layers. The Run window and the Export menu each show one;
// both set window.exportLayerChoice, which the page script's exportLayer() reads.
export function ExportLayer({ id, ...props }) {
  useWorkspaceChanges();
  const names = workspaceReady() ? [DEFAULT_LAYER, ...scanLayers.map((l) => l.name)] : [];
  return (
    <NativeSelect id={id} size="xs" label="Exports draw" {...props}
      style={{ display: names.length > 1 ? undefined : "none" }}
      title="Which scans the merged points, plan view and 3D exports take in: one layer (one floor, say) or every layer together"
      value={window.exportLayerChoice || ""}
      onChange={(ev) => { window.exportLayerChoice = ev.currentTarget.value; window.dispatchEvent(new Event("workspace:changed")); }}
      data={[{ value: "", label: "Every layer" }, ...names.map((n) => ({ value: n, label: `Only the layer ${n}` }))]} />
  );
}

function startRun(kind, onClose) {
  onClose();
  const sel = document.getElementById("runKind"), run = document.getElementById("bRun");
  if (!sel || !run || run.disabled) return;
  sel.value = kind;
  run.click();
}

function Kinds({ list, onClose }) {
  return (
    <Stack gap={6}>
      {list.map(([kind, label, help]) => (
        <Button key={kind} data-run-kind={kind} variant="default" fullWidth justify="flex-start" h="auto" py={6}
          title={help} onClick={() => startRun(kind, onClose)}>
          <div style={{ textAlign: "left", whiteSpace: "normal" }}>
            <Text size="sm" fw={600}>{label}</Text>
            <Text size="xs" c="dimmed">{help}</Text>
          </div>
        </Button>
      ))}
    </Stack>
  );
}

const Under = ({ children }) => <Text component="h2" className="run-heading">{children}</Text>;

export default function RunModal({ opened, onClose }) {
  const [kind, label, help] = USUAL;
  return (
    <MenuModal opened={opened} onClose={onClose} title="Run" size={560} id="runModal" marker="runModal">
      <Stack>
        <Button data-run-kind={kind} fullWidth h="auto" py={14} px={18} justify="flex-start" title={help}
          leftSection={<IconPlayerPlay size={26} stroke={1.8} />} onClick={() => startRun(kind, onClose)}>
          <div style={{ textAlign: "left", whiteSpace: "normal" }}>
            <Text size="lg" fw={700}>{label}</Text>
            <Text size="sm">{help}</Text>
          </div>
        </Button>
      </Stack>
      <Under>Other ways to align</Under>
      <Kinds list={OTHER_WAYS} onClose={onClose} />
      <Under>Check or undo</Under>
      <Kinds list={CHECKS} onClose={onClose} />
      {/* Hidden: the vanilla script reads #runKind and owns #bRun's click and disabled state. */}
      <div style={{ display: "none" }}>
        <NativeSelect id="runKind" data={RUN_KINDS.map(([value, text]) => ({ value, label: text }))} />
        <button type="button" id="bRun">Run</button>
      </div>
    </MenuModal>
  );
}

export function ExportModal({ opened, onClose }) {
  return (
    <MenuModal opened={opened} onClose={onClose} title="Export" size={560} id="exportModal" marker="exportModal">
      <Text size="sm" c="dimmed" mb={10}>Files go in this project's exports folder. Your scans are never changed.</Text>
      <ExportLayer id="exportLayer" mb={10} />
      <Kinds list={EXPORTS} onClose={onClose} />
    </MenuModal>
  );
}
