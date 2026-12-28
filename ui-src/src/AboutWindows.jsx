import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Group, NavLink, Text, Textarea } from "@mantine/core";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { MenuModal } from "./MenuControls.jsx";
// The repo's own files, read at build time, so there is one copy of each text and the window works offline.
import licenceText from "../../LICENSE?raw";
import thirdPartyText from "../../THIRD_PARTY_LICENSES.md?raw";
import runtimeLicences from "virtual:runtime-licences";

// The windows opened from the Help menu: Release notes, Licences, Terms and conditions, Report a bug.

const Md = ({ children }) => <Markdown remarkPlugins={[remarkGfm]} skipHtml>{children}</Markdown>;

// ---- Release notes: CHANGELOG.md, served by the workspace, read each time the window opens ---------------------------
export function ReleaseNotesModal({ opened, onClose }) {
  const [text, setText] = useState("loading…");
  useEffect(() => {
    if (!opened) return undefined;
    let live = true;
    fetch("/CHANGELOG.md").then((r) => (r.ok ? r.text() : Promise.reject(new Error(String(r.status)))))
      .then((t) => { if (live) setText(t.replace(/^\s*# [^\n]*\n/, "")); })   // the window's title already says it
      .catch(() => { if (live) setText("The release notes could not be read from the workspace."); });
    return () => { live = false; };
  }, [opened]);
  return (
    <MenuModal opened={opened} onClose={onClose} title="Release notes" id="releaseNotesModal" marker="releaseNotes" flush size={820}>
      <div className="help-body about-window"><Md>{text}</Md></div>
    </MenuModal>
  );
}

// ---- Terms and conditions -------------------------------------------------------------------------------------------
const TERMS = `This program is free software under the GNU Affero General Public License, version 3 (shown in
Help > Licences). In plain words, what that licence already says about using it:

- **It comes as is.** There is no warranty of any kind, including that it is fit for any particular job.
- **No liability.** Nobody who made or passed on this program is liable for any loss or damage from using it, or
  from not being able to use it, as far as the law allows.
- **Check what matters on site.** Layouts, distances and drawings come from phone scans and an automatic search.
  Measure the dimensions your work depends on (rigging points, clearances, trim heights, anything structural or
  safety related) in the venue before relying on them.

You do not have to accept anything to use the program. If these terms and the licence ever seem to disagree, the
licence is what applies.`;

export function TermsModal({ opened, onClose }) {
  return (
    <MenuModal opened={opened} onClose={onClose} title="Terms and conditions" id="termsModal" marker="terms" flush size={640}>
      <div className="help-body about-window"><Md>{TERMS}</Md></div>
    </MenuModal>
  );
}

// ---- Licences: this program's licence, and what it is built on -------------------------------------------------------
const PAGES = [
  { id: "licence", title: "This program's licence (AGPL v3)", body: <pre className="licence-text">{licenceText}</pre> },
  { id: "third-party", title: "Open-source software and fonts",
    body: <Md>{thirdPartyText}</Md> },
  { id: "page-packages", title: "Packages built into this page", body: <PackageTexts /> },
];

// Every package in the page's bundle, with its own licence file as shipped.
function PackageTexts() {
  return runtimeLicences.map((p) => (
    <details key={p.name} className="licence-package" data-package={p.name}>
      <summary>{p.name} {p.version}: {p.licence}</summary>
      <pre className="licence-text">{p.text || `${p.licence}${p.author ? `, ${p.author}` : ""}. The package ships no licence file.`}</pre>
    </details>
  ));
}

export function LicencesModal({ opened, onClose }) {
  const [page, setPage] = useState("licence");
  const p = PAGES.find((x) => x.id === page);
  return (
    <MenuModal opened={opened} onClose={onClose} title="Licences" id="licencesModal" marker="licences" flush size={1100}>
      <div className="help-layout">
        <div className="help-nav">
          {PAGES.map((x) => (
            <NavLink key={x.id} label={x.title} active={x.id === page} onClick={() => setPage(x.id)} data-licence-page={x.id} />
          ))}
        </div>
        <div className="help-body" data-licence-current={page}>
          <Text component="h1" className="help-title">{p.title}</Text>
          {p.body}
        </div>
      </div>
    </MenuModal>
  );
}

// ---- Report a bug: a prefilled new issue on GitHub, opened in the person's own browser ------------------------------
// The workspace sends nothing: the link only opens GitHub, where the person reads the report and submits it.
export const ISSUES_URL = "https://github.com/TeganDoesLites/OpenPointStitcher/issues/new";
// GitHub answers 414 to a very long address; past this the link carries a shortened text and says to paste the rest.
const MAX_URL = 7000;

function reportText(what) {
  const b = window.BUILD_INFO || {};
  return `${what.trim() || "(describe what happened here)"}\n\n---\nOpenPointStitcher ${b.version || "?"}\n${navigator.userAgent}`;
}
export function issueLink(title, what) {
  const make = (body) => `${ISSUES_URL}?${new URLSearchParams({ title: title.trim() || "Bug report", body })}`;
  const full = reportText(what);
  let url = make(full);
  if (url.length <= MAX_URL) return { url, cut: false };
  const note = "\n\n(The rest did not fit in the link: paste it from Copy report text.)";
  let keep = what.length;
  while (keep > 0 && make(reportText(what.slice(0, keep)) + note).length > MAX_URL) keep = Math.floor(keep * 0.9);
  url = make(reportText(what.slice(0, keep)) + note);
  return { url, cut: true };
}

export function BugReportModal({ opened, onClose }) {
  const [title, setTitle] = useState("");
  const [what, setWhat] = useState("");
  const [copied, setCopied] = useState("");
  const link = useMemo(() => issueLink(title, what), [title, what]);
  const copy = async () => {
    const text = `${title.trim() ? `${title.trim()}\n\n` : ""}${reportText(what)}`;
    try { await navigator.clipboard.writeText(text); setCopied("Copied. Paste it into an email or a new issue on GitHub."); }
    catch (e) { setCopied("Could not copy here: select the text in the box and copy it with Ctrl+C."); }
  };
  return (
    <MenuModal opened={opened} onClose={onClose} title="Report a bug" id="bugReportModal" marker="bugReport" size={620}>
      <Text size="sm" mb={8}>Say what you did, what you expected and what happened instead. The button below opens a new
        report on the project's GitHub page in your web browser, filled in with your text, this program's version and
        your browser and system. Nothing is sent until you press Submit there.</Text>
      <Alert color="yellow" variant="light" mb={10} title="Before you send it">
        GitHub reports are public: anyone can read them. You need a GitHub account and an internet connection. Do not
        include anything private; add pictures or files on GitHub only if you are happy for them to be public.
      </Alert>
      <Textarea id="bugTitle" label="Short title" autosize minRows={1} maxRows={2} value={title}
        onChange={(e) => setTitle(e.currentTarget.value)} placeholder="e.g. Plan view goes blank after Undo" />
      <Textarea id="bugText" label="What happened" mt={8} autosize minRows={6} maxRows={14} value={what}
        onChange={(e) => setWhat(e.currentTarget.value)} />
      {link.cut && <Text size="xs" c="var(--warn)" mt={6} id="bugTooLong">This is too long to go in the link whole: the
        link takes the first part. Use Copy report text and paste the rest into the report on GitHub.</Text>}
      <Group mt="md" gap={8}>
        <Button component="a" id="bugOpenGitHub" href={link.url} target="_blank" rel="noopener noreferrer"
          title="Opens GitHub in your web browser with the report filled in. Needs internet and a GitHub account">
          Open the report on GitHub</Button>
        <Button id="bugCopy" variant="default" onClick={copy}
          title="Copies the report to paste anywhere, for example when this computer is offline">Copy report text</Button>
      </Group>
      {copied && <Text size="xs" mt={6} id="bugCopied">{copied}</Text>}
    </MenuModal>
  );
}
