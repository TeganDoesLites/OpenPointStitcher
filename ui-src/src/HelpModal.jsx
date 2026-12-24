import { useEffect, useState } from "react";
import { Tabs, Text } from "@mantine/core";
import { Heading, MenuModal } from "./MenuControls.jsx";
import { HELP, SETTINGS_HELP } from "./helpText.js";

// Every HELP entry but the three with tabs of their own goes in "Tools, explained".
const OWN_TABS = ["Keyboard", "Tool and view shortcuts", "How this tool works"];
const TOOLS = Object.entries(HELP).filter(([name]) => !OWN_TABS.includes(name));
const entryId = (name, e) => "help-" + (e.anchor || name.toLowerCase().replace(/[^a-z0-9]+/g, "-"));

// Help modal: "Tools, explained" and "Settings, explained" tabs, so a "?" can open Help at its own entry.
export default function HelpModal({ opened, onClose, anchor }) {
  const [tab, setTab] = useState("keyboard");

  // A "?" sets anchor and opens this modal: jump to the tab holding that entry and scroll it into view.
  // Runs on every change, so a second "?" while the modal is open still jumps.
  useEffect(() => {
    if (!opened || !anchor) return;
    setTab(SETTINGS_HELP.some((s) => s.anchor === anchor) ? "settings" : "tools");
    const id = "help-" + anchor;
    // Wait a tick for the tab switch to actually mount/show that panel.
    const t = setTimeout(() => {
      document.getElementById(id)?.scrollIntoView({ block: "start" });
    }, 0);
    return () => clearTimeout(t);
  }, [opened, anchor]);

  const note = (html) => (
    <Text className="note" size="xs" c="dimmed" px="sm" pb={10} style={{ lineHeight: 1.5 }}
      dangerouslySetInnerHTML={{ __html: html }} />
  );

  return (
    <MenuModal opened={opened} onClose={onClose} title="Help" id="helpModal" marker="menuHelp" flush>
      <Tabs value={tab} onChange={setTab} orientation="vertical" keepMounted>
        <Tabs.List>
          <Tabs.Tab value="keyboard">Keyboard</Tabs.Tab>
          <Tabs.Tab value="shortcuts">Tool and view shortcuts</Tabs.Tab>
          <Tabs.Tab value="how">How this tool works</Tabs.Tab>
          <Tabs.Tab value="tools">Tools, explained</Tabs.Tab>
          <Tabs.Tab value="settings">Settings, explained</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="keyboard" p={0}>
          <Heading first>Keyboard</Heading>
          {note(HELP.Keyboard.html)}
        </Tabs.Panel>

        <Tabs.Panel value="shortcuts" p={0}>
          <Heading first>Tool and view shortcuts</Heading>
          {/* Filled by the vanilla script from its HOTKEYS table, so this can
              never drift from what the keys really do - empty here on purpose. */}
          <Text id="hotkeyHelp" className="note" size="xs" c="dimmed" px="sm" pb={10} />
        </Tabs.Panel>

        <Tabs.Panel value="how" p={0}>
          <Heading first>How this tool works</Heading>
          {note(HELP["How this tool works"].html)}
        </Tabs.Panel>

        <Tabs.Panel value="tools" p={0}>
          <Heading first>Tools, explained</Heading>
          {TOOLS.map(([name, e]) => (
            <div key={name} id={entryId(name, e)} data-help-entry={name}>
              <Text component="h3" size="xs" fw={700} px="sm" pt={8} pb={2}>{name}</Text>
              {note(e.html)}
            </div>
          ))}
        </Tabs.Panel>

        <Tabs.Panel value="settings" p={0}>
          <Heading first>Settings, explained</Heading>
          {SETTINGS_HELP.map((s) => (
            <div key={s.anchor} id={"help-" + s.anchor}>
              <Text component="h3" size="xs" fw={700} px="sm" pt={8} pb={2}>{s.heading}</Text>
              {note(s.html)}
            </div>
          ))}
        </Tabs.Panel>
      </Tabs>
    </MenuModal>
  );
}
