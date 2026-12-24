"""tools/check_help.py: Help entries, hover text and launcher help agree with the code, and the check sees a break."""

from __future__ import annotations

import check_help
import pytest


def test_help_anchors_and_hover_text_match_the_controls():
    assert check_help.check_anchors() == []
    assert check_help.check_controls() == []


def test_command_line_and_launcher_commands_match_the_docs():
    if not check_help.launchers_present():
        pytest.skip("the launchers are not in this image (working-tree QA mounts them)")
    assert check_help.check_cli() == []
    assert check_help.check_readme_commands() == []


def test_the_check_sees_a_missing_entry_an_unused_entry_and_a_control_without_hover_text(monkeypatch):
    real = check_help.read
    help_js = (
        'export const HELP = {\n "Keyboard": {\n  "attrs": "",\n  "html": "keys"\n }\n};\n'
        'export const SETTINGS_HELP = [\n {\n  anchor: "used",\n  heading: "Used",\n  html: "a"\n },\n'
        ' {\n  anchor: "orphan",\n  heading: "Orphan",\n  html: "b"\n },\n];\n'
    )
    jsx = (
        '<Tg id="a" label="A" helpAnchor="used" onHelp={onHelp} />\n'
        '<Tg id="b" label="B" helpAnchor="missing" onHelp={onHelp} />\n'
        '<Item id="bare" onClick={() => a > b}>Bare</Item>\n'
        '<Button className="menubtn">File</Button>\n'
    )
    fake = {check_help.HELP_JS: help_js, f"{check_help.UI}/MenuBar.jsx": jsx, f"{check_help.UI}/SettingsModal.jsx": ""}
    monkeypatch.setattr(
        check_help, "read", lambda rel: fake.get(rel, "") if rel.startswith(check_help.UI) else real(rel)
    )
    anchors = check_help.check_anchors()
    assert any('"missing" has no entry' in p for p in anchors), anchors
    assert any('"orphan"' in p and "no control" in p for p in anchors), anchors
    assert not any('"used"' in p for p in anchors), anchors
    controls = check_help.check_controls()
    assert [p.split(": ", 1)[1] for p in controls] == ["<Item bare> has no hover text (title) and no Help link"]
