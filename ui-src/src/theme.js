import { alpha, createTheme } from "@mantine/core";

// The one place for colours, fonts and spacing. Every value here becomes a CSS variable (--bg, --accent, --font-body,
// --gap ...) that the plain CSS in ./styles/ uses, and feeds the Mantine theme, so nothing is defined twice.
// Change a value, then rebuild with `.\stitch.ps1 ui`. See ui-src/STYLING.md.

// ---- what each colour is used for ------------------------------------------------------------------------------------
// Every look below sets these; the CSS reads them as var(--name).
//   bg         the page behind the panels, and window backgrounds
//   panel      the panels (scan list, right sidebar, bottom tabs, top bar) and menus
//   line       thin borders and dividing lines
//   ink        normal text
//   dim        quieter text: hints, small print, panel titles
//   accent     the main highlight: Run, picked buttons, selected scan's edge, grab bars
//   on-accent  text sitting on the accent colour
//   accent2    a second highlight: Help links, menu group titles, start screen accents
//   canvas     the point view's background (and the start screen picture's surround)
//   field      the inside of boxes you type in, and bar backgrounds
//   sel        the selected scan's row in the scan list
//   sel2       the other selected rows when several scans are selected
//   row        the lines between table rows
//   fill       the filled part of the floor height bars
//   warn       warnings: tilt, moved by a run, things to check
//   bad        problems: a failed preview, a bad match
//   good       good states: a match that reads true, the progress log text
//   measure    the Measure tool's lines and form
//   glass      see-through readouts floating on the view
//   backdrop   the dark veil behind an open window

