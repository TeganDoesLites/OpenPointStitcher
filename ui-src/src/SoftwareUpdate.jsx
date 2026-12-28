import { useState } from "react";
import { Button, Code, Group, Text } from "@mantine/core";
import { MenuModal } from "./MenuControls.jsx";
import { builtText } from "./StartScreen.jsx";

// Help > Software update. The workspace never goes online, so it cannot say whether there is a newer version: the link
// opens the change log in the person's own browser, and the launcher's `update` command does the updating. A page in a
// container cannot replace that container, which is why there is a command to copy instead of an Update now button.
export const VERSIONS_URL = "https://github.com/TeganDoesLites/OpenPointStitcher/blob/main/CHANGELOG.md";

export default function SoftwareUpdateModal({ opened, onClose }) {
  const [copied, setCopied] = useState("");
  const b = window.BUILD_INFO || {};
  const windows = /Windows/.test(navigator.userAgent);
  const command = windows ? ".\\stitch.ps1 update" : "./stitch.sh update";
  const copy = async () => {
    try { await navigator.clipboard.writeText(command); setCopied("Copied."); }
    catch (e) { setCopied("Could not copy here: select the command and copy it with Ctrl+C."); }
  };
  return (
    <MenuModal opened={opened} onClose={onClose} title="Software update" id="softwareUpdateModal" marker="softwareUpdate" size={620}>
      <Text size="sm" id="updateVersion">You have version <b>{b.version || "?"}</b>, {builtText(b.build_time)}.</Text>
      <Text size="sm" mt={8}>The workspace never goes online by itself, so it cannot tell you when there is a newer version.
        This button opens the list of versions in your web browser, newest first. Compare the top number with yours.</Text>
      <Button component="a" id="updateOpenGitHub" mt={10} href={VERSIONS_URL} target="_blank" rel="noopener noreferrer"
        title="Opens the list of versions on GitHub in your web browser. Needs internet">
        See the newest version on GitHub</Button>
      <Text size="sm" fw={600} mt="lg">To update</Text>
      <Text size="sm" mt={4}>Save your placement and let any run finish, because updating restarts the workspace. Then open {windows ? "PowerShell" : "a terminal"} in
        the OpenPointStitcher folder and run:</Text>
      <Group mt={8} gap={8}>
        <Code id="updateCommand" fz={14} px={10} py={6}>{command}</Code>
        <Button id="updateCopy" variant="default" size="xs" onClick={copy} title="Copies the command, to paste into the terminal">Copy</Button>
        {copied && <Text size="xs" id="updateCopied">{copied}</Text>}
      </Group>
      <Text size="sm" mt={10}>It needs internet and takes several minutes. Reload this page when it finishes. Your projects and scans are
        not touched, and if the new version cannot be fetched or built, this one keeps running.</Text>
    </MenuModal>
  );
}
