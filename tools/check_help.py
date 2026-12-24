"""Is the in-app Help, hover text and launcher help in step with the code? Stdlib only, offline.

1. Every help anchor a control uses has an entry in ui-src/src/helpText.js, and every Settings entry is used.
2. Every interactive control in MenuBar.jsx and SettingsModal.jsx has hover text (title) or a Help "?" link.
3. Every command-line subcommand in open_point_stitch/cli.py is in README.md and in both launchers' help.
4. Every `stitch.ps1 <cmd>` / `stitch.sh <cmd>` in README.md is a command both launchers (or the image) handle.

  python tools/check_help.py      print each problem; exit 1 if there is any
"""

from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
UI = "ui-src/src"
HELP_JS = UI + "/helpText.js"
CONTROL_FILES = ("MenuBar.jsx", "SettingsModal.jsx")
CONTROL_TAGS = {
    "Item",
    "Tg",
    "MenuTg",
    "SliderRow",
    "Choice",
    "Button",
    "Checkbox",
    "NativeSelect",
    "Slider",
    "Switch",
    "TextInput",
    "NumberInput",
    "ActionIcon",
    "button",
    "input",
    "select",
}
NOT_CONTROLS = ('className="menubtn"',)  # the top bar's menu buttons: their label is the menu's name
CLI_NOT_IN_LAUNCHERS = {"align": "needs a display, so it cannot run in the container"}


def read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def _js_value(text: str, name: str):
    """The literal assigned to `export const name` in helpText.js, read as JSON (unquoted keys and trailing commas
    allowed)."""
    m = re.search(rf"export const {name} = ", text)
    if not m:
        raise ValueError(f"{HELP_JS} has no `export const {name}`")
    body = text[m.end() :]
    end = re.search(r"^[}\]];", body, re.M)
    body = body[: end.end() - 1] if end else body
    body = re.sub(r"^(\s*)([A-Za-z_]\w*):", r'\1"\2":', body, flags=re.M)
    body = re.sub(r",(\s*[}\]])", r"\1", body)
    return json.loads(body)


def help_entries() -> tuple[dict, list]:
    """(HELP, SETTINGS_HELP) as written in helpText.js."""
    text = read(HELP_JS)
    return _js_value(text, "HELP"), _js_value(text, "SETTINGS_HELP")


def jsx_tags(text: str, names: set[str]):
    """(tag name, attribute text, line) for each opening tag named in `names`. Braces are skipped whole, so an arrow
    function's `>` inside `{...}` does not end the tag."""
    for m in re.finditer(r"<([A-Za-z][\w.]*)\b", text):
        if m.group(1) not in names:
            continue
        i, depth, quote = m.end(), 0, None
        while i < len(text):
            c = text[i]
            if quote:
                quote = None if c == quote and text[i - 1] != "\\" else quote
            elif c in "\"'`":
                quote = c
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            elif c == ">" and depth == 0:
                break
            i += 1
        yield m.group(1), text[m.end() : i], text.count("\n", 0, m.start()) + 1


def anchors_used() -> dict[str, str]:
    """{anchor: where} for every Help link a .jsx file makes: helpAnchor="x", a Choice (its id is its anchor),
    HelpLink anchor="x", openHelpAt("x")."""
    used = {}
    for name in sorted(os.listdir(os.path.join(ROOT, UI))):
        if not name.endswith(".jsx"):
            continue
        text = read(f"{UI}/{name}")
        for tag, attrs, line in jsx_tags(text, {"Tg", "MenuTg", "SliderRow", "Item", "Choice", "HelpLink"}):
            m = (
                re.search(r'\bhelpAnchor="([^"]+)"', attrs)
                or (re.search(r'\bid="([^"]+)"', attrs) if tag == "Choice" and "onHelp" in attrs else None)
                or (re.search(r'\banchor="([^"]+)"', attrs) if tag == "HelpLink" else None)
            )
            if m:
                used.setdefault(m.group(1), f"{name}:{line}")
        for m in re.finditer(r'openHelpAt\("([^"]+)"\)', text):
            used.setdefault(m.group(1), f"{name}:{text.count(chr(10), 0, m.start()) + 1}")
    return used


def check_anchors() -> list[str]:
    help_, settings = help_entries()
    defined = {s["anchor"] for s in settings} | {e["anchor"] for e in help_.values() if e.get("anchor")}
    used = anchors_used()
    problems = [
        f'{where}: help anchor "{a}" has no entry in {HELP_JS}' for a, where in sorted(used.items()) if a not in defined
    ]
    problems += [
        f'{HELP_JS}: Settings entry "{s["anchor"]}" ({s["heading"]}) has no control linking to it'
        for s in settings
        if s["anchor"] not in used
    ]
    return problems


