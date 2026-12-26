import { createRoot } from "react-dom/client";
import { flushSync } from "react-dom";
import { MantineProvider } from "@mantine/core";
// The @layer build, not styles.css: Mantine's rules then sit in a cascade layer, and every plain rule in ./styles/
// overrides them without !important. Order: Mantine first, then ours.
import "@mantine/core/styles.layer.css";
import "./styles/layout.css";
import "./styles/workspace.css";
import "./styles/start.css";
import "./styles/mantine.css";
import { theme, installTheme } from "./theme.js";
import ScaleBar from "./ScaleBar.jsx";
import ZoomSlider from "./ZoomSlider.jsx";
import ClipAxisSlider, { TOP_CLEAR, BOTTOM_CLEAR } from "./ClipAxisSlider.jsx";
import Toolbar from "./Toolbar.jsx";
import ScanList from "./ScanList.jsx";
import MenuBar, { TopBarRight } from "./MenuBar.jsx";
import { RightSidebar, SelBar, BottomPanel } from "./Panels.jsx";
import StartScreen from "./StartScreen.jsx";
import StatusBar from "./StatusBar.jsx";
import { StageDock, DisplayPanel, CollapseTabs, ContextMenu } from "./StageOverlays.jsx";
import { Dialogs } from "./Dialogs.jsx";
import ProgressModal from "./ProgressModal.jsx";

// Colour, font and size variables first, so nothing draws in the wrong colours.
installTheme();

// One root per mount point; a missing container is skipped. flushSync is required: the main script binds handlers
// to these ids at load.
function mount(id, Component, props = {}) {
  const el = document.getElementById(id);
  if (!el) return;
  const root = createRoot(el);
  flushSync(() => {
    root.render(
      <MantineProvider theme={theme} forceColorScheme="dark" withGlobalClasses={false}>
        <Component {...props} />
      </MantineProvider>,
    );
  });
}

// Static chrome first (the app script binds to these at load) ...
mount("projectGate", StartScreen);
mount("rc-dialogs", Dialogs);
mount("rc-progress", ProgressModal);
mount("rc-menubar", MenuBar);
mount("tools", Toolbar);
mount("rc-topbar-right", TopBarRight);
mount("selbar", SelBar);
mount("rc-right-root", RightSidebar);
mount("bottom", BottomPanel);
mount("stageDock", StageDock);
mount("rc-display-root", DisplayPanel);
mount("rc-collapse-tabs", CollapseTabs);
mount("rc-ctxmenu", ContextMenu);
// ... then the dynamic pieces.
mount("scanlist", ScanList);
mount("rc-scalebar-root", ScaleBar);
mount("rc-zoomslider-root", ZoomSlider);
mount("statusbar", StatusBar);

// X along the bottom edge (horizontal), Y along the left edge and Z along the right (vertical), 22 px in so each
// edge's panel collapse tab sits outside them. Y and Z are centred between the zoom slider and the X bar.
const vMid = `calc(50% + ${(TOP_CLEAR - BOTTOM_CLEAR) / 2}px)`;
for (const [axis, orientation, style] of [
  ["x", "horizontal", { bottom: 22, left: "50%", transform: "translateX(-50%)" }],
  ["y", "vertical", { left: 22, top: vMid, transform: "translateY(-50%)" }],
  ["z", "vertical", { right: 22, top: vMid, transform: "translateY(-50%)" }],
]) mount(`rc-clip-${axis}-root`, ClipAxisSlider, { axis, orientation, style });
