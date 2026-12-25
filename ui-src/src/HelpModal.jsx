import { useEffect, useMemo, useRef, useState } from "react";
import { NavLink, ScrollArea, Text } from "@mantine/core";
import Markdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import { MenuModal } from "./MenuControls.jsx";
import { HELP, SETTINGS_HELP } from "./helpText.js";

// The Help window: sections and topics down the side, the chosen topic on the right. Topics come from help/index.json
// and one markdown file per topic beside it, built into the bundle (no network). Markdown is drawn by react-markdown
// with raw HTML left out; a link to help:topic-id opens that topic. Hover text stays in helpText.js.

const INDEX = Object.values(import.meta.glob("./help/index.json", { eager: true, import: "default" }))[0] || [];
const FILES = import.meta.glob("./help/*.md", { eager: true, query: "?raw", import: "default" });

const slug = (name) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
const fromHelpText = ([name, e]) => ({ id: e.anchor || slug(name), title: name, html: e.html });

// Written into the bundle itself: the shortcut list the page script fills (#hotkeyHelp), the release notes
// (CHANGELOG.md, served by the workspace) and About.
const BUILT_IN = {
  section: "This application",
  topics: [
    { id: "tool-shortcuts", title: "Tool and view shortcuts", hotkeys: true },
    { id: "keyboard", title: "Keyboard", html: HELP.Keyboard.html },
    { id: "release-notes", title: "Release notes", url: "/CHANGELOG.md" },
    { id: "about", title: "About Open Point Stitcher", about: true },
  ],
};
const TOOLS = Object.entries(HELP).filter(([n]) => !["Keyboard", "Tool and view shortcuts"].includes(n));
const SECTIONS = [
  ...INDEX.map((s) => ({ section: s.section, topics: s.topics.map((t) => ({ ...t, md: FILES[`./help/${t.file}`] ?? "" })) })),
  BUILT_IN,
];
// helpText.js entries stay reachable by anchor, for a "?" that has no markdown topic, but are not listed.
const HIDDEN = [...TOOLS.map(fromHelpText), ...SETTINGS_HELP.map((s) => ({ id: s.anchor, title: s.heading, html: s.html }))];
const ALL = SECTIONS.flatMap((s) => s.topics);
const byId = Object.fromEntries([...HIDDEN, ...ALL].map((t) => [t.id, t]));
// Menu names and "?" anchors mapped to topics; the first id in each list that exists is shown.
const ALIASES = {
  "quick-start": ["first-project", "welcome"],
  "keyboard-shortcuts": ["keyboard-shortcuts", "tool-shortcuts"],
  "point-cloud-formats": ["scan-files", "exporting-overview"],
  settle: ["settle-measurements"], statusBar: ["status-bar"], checkAccuracy: ["check-accuracy"],
  wallReport: ["wall-thickness"], heldBack: ["held-back-moves"], cbLiveFit: ["wall-snapping"], cbWallSnap: ["wall-snapping"],
};
export const resolveTopic = (id) => (ALIASES[id] || [id]).find((t) => byId[t]) || null;
// A "?" in Settings opens the topic for its tab; underlay settings have a topic of their own.
const TAB_TOPICS = { resources: "settings-resources", prepare: "settings-preparing", align: "settings-aligning",
  export: "settings-exporting", versions: "settings-saved-versions", appearance: "settings-appearance", units: "settings-appearance" };
export function settingsHelpTopic(anchor, tab) {
  if (/^(cbU|u)nderlay/.test(anchor) && byId["colour-underlays"]) return "colour-underlays";
  return byId[TAB_TOPICS[tab]] ? TAB_TOPICS[tab] : anchor;
}

// Every link GitHub-style markdown allows, plus help: links between topics.
const urlTransform = (url) => (url.startsWith("help:") ? url : defaultUrlTransform(url));