def check_controls() -> list[str]:
    problems = []
    for name in CONTROL_FILES:
        for tag, attrs, line in jsx_tags(read(f"{UI}/{name}"), CONTROL_TAGS):
            if "{..." in attrs or any(x in attrs for x in NOT_CONTROLS):
                continue  # a wrapper passing its props on, or a menu's own button
            has_help = "onHelp" in attrs and ("helpAnchor=" in attrs or tag == "Choice")
            if not (re.search(r"\btitle=", attrs) or has_help):
                label = re.search(r'\b(?:id|label)="([^"]+)"', attrs)
                problems.append(
                    f"{UI}/{name}:{line}: <{tag}{' ' + label.group(1) if label else ''}> has no hover "
                    "text (title) and no Help link"
                )
    return problems


def cli_subcommands() -> list[str]:
    return re.findall(r'add_parser\(\s*"([a-z][a-z0-9-]*)"', read(os.path.join("open_point_stitch", "cli.py")))


def launcher_help(script: str) -> str:
    """The usage text a launcher prints: stitch.ps1's <# #> block, stitch.sh's leading comment block."""
    text = read(script)
    if script.endswith(".ps1"):
        m = re.search(r"<#(.*?)#>", text, re.S)
        return m.group(1) if m else ""
    return "\n".join(re.findall(r"^#(.*)$", text.split("\nset ", 1)[0], re.M))


def _names_in_help(help_text: str, script: str) -> set[str]:
    """Commands a launcher's help names: `stitch.sh cmd`, and `| cmd` for alternatives on one line."""
    names = set(re.findall(rf"{re.escape(script)}\s+([a-z][a-z0-9-]*)", help_text))
    return names | set(re.findall(r"\|\s*([a-z][a-z0-9-]*)", help_text))


def check_cli() -> list[str]:
    readme = read("README.md")
    problems = []
    helps = {s: _names_in_help(launcher_help(s), s) for s in ("stitch.ps1", "stitch.sh")}
    for cmd in cli_subcommands():
        if cmd in CLI_NOT_IN_LAUNCHERS:
            continue
        if not re.search(rf"(stitch\.(ps1|sh)|open_point_stitch\.cli)\s+{re.escape(cmd)}\b", readme):
            problems.append(f"README.md never shows the `{cmd}` command (open_point_stitch/cli.py has it)")
        problems += [f"{s}'s help does not list `{cmd}`" for s, names in helps.items() if cmd not in names]
    return problems


def handled(script: str) -> tuple[set[str], list[str]]:
    """(command names, regexes) a launcher acts on itself, plus every case label docker-entrypoint.sh handles (the
    launchers pass anything else straight to the image)."""
    names, patterns = set(), []
    for text in (read(script), read("docker-entrypoint.sh")):
        for labels in re.findall(r"^\s*([a-z][a-z0-9|-]*)\)", text, re.M):
            names |= set(labels.split("|"))
        names |= set(re.findall(r'"\$cmd"\s*=\s*"([a-z][a-z0-9-]*)"', text))
        for line in (ln for ln in text.splitlines() if "$Command" in ln):
            names |= set(re.findall(r"'([a-z][a-z0-9-]*)'", line))
            patterns += re.findall(r"-match\s+'([^']+)'", line)
    return names, patterns


def check_readme_commands() -> list[str]:
    readme = read("README.md")
    wanted = sorted(set(re.findall(r"stitch\.(?:ps1|sh)\s+([a-z][a-z0-9-]*)", readme)))
    problems = []
    for script in ("stitch.ps1", "stitch.sh"):
        names, patterns = handled(script)
        problems += [
            f"README.md shows `{script} {cmd}`, but {script} has no such command"
            for cmd in wanted
            if cmd not in names and not any(re.fullmatch(p, cmd) for p in patterns)
        ]
    return problems


def launchers_present() -> bool:
    """The launchers are not baked into the image; working-tree QA mounts them."""
    return all(os.path.exists(os.path.join(ROOT, f)) for f in ("stitch.ps1", "stitch.sh", "docker-entrypoint.sh"))


def main() -> int:
    checks = [("help anchors", check_anchors), ("hover text or Help on every control", check_controls)]
    if launchers_present():
        checks += [("command-line commands documented", check_cli), ("README launcher commands", check_readme_commands)]
    else:
        print("launchers: not here (stitch.ps1, stitch.sh or docker-entrypoint.sh missing), so checks 3 and 4 skipped")
    failed = 0
    for title, check in checks:
        problems = check()
        failed += len(problems)
        print(f"{title}: {len(problems)} problem(s)")
        for p in problems:
            print("  " + p)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
