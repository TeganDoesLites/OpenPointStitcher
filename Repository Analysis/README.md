# Repository Analysis

This folder is the only one the watchdog/analysis session writes to. It holds:

- `FINDINGS.md`: the audit (what's wrong, with file:line evidence).
- `BACKLOG.md`: the SCRUM backlog, sprint plan and Definition of Done.
- `prompts/OPS-xx-*.md`: one self-contained prompt per ticket for a Claude Code worker session.

## How to run a ticket

Start a new Claude Code session in the repo root and paste:

> Read `Repository Analysis/README.md` (worker rules) and then `Repository Analysis/prompts/OPS-01-wall-face.md`, and do that ticket.

Run tickets in the order in `BACKLOG.md`. Two tickets that touch the same file (`placement_bench.html` measure code: OPS-01,
02, 03) go one after the other.

## Worker rules (every prompt assumes these)

1. **Git:** `git switch main && git pull`, then `git switch -c feat/OPS-xx-<name>`. Small commits, imperative messages that
   name the ticket ID. Push the branch and open a PR with `gh pr create`. Do **not** merge. Do not commit to `main`.
2. **Read first:** `claude-logs/upgrade-log.md` (git-ignored project log), `README.md`, `FAILURE_MODES.md`, and the files the
   prompt names. Check the cited line numbers still match before editing; the code may have moved.
3. **Data:** `projects/TEST` and `projects/My Apartment` are read-only test data. To try edits, copy a project to
   `projects-scratch/<name>` (git-ignored, or outside the repo) and work there.
4. **QA on Windows:** `powershell.exe -File stitch.ps1 qa-quick` (and `qa-medium` for alignment/measure changes). Never
   `./stitch.sh qa-*` from Git Bash: it silently tests the baked image (MSYS path conversion).
5. **UI build:** edit React in `ui-src/src`, then `npm run build` in `ui-src` and `python tools/build_react_ui.py`. The bench
   page's vanilla logic lives in `placement_bench.html`. Restart the container after editing; the server caches the HTML.
6. **Docs:** any user-visible change updates `ui-src/src/helpText.js` (in-app Help) and `README.md` in the same PR.
   Plain, short words, as the existing help text is written.
7. **Usage:** be frugal. Read files in parts, don't spawn subagents unless needed, and stop at a sensible checkpoint
   rather than mid-change if limits are close. Log usage in the upgrade log entry.
8. **Finish:** update `claude-logs/upgrade-log.md` (what landed, numbers, what's left), push, open the PR, and report the PR
   link plus acceptance-criteria results.
