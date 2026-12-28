import { useEffect, useState } from "react";
import { Button, Group, NativeSelect, Tabs, Text } from "@mantine/core";
import { Tg, SliderRow, Heading, Pad, Choice, MenuModal, LiveText } from "./MenuControls.jsx";
import { LOOKS } from "./theme.js";
import { prefs } from "./bridge.js";

// One tabbed modal. Every control keeps its old id and hidden tabs stay in the DOM (keepMounted), because the page
// script binds to those ids once at load.

// The unit a plain typed number means in the Measure tool, and inches or millimetres in the status bar. The same
// remembered value as the unit list in the Measure tool's box (#msUnit).
const UNIT_KEY = "openpoint_measure_unit";
function UnitsChoice({ opened }) {
  const read = () => prefs.get(UNIT_KEY) || "ft";
  const [unit, setUnit] = useState(read);
  useEffect(() => { if (opened) setUnit(read()); }, [opened]);
  const pick = (u) => {
    setUnit(u);
    prefs.set(UNIT_KEY, u);
    const ms = document.getElementById("msUnit");
    if (ms) ms.value = u;
    window.dispatchEvent(new Event("workspace:changed"));
  };
  return (
    <NativeSelect id="unitSelect" size="xs" label="Distances" value={unit} onChange={(e) => pick(e.currentTarget.value)}
      title="The unit a plain number typed in the Measure tool means, and whether the status bar shows inches or millimetres. Remembered for every project."
      data={[{ value: "ft", label: "Feet and inches" }, { value: "in", label: "Inches" }, { value: "m", label: "Metres" },
        { value: "mm", label: "Millimetres" }]} />
  );
}

