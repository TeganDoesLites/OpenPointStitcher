# Developing OpenPointStitcher

[Back to the README](../README.md)

## Testing

```powershell
.\stitch.ps1 qa                   # list the suites
.\stitch.ps1 qa fast              # run one, on the working tree
.\stitch.ps1 qa all -FreshImage   # everything, on a freshly built image
```

The launcher also works with its output piped or captured, for example `.\stitch.ps1 qa fast 2>&1 | Select-Object -Last 25`.
On Linux and Mac use `./stitch.sh qa <suite>`. The suites are defined in `tests/suites.toml`:

| suite | what it runs, in order | rough time |
|---|---|---|
| `fast` | quick checks | 1.5 min |
| `backend` | quick checks, then the slow registrations | 7 min |
| `frontend` | the browser tests | 6 min |
| `medium` | quick checks, then the browser tests | 7 min |
| `slow` | the slow registrations (real scans and venues) | 5 min |
| `all` | quick checks, browser tests, slow registrations | 13 min |

Times are from a 32-core machine with an NVIDIA card and no real scans or venue projects; with those, `slow` takes longer.

A run stops at the first step that fails; add `-KeepGoing` to run the rest too. `-Changed` limits the quick checks to
those your edits can reach. `qa-quick`, `qa-medium` and `qa-slow` still work as before.

#### Pick your own

While you work, test only the part you changed:

```powershell
.\stitch.ps1 qa pick                  # a numbered menu; type the numbers or names you want
.\stitch.ps1 qa pick cleaning doors   # or name the areas straight away
```

The areas are `cleaning`, `labels`, `doors`, `walls`, `alignment`, `placing`, `measuring`, `layers`, `export`, `projects`,
`jobs`, `screen`, `upkeep` and `other` (tests that no area names). Each runs its quick checks, then its browser tests if it
has any. The run always ends with **NOT A FULL CHECK**, even when everything passes: it can miss a fault your change caused
somewhere else, so run `qa all` before you update the workspace. Areas are defined in `tests/suites.toml`, by test file.

The tests run under pytest. A new `test_*` function is picked up without being registered anywhere, and a test file is in
a suite by the folder it lives in: `tests/backend/quick/`, `tests/backend/slow/` or `tests/browser/` (the workspace page,
one module per feature). Shared helpers (generated scans, fixtures) are in `tests/support/`.

### Guards against bloat and memory hogs

The `fast` suite (so every other suite that starts with it) also holds the code to these. Each fails the run with a message
saying what to do.

- **Lint:** `ruff check .` with ruff's default rules plus `B` and `UP`, set in `pyproject.toml` (the undefined-name check
  is ruff's F821). `ruff format --check .` must pass too: run `ruff format .` before you commit.
- **Near-copies may not go up.** `tools/dupscan.py` blanks names and numbers and counts code that sits in a run of six
  lines found twice or more, per area (package, page, ui-src, tests, tools). `tools/quality_baseline.json` holds today's
  percentages and QA fails if any area is higher. When your change lowers one, run
  `python tools/dupscan.py --update-baseline`: it refuses to write a higher number. Without the QA image, `python
  tools/dupscan.py` prints the numbers and the files with the most copies. Each area also has a fixed ceiling for
  1.0.0 in `tools/quality.py` (package 7.5 %, page 0.5 %, tests 2.5 %, tools 1.5 %, ui-src 1.5 %); QA fails an area
  above it and names the five files with the most copied lines.
- **One name, one job.** A top-level function name defined in more than one module of `open_point_stitch/` or `tools/`
  fails QA unless it is in the `repeated_function_names` list in `tools/quality_baseline.json`, with the modules and a
  one-line reason. Reuse the existing function or pick a name that says what yours does. The list may only shrink;
  an entry that no longer applies fails too. `python tools/dupscan.py --names` lists every repeat.
- **How much is comment:** `python tools/dupscan.py --volume` prints raw, code, comment, docstring and blank lines
  per area and per file, and the share that is not code. It is a report only; QA does not check it.
- **Memory per test:** a test that uses more than 3 GB fails, unless it is marked
  `@pytest.mark.memory_heavy(reason="why it needs this much")`. Docker has 15 GB and QA runs at most five test processes
  side by side. Each QA summary lists the heaviest ten tests. The figure is the test process's own peak; a server or child
  process a test starts is not counted.
- **File size:** QA warns about a source file over 1,000 lines, fails a test file over 800 and fails a file in
  `open_point_stitch/` over 1,500.
- **Coverage:** the quick checks record which lines of `open_point_stitch/` and `tools/` they run, and QA prints the
  report after the summary. There is no minimum yet.

None of the layers needs scans of your own. The browser layer runs on a generated family flat
(`tests/support/synthetic_apartment.py`): eight phone-style scans of its rooms, terrace and garden, each with its own paint,
floors and furniture, built into `out-qa/` the first time (about 70 MB, 20 seconds) and reused after. Every workspace in
the run starts from the same saved layout, with each scan where it really is in the flat.

The slow layer always runs `tests/backend/slow/test_regression_synth.py`, which aligns two generated scans of a two-room venue
against their exactly known answer and checks that two separate processes agree to the bit. The real-scan regression
test (`tests/backend/slow/test_regression_real.py`) needs a pair of real scans kept in their own repository, and skips cleanly
without them. Clone it as `scans-regression` inside this checkout and the launchers mount it:

```powershell
git clone https://github.com/TeganDoesLites/OpenPointStitcher-regression-scans.git scans-regression
```

The real pair catches alignment mistakes that the generated pair does not, so run with it before changing anything
in registration.

## Project layout

| path | contents |
|---|---|
| `open_point_stitch/` | the Python package: loading, alignment, wall finding, export, and the workspace server |
| `open_point_stitch/ml/` | optional learned helpers: model loading with fallback, structure vs clutter, self-training |
| `workspace.html` | the browser workspace |
| `ui-src/` | source for the workspace's interface (built into `workspace.html` with `stitch.ps1 ui`); `ui-src/STYLING.md` says where colours, fonts and spacing live |
| `fonts/` | the interface fonts and their licences, served by the workspace |
| `tests/` | the test suite |
| `tools/` | QA runner and development tools |
| `stitch.ps1`, `stitch.sh` | launchers for Windows and Linux |

## Contributing

Issues and pull requests are welcome. Please run `qa fast` before sending a change, and `qa all` for anything that
touches alignment.

While you work, add a line to [Coming next](../README.md#coming-next) for anything a user would notice. A release then raises the
version in three places at once, and `qa fast` fails if they differ:

1. `__version__` in `open_point_stitch/__init__.py`
2. the version at the top of the README
3. a new section at the top of `CHANGELOG.md`, which takes over the lines from Coming next: a short paragraph of
   highlights, then bullets with sub-bullets, a sentence or two each

By submitting a contribution you agree that it may be distributed under the AGPL and under any other license the
project maintainer offers OpenPointStitcher under.
