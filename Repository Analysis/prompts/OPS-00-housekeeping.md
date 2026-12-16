# OPS-00 Housekeeping (2 pts)

Findings D1, D2, D3 in `Repository Analysis/FINDINGS.md`.

## Tasks

1. **Park the uncommitted work.** `main` has uncommitted changes for the "held-back moves" A/B review panel
   (`open_point_stitch/server.py`, `placement_bench.html`, `ui-src/src/MenuBar.jsx`, `README.md`, `tools/qa_layers.py`,
   new `tests/test_held_back.py`). Run `git status` and `git diff --stat` to confirm it's only that. Then
   `git switch -c feat/held-back-review`, run `qa-quick` (Windows: `powershell.exe -File stitch.ps1 qa-quick`), commit with
   a message describing the panel, push, open a PR. Don't merge.
2. **Path artefacts.** The repo root has entries named `out-qa;C`, `scans;C`, `tests;C`, `tools;C`,
   `placement_bench.html;C`, `projects-qa;C`, `scans-regression;C` (from MSYS path conversion). List each one's contents
   and size. If each is an empty dir or a stray copy, delete it and add the pattern `*;C` to `.gitignore`. If any holds
   anything that isn't in its real counterpart, stop and report instead of deleting. Do this on branch
   `chore/OPS-00-cleanup`.
3. **Guard QA under MSYS.** In `stitch.sh`, when `uname -s` matches `MINGW*|MSYS*|CYGWIN*` and the command is a `qa*`
   target, print "On Windows run: powershell.exe -File stitch.ps1 <cmd> (Git Bash cannot mount the working tree)" and
   exit 2. Same branch as task 2.

## Acceptance

- Two PRs open (held-back review; cleanup), `qa-quick` passing on each, `main` clean.
- `./stitch.sh qa-quick` from Git Bash refuses with the message above; Mac/Linux behaviour unchanged.