function MarkdownTopic({ text, go }) {
  return (
    <Markdown remarkPlugins={[remarkGfm]} skipHtml urlTransform={urlTransform}
      components={{
        a: ({ href = "", children }) => (href.startsWith("help:")
          ? <a href={`#${href.slice(5)}`} data-help-link={href.slice(5)}
            onClick={(e) => { e.preventDefault(); go(href.slice(5)); }}>{children}</a>
          : <a href={href} target="_blank" rel="noreferrer">{children}</a>),
      }}>
      {text}
    </Markdown>
  );
}

function About() {
  const b = window.BUILD_INFO || {};
  return (
    <>
      <p>Version {b.version || "?"}.</p>
      <p>Lines up the scans of a venue taken with Vectorworks Nomad into one placed model, for drawing a lighting plot in
        Vectorworks. Runs on this computer only: nothing is sent anywhere.</p>
      <p>Free software under the GNU Affero General Public License, version 3. The open-source parts it is built on, and
        the fonts (Oami and Exo 2.0, both under the SIL Open Font License), are listed in
        THIRD_PARTY_LICENSES.md, which comes with the program.</p>
    </>
  );
}

function Fetched({ url, go }) {
  const [text, setText] = useState("loading…");
  useEffect(() => {
    let live = true;
    fetch(url).then((r) => (r.ok ? r.text() : Promise.reject(new Error(String(r.status)))))
      .then((t) => { if (live) setText(t); })
      .catch(() => { if (live) setText("The release notes could not be read from the workspace."); });
    return () => { live = false; };
  }, [url]);
  return <MarkdownTopic text={text} go={go} />;
}

// anchor: the topic to open at (a topic id, a setting's anchor or a Help menu name); a new one while open still jumps.
export default function HelpModal({ opened, onClose, anchor }) {
  const [topic, setTopic] = useState(() => resolveTopic("quick-start") || ALL[0].id);
  const body = useRef(null);
  useEffect(() => {
    if (!opened || !anchor) return;
    const t = resolveTopic(anchor);
    if (t) setTopic(t);
  }, [opened, anchor]);
  useEffect(() => { if (body.current) body.current.scrollTop = 0; }, [topic]);
  const go = (id) => { const t = resolveTopic(id); if (t) setTopic(t); };
  const t = byId[topic];
  const content = useMemo(() => {
    if (!t || t.hotkeys) return null;
    if (t.about) return <About />;
    if (t.url) return <Fetched url={t.url} go={go} />;
    if (t.html !== undefined) return <div dangerouslySetInnerHTML={{ __html: t.html }} />;
    // The window shows the title; a topic file's own first "# " line would repeat it.
    return <MarkdownTopic text={t.md.replace(/^\s*# [^\n]*\n/, "")} go={go} />;
  }, [topic]);

  return (
    <MenuModal opened={opened} onClose={onClose} title="Open Point Stitcher Help" id="helpModal" marker="menuHelp" flush size={980} movable>
      <div className="help-layout">
        <ScrollArea className="help-nav" type="auto">
          {SECTIONS.map((s, i) => (
            <NavLink key={s.section} label={s.section} defaultOpened={i === 0 || s.topics.some((x) => x.id === topic)}
              childrenOffset={10} className="help-section" data-help-section={s.section}>
              {s.topics.map((x) => (
                <NavLink key={x.id} label={x.title} active={x.id === topic} onClick={() => setTopic(x.id)}
                  data-help-topic={x.id} id={`help-${x.id}`} />
              ))}
            </NavLink>
          ))}
        </ScrollArea>
        <div className="help-body" ref={body} data-help-current={topic}>
          <Text component="h1" className="help-title">{t?.title}</Text>
          {content}
          {/* Filled by the page script from its HOTKEYS table, so it can never drift from what the keys do. */}
          <div id="hotkeyHelp" className="note" hidden={!t?.hotkeys} />
        </div>
      </div>
    </MenuModal>
  );
}