// ---- looks (Settings > Appearance > Colours) ----------------------------------------------------------------------
// Each look sets the colours above. accent and neutral are Mantine's 10-step scales (lightest first) for its buttons,
// inputs and menus; accent[5] should match colors.accent. To add a look, copy one block, give it a new key and label,
// change the colours: it appears in the Colours list by itself. light: true marks a look with a light background.
export const LOOKS = {
  dark: {
    label: "Dark (graphite and blue)",
    colors: {
      bg: "#121417", panel: "#1a1d21", line: "#2c3037", ink: "#e4e7eb", dim: "#a7aeb8",
      accent: "#3d8bfd", "on-accent": "#0b0e12", accent2: "#4dd0e1",
      canvas: "#0b0e12", field: "#0b0e12", sel: "#1e2530", sel2: "#182028", row: "#1d222b", fill: "#25508f",
      warn: "#e0a13c", bad: "#ef7282", good: "#6fbf73",
      measure: "#4dd0e1", glass: "rgba(11,14,18,.85)", backdrop: "rgba(6,8,11,.72)",
    },
    accent: ["#e8f1ff", "#cfe1ff", "#9fc3ff", "#6da4ff", "#4a8fff", "#3d8bfd", "#2f76e0", "#2461c0", "#1a4c9c", "#103878"],
    neutral: ["#e4e7eb", "#c3c8cf", "#a2a8b1", "#8a919b", "#5a616b", "#2c3037", "#23262b", "#1a1d21", "#121417", "#0b0e12"],
  },
  light: {
    label: "Light",
    light: true,
    colors: {
      bg: "#eef1f5", panel: "#ffffff", line: "#cfd6df", ink: "#1b2028", dim: "#4f5966",
      accent: "#2563eb", "on-accent": "#ffffff", accent2: "#0b6680",
      canvas: "#0b0e12", field: "#f7f9fb", sel: "#dfe9fb", sel2: "#e9eff9", row: "#e6ebf1", fill: "#93b4f0",
      warn: "#8f5a0a", bad: "#c53030", good: "#22734a",
      measure: "#0e7490", glass: "rgba(255,255,255,.9)", backdrop: "rgba(20,24,30,.45)",
    },
    accent: ["#e8f0ff", "#d2e2ff", "#a8c4ff", "#7ba3fb", "#5285f5", "#2563eb", "#1d4fc4", "#173f9c", "#123176", "#0c2352"],
    // Light reverses the neutral scale: Mantine's dark scheme draws surfaces from the high steps.
    neutral: ["#1b2028", "#333b47", "#4d5867", "#5a6573", "#9aa6b5", "#cfd6df", "#e3e8ee", "#ffffff", "#eef1f5", "#f7f9fb"],
    // Text colours Mantine's dark scheme would otherwise keep near white.
    mantine: { "default-color": "#1b2028", "gray-light-color": "#1b2028", "gray-light": "rgba(27,32,40,.07)",
      "gray-light-hover": "rgba(27,32,40,.14)", "yellow-light-color": "#7a4d08", "yellow-light": "rgba(183,121,31,.18)" },
  },
  solarized: {
    label: "Solarized dark",
    colors: {
      bg: "#002b36", panel: "#073642", line: "#124858", ink: "#eee8d5", dim: "#a9b6b6",
      accent: "#268bd2", "on-accent": "#001a21", accent2: "#3dbbb0",
      canvas: "#001f27", field: "#002b36", sel: "#0b4453", sel2: "#0a3f4d", row: "#0d4655", fill: "#175a89",
      warn: "#d6a51c", bad: "#ff7a70", good: "#a3b81f",
      measure: "#2aa198", glass: "rgba(0,31,39,.88)", backdrop: "rgba(0,20,26,.72)",
    },
    accent: ["#e3f2fb", "#c4e2f6", "#8fc6ec", "#5aaae1", "#3b9bd9", "#268bd2", "#1e72ae", "#175a89", "#104264", "#082b40"],
    neutral: ["#eee8d5", "#d5ceb8", "#93a1a1", "#839496", "#657b83", "#124858", "#0a3d4b", "#073642", "#002b36", "#001f27"],
  },
  synthwave: {
    label: "Synthwave",
    colors: {
      bg: "#1a1033", panel: "#241447", line: "#3d2a6b", ink: "#f0e6ff", dim: "#b9a5e6",
      accent: "#ff3fa4", "on-accent": "#1a1033", accent2: "#3ff0e8",
      canvas: "#0e0720", field: "#1a1033", sel: "#3a1f6e", sel2: "#2f1a5c", row: "#33205f", fill: "#b3226e",
      warn: "#ffd23f", bad: "#ff5c7a", good: "#3ff0c8",
      measure: "#3ff0e8", glass: "rgba(14,7,32,.86)", backdrop: "rgba(8,3,20,.74)",
    },
    accent: ["#ffe3f2", "#ffc2e0", "#ff94c8", "#ff66b4", "#ff4fa8", "#ff3fa4", "#d92f88", "#b3226e", "#8c1855", "#650f3c"],
    neutral: ["#f0e6ff", "#d8c8f5", "#b9a5e6", "#a08fd0", "#6d5aa8", "#3d2a6b", "#2f1d58", "#241447", "#1a1033", "#0e0720"],
  },
};
// Mantine's own colours are the dark look; the others are applied over it with data-theme on <html>.
export const BASE_LOOK = "dark";
// The look a browser starts with before anyone picks one.
export const DEFAULT_LOOK = "synthwave";

// ---- adjustments (Settings > Appearance), applied on top of any look -------------------------------------------------
// Higher contrast: borders and quiet text move this far toward the text colour (0 = unchanged, 1 = same as text).
export const CONTRAST = { line: 0.45, dim: 0.55 };

// Colour-blind mode: the Okabe-Ito palette (Okabe and Ito, "Color Universal Design", jfly.uni-koeln.de/color/), whose
// colours stay apart for red-green and blue-yellow colour blindness. Display only: scan colours and exports never change.
// colors replace the look's colours; light is used instead on a light look, where yellow text would not read.
const OKABE_ITO = { orange: "#E69F00", skyBlue: "#56B4E9", bluishGreen: "#009E73", yellow: "#F0E442", blue: "#0072B2",
  vermilion: "#D55E00", reddishPurple: "#CC79A7" };