// tab and onTab: the menus open this window at a chosen tab (Settings > Units, Import defaults, Export defaults).
export default function SettingsModal({ opened, onClose, onHelp, tab = "resources", onTab }) {
  return (
    <MenuModal opened={opened} onClose={onClose} title="Settings" id="settingsModal" marker="menuSettings" flush>
      <Tabs value={tab} onChange={(t) => onTab?.(t)} orientation="vertical" keepMounted>
        <Tabs.List>
          <Tabs.Tab value="resources">Resources</Tabs.Tab>
          <Tabs.Tab value="prepare">Preparing scans</Tabs.Tab>
          <Tabs.Tab value="align">Aligning</Tabs.Tab>
          <Tabs.Tab value="export">Exporting</Tabs.Tab>
          <Tabs.Tab value="versions">Saved versions</Tabs.Tab>
          <Tabs.Tab value="appearance">Appearance</Tabs.Tab>
          <Tabs.Tab value="units">Units</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="units" p={0}>
          <Heading first>Units</Heading>
          <Pad><UnitsChoice opened={opened} /></Pad>
        </Tabs.Panel>

        <Tabs.Panel value="resources" p={0}>
          <Heading first>Resources</Heading>
          <Pad>
            <SliderRow label="CPU threads" labId="thLab" labInitial="12" id="threads" min={1} max={16} defaultValue={12}
              helpAnchor="resources" onHelp={onHelp} />
            <SliderRow label="Pairs at once" labId="ccLab" labInitial="6" id="conc" min={1} max={16} defaultValue={6}
              helpAnchor="resources" onHelp={onHelp} />
            <Tg id="cbGpu" mt={8} label="Use GPU where possible" helpAnchor="resources" onHelp={onHelp} />
            <Tg id="cbGpuCpuCheck" indent label="... and double-check its answers carefully (slower)"
              helpAnchor="cbGpuCpuCheck" onHelp={onHelp}
              title="Off by default. In Run from my alignment the graphics card's quick answer for each pair is final. On: the card's two best answers for every pair are repeated at full detail, the way the processor does it, and that answer is used instead. Runs take about a third longer; on both test venues the result was no better." />
            <Text
              id="gpuStatusNote"
              size="xs"
              c="dimmed"
              ref={(el) => { if (el && !el.dataset.init) { el.textContent = "checking GPU status…"; el.dataset.init = "1"; } }}
            />
          </Pad>
        </Tabs.Panel>

        <Tabs.Panel value="prepare" p={0}>
          <Heading first>Preparing scans</Heading>
          <Pad>
            <Choice id="levelTilt" label="Levelling: largest floor tilt to straighten" onHelp={onHelp} defaultValue="15"
              title={"When a scan is levelled to its floor, this is the steepest floor the tool will accept as 'the floor'. Raked seating and sloped floors lie between about 2 and 8 degrees; a lower limit (3) stops a ramp or a raked section being mistaken for the floor, at the cost of failing on a genuinely steep one. Takes effect when previews are next built: for every scan once you open another project and come back, or restart the workspace (Rebuild previews keeps the ones already built)."}
              options={[["0", "Off: keep every scan's level from the iPhone"], ["3", "3 degrees (strict, for raked floors)"],
                ["5", "5 degrees"], ["8", "8 degrees"], ["15", "15 degrees (default)"], ["25", "25 degrees (lenient)"]]} />
            <Choice id="wallSearch" mt={10} label="Wall search" onHelp={onHelp} defaultValue="standard"
              title={"Standard looks for up to 8 walls in each scan and can miss one in a busy room. Thorough looks for up to 24 and keeps only those with solid wall behind them, including half walls and walls hanging from the ceiling; it finds walls Standard misses, and can also take tall cabinets or stacked boxes for walls. Takes effect when previews are next built: for every scan once you open another project and come back, or restart the workspace (Rebuild previews keeps the ones already built)."}
              options={[["standard", "Standard (up to 8 walls a scan)"], ["thorough", "Thorough (up to 24, may pick up cabinets)"]]} />
            <Tg id="cbDropFurniture" mt={10} defaultChecked label="Leave furniture out of the walls"
              helpAnchor="cbDropFurniture" onHelp={onHelp}
              title="On: a wall the tool is sure is furniture (a TV, a speaker cabinet, a hutch) is not drawn as a wall. Nothing is deleted from the scan or the export, and a wall that only stands partly behind furniture stays. Takes effect when previews are next built: for every scan once you open another project and come back, or restart the workspace (Rebuild previews keeps the ones already built)." />
            <Choice id="rangeLimit" mt={10} label="Ignore far points when aligning" onHelp={onHelp} defaultValue=""
              title={"Alignment only, never the export: leave out points farther than this from where each scan started, measured across the floor. A phone's depth sensor is less exact far away. But a scan captured while walking has good points far from where it started, so this is off by default."}
              options={[["", "Off (use every point)"], ["4", "4 m"], ["6", "6 m"], ["8", "8 m"], ["10", "10 m"], ["15", "15 m"]]} />
          </Pad>
        </Tabs.Panel>

        <Tabs.Panel value="align" p={0}>
          <Heading first>Aligning</Heading>
          <Pad>
            <Choice id="searchVoxel" label="Search voxel (automatic align)" onHelp={onHelp} defaultValue="0.15"
              title={"Coarser copy of the clouds used only to find starting positions; fine alignment still works at full detail. Large scans search far faster at 0.15 m, the default here."}
              options={[["", "Off - full resolution search (slow, thorough)"], ["0.15", "0.15m - fast"],
                ["0.10", "0.10m - a little faster, less tested"], ["0.20", "0.20m - fastest, riskier"]]} />
            <SliderRow label="Pairs per scan to try" labId="ppLab" labInitial="4" id="pairsPerScan" min={0} max={12} defaultValue={4}
              helpAnchor="pairsPerScan" onHelp={onHelp}
              title={"How many neighbouring scans each scan is matched against when you press Align. A quick scoring pass first picks the most likely neighbours, and the slow matching then runs only on those, so every scan stays connected. Lower is faster; higher is more thorough. 0 matches every pair. Default 4."} />
            <Tg id="cbDetectorVote" mt={10} defaultChecked label="Detector voting" helpAnchor="cbDetectorVote" onHelp={onHelp}
              title={"Only applies to \"Run from my alignment\". Instead of ranking candidates by raw point closeness alone, checks whether matched walls/floors/ceilings - and corners, where three of them meet - actually agree, and, only as a second opinion, whether their colour does too. A candidate whose surfaces or corners disagree geometrically is rejected outright, never on colour alone. Corners are the stronger check: a symmetric room can line up the wrong wall with the wrong wall, but rarely the wrong corner. On by default. Untick it to compare."} />
            <Tg id="cbKeypoints" mt={10} label="Wall-corner keypoints (experimental)" helpAnchor="cbKeypoints" onHelp={onHelp}
              title={"Also propose starting poses from wall corners matched with a robust 4-degree-of-freedom solver, for pairs that share little surface. Off by default: it only adds candidates, which are judged like any other. In testing it rarely found the right answer on real scans (theatre houses have almost no wall corners), so leave it off unless you are comparing."} />
            <Tg id="cbGridAlign" mt={10} label="Density-grid matching (experimental)" helpAnchor="cbGridAlign" onHelp={onHelp}
              title={"Also propose starting poses by counting points in boxes, band by band up the height of each scan, and sliding one scan's boxes over the other's at every turn at once; the best few guesses are then redone with finer boxes where the scans agree. Off by default: it only adds candidates, which are judged like any other."} />
            <Tg id="cbHeightSettle" mt={10} defaultChecked label="Settle heights on shared floors and ceilings"
              helpAnchor="cbHeightSettle" onHelp={onHelp}
              title="Last step of every run: nudges each scan the run moved up or down so floors and ceilings it shares with overlapping scans meet. Heights only; locked scans never move." />
            <Tg id="cbSettlePieces" indent label="... using only the floors and ceilings it found"
              helpAnchor="cbSettlePieces" onHelp={onHelp}
              title="Off by default. When on, a scan you have not marked by hand settles only on the floor and ceiling pieces the tool found in it (several floor levels and sloped ceilings included), so a table, counter or row of seats never counts as a floor. Floors and ceilings you marked by hand still come first." />
            <Tg id="cbHoldMeasurements" mt={10} defaultChecked label="Hold site measurements after a run"
              helpAnchor="cbHoldMeasurements" onHelp={onHelp}
              title="After an automatic run, settles the new layout to the distances you measured on site (the same as the Measurements tab's settle), so a run cannot undo a layout that reads true. Never slides a scan more than 25 cm, and leaves the run's own answer alone if the measurements do not come closer. Does nothing when the project has no measurements." />
            <Tg id="cbThicknessTrust" mt={10} defaultChecked label="Trust thin, crisp surfaces more than thick, fuzzy ones"
              helpAnchor="cbThicknessTrust" onHelp={onHelp}
              title="When fine-tuning each pair, points far from a crisp surface count for less, and a pair matched on fuzzy surfaces pins its scans less firmly. Weights only: no point is ever dropped. Runs take about a third longer." />
            <Tg id="cbOpenDoors" mt={10} defaultChecked label="Leave open doors out, use their frames"
              helpAnchor="cbOpenDoors" onHelp={onHelp}
              title="On by default. A door standing open or ajar is easily bumped between scans, so a run looks for them in every scan and lines up on the door frame and walls instead. The door stays in your scan and in every export." />
            <Tg id="cbLimitsRelative" mt={10} label="Movement limits ignore the whole layout moving together"
              helpAnchor="cbLimitsRelative" onHelp={onHelp}
              title="Off by default. On: the movement limits below only count scans moving against each other, so the layout sliding or turning as one piece reads as no movement. Off: every move counts from where the scan started." />
            <Choice id="moveLimits" mt={10} label="Movement limits (Run from my alignment)" onHelp={onHelp} defaultValue="1.5|15|1"
              title="How far one run may move each scan, and the whole layout on average, before the move is refused. A refused scan stays where you put it; past the layout limit the whole run is declined."
              options={[["1.5|15|1", "1.5 m and 15 degrees per scan, 1 m for the layout"],
                ["0.5|5|0.2", "50 cm and 5 degrees per scan, 20 cm for the layout (strict)"],
                ["3|30|2", "3 m and 30 degrees per scan, 2 m for the layout (wide)"]]} />
            <Tg id="cbCollateralGuard" mt={10} defaultChecked label="Keep back a move that makes a good match worse"
              helpAnchor="cbCollateralGuard" onHelp={onHelp}
              title="On by default. After a run, a scan whose new position makes a good match with another scan worse is put back where it was, and its move is listed as a suggestion with what it would have done." />
            <Choice id="linksMaxShift" mt={10} label="Largest move an anchor may make" onHelp={onHelp} defaultValue="1.5"
              title="Align from my anchors only, and anchors used by a run: an anchor whose answer fits well and stays level is still refused if it would move a scan further than this."
              options={[["1.5", "1.5 m"], ["1", "1 m (strict)"], ["3", "3 m"], ["8", "8 m (wide)"]]} />
          </Pad>
        </Tabs.Panel>

        <Tabs.Panel value="export" p={0}>
          <Heading first>Exporting</Heading>
          <Pad>
            <Choice id="strayRemoval" label="Remove stray points from the export" onHelp={onHelp} defaultValue=""
              title={"Off by default: the export keeps every point, and colour, exactly as scanned, and you reduce it in Vectorworks where you can see what goes. Turn this on to drop isolated points (people, glints, reflections) that sit far from their neighbours. It removes points, so it is your call."}
              options={[["", "Off (keep every point)"], ["3.0", "Gentle (drops only the most isolated)"], ["2.0", "Normal"],
                ["1.0", "Strong (drops more)"]]} />
            <Tg id="cbExportKeepsExcluded" mt={12} defaultChecked label="Keep exclude-region points in the export"
              helpAnchor="cbExportKeepsExcluded" onHelp={onHelp}
              title="On: points inside your exclude regions are left out of alignment only and still exported. Off: they are left out of the export too. Points removed in review are never exported." />
            <Tg id="cbExportRefine" mt={12} label="Tighten the export with my anchors"
              helpAnchor="cbExportRefine" onHelp={onHelp}
              title="Off by default: the export puts every scan exactly where the layout has it. On: before merging, each scan in an anchor is fine-tuned against the first scan of that anchor, and kept only if that moves its points less than 50 cm. The export is still every point; your saved layout is not changed." />
            <Tg id="cbLandmarksInDrawings" mt={12} defaultChecked label="Named landmarks in the drawings"
              helpAnchor="cbLandmarksInDrawings" onHelp={onHelp}
              title="On: the features you named in review (windows, doorways, columns...) are drawn with their names on a LANDMARKS layer in the plan view and the 3D drawing. Off: left out of both." />
            <Tg id="cbPlanClutterLayers" mt={12} defaultChecked label="Furniture and clutter on their own layers in the plan"
              helpAnchor="cbPlanClutterLayers" onHelp={onHelp}
              title="On: the plan view draws floors, ceilings and full-height walls on a WALLS layer, and everything else (furniture, appliances, boxes) on CLUTTER_LOW, CLUTTER_MID and CLUTTER_HIGH layers by height, so you can switch them off in your drawing program. The split is a guess from shape and height, not a recognised object. Off: one PLAN_CUT layer with everything in the cut. Nothing is removed from the scans or the point export." />
          </Pad>
          <Heading>Colour pictures to trace over</Heading>
          <Pad>
            <Tg id="cbUnderlays" defaultChecked label="Colour pictures of the scans with the plan view"
              helpAnchor="cbUnderlays" onHelp={onHelp}
              title="On: the plan export also writes soft colour pictures of the scans, seen from above and of each wall face, sized to drop exactly under the drawing, so you can see doors, windows and furniture while you draw. They are blurry on purpose: a reference to trace, not something to measure from." />
            <Choice id="underlayRes" mt={8} label="Picture detail" onHelp={onHelp} defaultValue="100"
              title="How many pixels each metre gets. 100 means one pixel is 1 cm. More detail makes bigger files and a longer export."
              options={[["50", "50 per metre (2 cm a pixel)"], ["100", "100 per metre (1 cm, default)"],
                ["200", "200 per metre (5 mm)"]]} />
            <Choice id="underlayBlur" mt={8} label="Blur" onHelp={onHelp} defaultValue="2"
              title="How far each point is spread into its neighbours. Where points are sparse the tool spreads them further on its own, so small gaps close up."
              options={[["1", "1 cm (sharper)"], ["2", "2 cm (default)"], ["4", "4 cm"], ["8", "8 cm (softest)"]]} />
            <Choice id="underlayClip" mt={8} label="Leave out everything higher than" onHelp={onHelp} defaultValue="2"
              title="For the picture from above: points higher than this above the floor are left out, so the ceiling does not hide the room. The second picture from above, the floor picture, only ever shows the floor and what stands on it."
              options={[["1.5", "1.5 m above the floor"], ["2", "2 m (default)"], ["2.5", "2.5 m"], ["3", "3 m"],
                ["99", "Nothing (keep the ceiling)"]]} />
            <Tg id="cbUnderlayClear" mt={10} defaultChecked label="Leave unscanned patches see-through"
              helpAnchor="underlayClear" onHelp={onHelp}
              title="On: where the scans have no points the picture is see-through, so your drawing shows through it. Off: those patches are white." />
          </Pad>
        </Tabs.Panel>

        <Tabs.Panel value="versions" p={0}>
          <Heading first>Saved versions of the layout</Heading>
          <Pad>
            <Tg id="cbAutoTidy" defaultChecked label="Tidy saved versions automatically" helpAnchor="cbAutoTidy" onHelp={onHelp}
              title="Every save keeps the layout it replaced. With this on, older ones are thinned out when you save or open the project, by the two rules below." />
            <Choice id="backupKeepAll" mt={6} label="Keep every saved version from the last" onHelp={onHelp} defaultValue="1"
              options={[["1", "1 hour (default)"], ["3", "3 hours"], ["12", "12 hours"], ["24", "24 hours"]]} />
            <Choice id="backupHourlyDays" mt={10} label="Then keep one per hour for" onHelp={onHelp} defaultValue="1"
              options={[["1", "1 day (default), then one per day"], ["3", "3 days, then one per day"],
                ["7", "7 days, then one per day"]]} />
            <Tg id="cbHandLog" mt={14} defaultChecked label="Keep a log of my hand moves" helpAnchor="cbHandLog" onHelp={onHelp}
              title="Each time you finish moving a scan by hand, one line goes into hand-moves.jsonl in this project's folder: which scan, where it was, where you put it, and how. It never leaves this computer. With Learn from my choices on, a hand move that takes back most of a run's move counts as a small vote for where the scan was. Delete the file whenever you like." />
            <Tg id="cbLearnChoices" mt={10} defaultChecked label="Learn from my choices" helpAnchor="cbLearnChoices" onHelp={onHelp}
              title="Your answers in the held-back moves panel (A, B, a blend or No difference) teach the tool which matches you trust, for every project on this computer. It only uses them after 20 answers, and only if it then agrees with you more often than before. Nothing leaves this computer." />
            <div style={{ marginLeft: 18 }}>
              <LiveText id="learnStatus" initial="" />
              <Button id="btnForgetChoices" variant="default" size="compact-xs" mt={4}
                title="Delete every answer it learned from, in the shared store and this project, and go back to the built-in judge.">
                Forget what I taught it
              </Button>
            </div>
          </Pad>
        </Tabs.Panel>

        <Tabs.Panel value="appearance" p={0}>
          <Heading first>Colours</Heading>
          <Pad>
            <Choice id="themeSelect" label="Colours" onHelp={onHelp} defaultValue="dark"
              title="Changes the colours of the panels and menus (the point view itself stays dark so points read the same). Remembered on this computer."
              options={Object.entries(LOOKS).map(([key, look]) => [key, look.label])} />
            <Tg id="cbContrast" mt={10} label="Higher contrast" helpAnchor="cbContrast" onHelp={onHelp}
              title="Stronger borders and brighter small text, in any colour theme. Remembered on this computer." />
            <Tg id="cbColourBlind" label="Colour-blind mode" helpAnchor="cbColourBlind" onHelp={onHelp}
              title="Good, warning and problem colours, in the panels and on the view, that stay apart for red-green and blue-yellow colour blindness; match lines and wall states also get their own line style. Scan colours and exports do not change." />
          </Pad>
          <Heading>Text size</Heading>
          <Pad>
            <SliderRow label="Interface text" labId="textSizeLab" labInitial="Normal" id="textSize" min={0} max={3} step={1}
              defaultValue={1} helpAnchor="textSize" onHelp={onHelp}
              title="Small / Normal / Large / Extra large. Applies to sidebars, menus, the HUD and the links table - not the point cloud canvas itself. Persists across reloads." />
          </Pad>
          <Heading>Slicing</Heading>
          <Pad>
            <Choice id="clipMinGap" label="Thinnest slice" onHelp={onHelp} defaultValue="5"
              title="How close the two ends of an X, Y or Z clip slider may come. 5 cm by default."
              options={[["0.5", "0.5 cm"], ["1", "1 cm"], ["2", "2 cm"], ["5", "5 cm (default)"], ["10", "10 cm"], ["20", "20 cm"]]} />
            <Choice id="clipStep" mt={10} label="Arrow keys move the slice by" onHelp={onHelp} defaultValue="slice"
              title="With a clip slider clicked, each arrow key press moves the whole slice by this much. Shift with an arrow always moves 1 cm."
              options={[["slice", "Its own thickness (default)"], ["1", "1 cm"], ["5", "5 cm"], ["10", "10 cm"]]} />
          </Pad>
        </Tabs.Panel>
      </Tabs>
      <Group id="settingsFooter" justify="space-between" gap="xs" px={12} py={10} style={{ borderTop: "1px solid var(--line)" }}>
        <Button id="btnNewProjectSettings" variant="default" size="xs"
          title="Every project you create from now on starts with this project's settings for resources, preparing scans, aligning, exporting, saved versions and slicing. Projects you already have keep their own.">
          Use these settings for new projects</Button>
        <Button id="btnResetPreferences" variant="default" size="xs"
          title="Puts the colours, text size, units, view choices, step sizes, and panel and window sizes back to how they first were, for every project, and new projects back to the built-in settings. Asks first. This project's own run and export settings do not change.">
          Reset to defaults&hellip;</Button>
      </Group>
    </MenuModal>
  );
}