export const COLOUR_BLIND = {
  colors: { good: OKABE_ITO.skyBlue, warn: OKABE_ITO.yellow, bad: OKABE_ITO.vermilion, measure: OKABE_ITO.reddishPurple,
    accent2: OKABE_ITO.skyBlue },
  light: { good: OKABE_ITO.blue, warn: OKABE_ITO.orange, bad: OKABE_ITO.vermilion, measure: OKABE_ITO.reddishPurple,
    accent2: OKABE_ITO.blue },
  // What the page script draws on the view in this mode, as [red, green, blue]: match lines and wall states (each also
  // gets its own line style), and the deviation heatmap and live-fit dots, which run good -> warn -> bad.
  canvas: { good: [86, 180, 233], warn: [240, 228, 66], bad: [213, 94, 0], wallHand: [0, 158, 115], wallMoved: [230, 159, 0] },
};

// ---- fonts ----------------------------------------------------------------------------------------------------------
// Files live in fonts/ at the repo root and are served by the workspace itself (it runs offline). Exo 2.0's digits are
// different widths and it has no tabular-figure feature, so numbers use the mono font to line up.
export const FONTS = {
  title: '"Oami", "Exo 2.0", system-ui, sans-serif',          // the OPENPOINTSTITCHER title, top left
  heading: '"Exo 2.0", "Segoe UI", system-ui, sans-serif',   // menus, panel and window titles (never numbers)
  body: '"Exo 2.0", "Segoe UI", system-ui, sans-serif',       // everything else
  mono: 'Consolas, "Cascadia Mono", "Courier New", monospace', // numbers, readouts, tables
};
// [font name, file in fonts/, weight]. A new weight needs its file here and in fonts/.
export const FONT_FILES = [
  ["Oami", "Oami-Regular.otf", 400],
  ["Exo 2.0", "Exo2.0-Regular.otf", 400],
  ["Exo 2.0", "Exo2.0-Medium.otf", 500],
  ["Exo 2.0", "Exo2.0-SemiBold.otf", 600],
  ["Exo 2.0", "Exo2.0-Bold.otf", 700],
];

// ---- sizes and spacing ----------------------------------------------------------------------------------------------
export const SIZES = {
  "text-base": "14px",    // body text
  "text-small": "12px",   // the smallest text anywhere: hints, small print, table headings
  "text-reading": "16px", // longer text to read: the Help window's topics and the other windows in the Help menu
  "text-reading-list": "15px", // the topic list beside it
  gap: "6px",             // space between the workspace's panels
  pad: "10px",            // space inside a panel
  radius: "8px",          // panel corners
  "radius-small": "4px",  // buttons, inputs, readouts
  "topbar-height": "44px", // the top bar's smallest height
};

// ---- the Mantine theme ----------------------------------------------------------------------------------------------
const base = LOOKS[BASE_LOOK];
export const theme = createTheme({
  primaryColor: "workspace",
  primaryShade: 5,
  colors: { workspace: base.accent, dark: base.neutral },
  defaultRadius: "sm",
  radius: { xs: "2px", sm: SIZES["radius-small"], md: "6px", lg: SIZES.radius, xl: "12px" },
  fontFamily: "var(--font-body)",
  fontFamilyMonospace: "var(--mono)",
  headings: { fontFamily: "var(--font-heading)", fontWeight: "400" },
  fontSizes: { xs: "13px", sm: SIZES["text-base"], md: SIZES["text-base"], lg: "16px", xl: "18px" },
});

// ---- writing the variables ------------------------------------------------------------------------------------------
// Mantine's derived variables (light, outline) are worked out from the scale the same way Mantine does for dark.
function mantineVars(look) {
  const v = {}, strong = look.accent[look.light ? 6 : 1];
  look.accent.forEach((c, i) => { v[`workspace-${i}`] = c; });
  look.neutral.forEach((c, i) => { v[`dark-${i}`] = c; });
  Object.assign(v, {
    "workspace-filled": look.accent[5], "workspace-filled-hover": look.accent[look.light ? 6 : 4],
    "workspace-light": alpha(look.accent[3], 0.15), "workspace-light-hover": alpha(look.accent[3], 0.2),
    // Text in the highlight colour with no fill behind it: the light end of the scale on a dark look, the dark end on a
    // light one.
    "workspace-outline": strong, "workspace-outline-hover": alpha(strong, 0.08), "workspace-light-color": strong,
    dimmed: look.colors.dim,
    "primary-color-filled": look.accent[5], "primary-color-filled-hover": look.accent[look.light ? 6 : 4],
    "primary-color-light": alpha(look.accent[3], 0.15), "primary-color-light-hover": alpha(look.accent[3], 0.2),
  }, look.mantine || {});
  return Object.entries(v).map(([k, c]) => `--mantine-color-${k}:${c};`).join("");
}
const pageVars = (colors) => Object.entries(colors).map(([k, c]) => `--${k}:${c};`).join("");

// a and b are #rrggbb; t is how far toward b.
function mix(a, b, t) {
  const p = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const [x, y] = [p(a), p(b)];
  return "#" + x.map((c, i) => Math.round(c + (y[i] - c) * t).toString(16).padStart(2, "0")).join("");
}
function contrastVars(look) {
  const c = look.colors;
  const dim = mix(c.dim, c.ink, CONTRAST.dim);
  return pageVars({ line: mix(c.line, c.ink, CONTRAST.line), dim }) + `--mantine-color-dimmed:${dim};`;
}
const colourBlindVars = (look) => pageVars(look.light ? COLOUR_BLIND.light : COLOUR_BLIND.colors);

export function themeCss() {
  const faces = FONT_FILES.map(([family, file, weight]) =>
    `@font-face{font-family:"${family}";src:url("/fonts/${file}");font-weight:${weight};font-display:swap}`).join("\n");
  const sizes = Object.entries(SIZES).map(([k, s]) => `--${k}:${s};`).join("");
  const fonts = `--font-title:${FONTS.title};--font-heading:${FONTS.heading};--font-body:${FONTS.body};` +
    `--sans:${FONTS.body};--mono:${FONTS.mono};`;
  // One attribute more than Mantine's own dark-scheme rule, which is added later, so these win; each adjustment adds
  // one more, so it wins over its look.
  const rules = [faces, `:root{${sizes}${fonts}${pageVars(base.colors)}}`];
  for (const [name, look] of Object.entries(LOOKS)) {
    const sel = name === BASE_LOOK ? ":root[data-mantine-color-scheme][data-mantine-color-scheme]" : `:root[data-theme="${name}"][data-mantine-color-scheme]`;
    rules.push(`${sel}{${pageVars(look.colors)}${mantineVars(look)}}`);
    rules.push(`${sel}[data-contrast]{${contrastVars(look)}}`);
    rules.push(`${sel}[data-cvd]{${colourBlindVars(look)}}`);
    // The view stays dark in every look, so on a light one everything on the view takes the dark look's colours.
    if (look.light) {
      rules.push(`${sel} #stage{${pageVars(base.colors)}${mantineVars(base)}color:var(--ink)}`);
      rules.push(`${sel}[data-contrast] #stage{${contrastVars(base)}}`);
      rules.push(`${sel}[data-cvd] #stage{${colourBlindVars(base)}}`);
    }
  }
  return rules.join("\n");
}

// Added to <head> once, before anything draws. window.opsTheme tells the page script the looks, the default and what
// colour-blind mode draws on the view.
export function installTheme() {
  const el = document.createElement("style");
  el.id = "ops-theme";
  el.textContent = themeCss();
  document.head.appendChild(el);
  window.opsTheme = { looks: Object.keys(LOOKS), labels: Object.fromEntries(Object.entries(LOOKS).map(([k, l]) => [k, l.label])),
    defaultLook: DEFAULT_LOOK, colourBlind: COLOUR_BLIND.canvas };
}
