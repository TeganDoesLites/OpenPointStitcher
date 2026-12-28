#!/usr/bin/env bash
# Linux twin of stitch.ps1: same commands, same folders, same image tags.
#
#   ./stitch.sh build
#   ./stitch.sh ui                 rebuild the interface (ui-src) into workspace.html after a theme, CSS or .jsx change
#   ./stitch.sh inspect
#   ./stitch.sh qa                 list the test suites (tests/suites.toml)
#   ./stitch.sh qa <suite> [-KeepGoing] [-Changed] [-FreshImage]
#   ./stitch.sh qa pick            choose areas from a menu (cleaning, doors, export...) and run only their tests;
#                                  or name them: qa pick cleaning doors. For while you work, never a full check
#   ./stitch.sh stitch
#   ./stitch.sh place-merge        merge using a saved placement, no alignment
#   ./stitch.sh hunt --runs 40
#   ./stitch.sh workspace | workspace-update | workspace-stop | workspace-logs   (add -Dev for dev mode)
#   ./stitch.sh update             get the newest version from GitHub, then rebuild and restart the workspace
#   ./stitch.sh gpu-info
#   ./stitch.sh ml-status
#   ./stitch.sh accuracy "My Project"   check a project's layout against its tape measurements
#
# Reads ./scans and writes ./out unless SCANS / OUT are set.
# OPENPOINT_NO_GPU=1 runs without --gpus all, for a machine with no usable NVIDIA card.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cmd="${1:-help}"
[ $# -gt 0 ] && shift
rest=("$@")

# Git Bash / MSYS rewrites the -v mount paths, so QA would silently test the baked image, not the working tree.
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    if [[ "$cmd" == qa* ]] && ! { [ "$cmd" = qa ] && [ $# -eq 0 ]; }; then
      echo "On Windows run: powershell.exe -File stitch.ps1 $cmd $* (Git Bash cannot mount the working tree)" >&2
      exit 2
    fi ;;
esac

scans="${SCANS:-$root/scans}"
out="${OUT:-$root/out}"
scans_regression="${SCANS_REGRESSION:-$root/scans-regression}"
projects="${PROJECTS:-$root/projects}"
golden="$root/golden"

# The version lives only in open_point_stitch/__init__.py.
version="$(sed -n 's/^__version__[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$root/open_point_stitch/__init__.py")"
[ -n "$version" ] || { echo "Could not find __version__ in open_point_stitch/__init__.py" >&2; exit 1; }
image="open-point-stitcher:$version"
workspace_name="open-point-workspace"

if [ "${OPENPOINT_NO_GPU:-0}" = "1" ]; then gpu_args=(); else gpu_args=(--gpus all); fi

build_time() { date -u +%Y-%m-%dT%H:%M:%SZ; }

do_build() {
  local t; t="$(build_time)"
  echo "Building $image (build time $t)..."
  docker build -t "$image" --build-arg "BUILD_TIME=$t" "$root"
  echo "Built $image"
}

has_flag() { local f="$1"; shift; for a in "$@"; do [ "$a" = "$f" ] && return 0; done; return 1; }

if [ "$cmd" = "build" ]; then do_build; exit 0; fi

# The only command that fetches a new version, and only when a person runs it. --ff-only never merges or overwrites
# edits: it either moves to the newest version or changes nothing. The new stitch.sh then does the rebuild.
if [ "$cmd" = "update" ]; then
  if [ ! -e "$root/.git" ] || ! command -v git >/dev/null 2>&1; then
    echo "This copy cannot update itself: that needs git, and a folder made with 'git clone'." >&2
    echo "Instead, download the ZIP from https://github.com/TeganDoesLites/OpenPointStitcher (Code, Download ZIP), unpack it over this folder, then run: ./stitch.sh workspace-update" >&2
    echo "The ZIP has no projects, scans or out folder in it, so yours stay as they are." >&2
    exit 1
  fi
  echo "Step 1 of 2: getting the newest version from GitHub (you have $version)..."
  if ! git -C "$root" pull --ff-only; then
    echo "Step 1 failed: the messages above say why. Nothing was changed, and a running workspace carries on as it was." >&2; exit 1
  fi
  echo "Step 2 of 2: rebuilding and restarting the workspace..."
  exec bash "$root/stitch.sh" workspace-update "${rest[@]+"${rest[@]}"}"
fi

if [ "$cmd" = "help" ]; then sed -n '/^set -euo/q;2,$p' "$0"; exit 0; fi

# The suites are defined once, in tests/suites.toml.
list_suites() {
  awk -F' *= *' '
    function row() { if (n != "") printf "  %-9s %-42s %-13s %s\n", n, v["about"], v["time"], v["steps"]; n = "" }
    /^\[/ { row(); if ($0 ~ /^\[suite\./) { n = $0; sub(/^\[suite\./, "", n); sub(/\].*/, "", n) } next }
    n != "" && /^(about|time|steps)/ { x = $2; gsub(/[]["\r]/, "", x); if ($1 == "steps") gsub(/, */, " > ", x); v[$1] = x }
    END { row() }' "$root/tests/suites.toml"
}

# The areas of the pick-your-own menu, one "name<TAB>about" a line, from the same file.
list_areas() {
  awk '/^\[/ { n = ""; if ($0 ~ /^\[area\./) { n = $0; sub(/^\[area\./, "", n); sub(/\].*/, "", n) } next }
    n != "" && /^about/ { sub(/^about *= */, ""); gsub(/["\r]/, ""); print n "\t" $0 }' "$root/tests/suites.toml"
}

# Sets picked_areas from the words after 'qa pick' (names or menu numbers) or, without any, from what is typed at the menu.
read_areas() {
  local words=("$@") names=() name about w line
  while IFS=$'\t' read -r name about; do names+=("$name"); done < <(list_areas)
  if [ ${#words[@]} -eq 0 ]; then
    echo "Pick what to test. These are for while you work: they are not a full check."
    list_areas | awk -F'\t' '{ printf "  %2d  %-10s %s\n", NR, $1, $2 }'
    [ -t 0 ] || { echo "Then run, for example: ./stitch.sh qa pick ${names[0]} ${names[2]}"; exit 0; }
    read -r -p "Numbers or names, with spaces between (Enter to stop): " line || true
    read -r -a words <<< "${line//,/ }"
    [ ${#words[@]} -gt 0 ] || { echo "Nothing picked, nothing run."; exit 0; }
  fi
  for w in "${words[@]}"; do
    if [[ "$w" =~ ^[0-9]{1,4}$ ]] && ((10#$w >= 1 && 10#$w <= ${#names[@]})); then w="${names[$((10#$w - 1))]}"; fi
    w="$(tr '[:upper:]' '[:lower:]' <<< "$w")"
    has_flag "$w" "${names[@]}" || { echo "There is no test area '$w'. Pick from: ${names[*]}" >&2; exit 2; }
    [[ ",$picked_areas," == *",$w,"* ]] || picked_areas="${picked_areas:+$picked_areas,}$w"
  done
}

suite=""
picked_areas=""
if [ "$cmd" = "qa" ] && [ "${rest[0]:-}" = "pick" ]; then
  if has_flag -FreshImage "$@"; then
    echo "Picked tests run on the working tree. For a fresh image, run: ./stitch.sh qa all -FreshImage" >&2; exit 2
  fi
  shift
  words=(); rest=()
  for a in "$@"; do
    case "$a" in -*) rest+=("$a") ;; *) read -r -a more <<< "${a//,/ }"; words+=("${more[@]+"${more[@]}"}") ;; esac
  done
  read_areas "${words[@]+"${words[@]}"}"
elif [ "$cmd" = "qa" ]; then
  first="${rest[0]:-}"
  if [ -z "$first" ] || ! grep -q "^\[suite\.$first\]" "$root/tests/suites.toml"; then
    echo "Test suites (./stitch.sh qa <suite>):"; list_suites
    echo "  pick      choose areas from a menu and run only their tests (not a full check)"
    [ -z "$first" ] && exit 0
    echo "There is no suite '$first'." >&2; exit 2
  fi
  suite="$first"
  shift; rest=("$@")
fi

# A missing mount source becomes an empty root-owned folder, which looks like "my scans vanished". QA needs no scans
# of yours (the browser layer generates its own), so it mounts an empty folder of its own instead.
if [ ! -d "$scans" ] && [[ "$cmd" == qa* ]]; then
  scans="${OUT_QA:-$root/out-qa}/no-scans"; mkdir -p "$scans"
fi
[ -d "$scans" ] || { echo "No scans folder at $scans. Create it and put your .pts exports in it, or set SCANS." >&2; exit 1; }
mkdir -p "$out" "$projects"

threads="${THREADS:-32}"   # 32 means "don't cap it"
mounts=(-v "$scans:/scans:ro" -v "$out:/out"
        -e "OMP_NUM_THREADS=$threads" -e "OPENBLAS_NUM_THREADS=$threads"
        -e "MKL_NUM_THREADS=$threads" -e "NUMEXPR_NUM_THREADS=$threads")
[ -d "$scans_regression" ] && mounts+=(-v "$scans_regression:/scans-regression:ro")
[ "$cmd" = accuracy ] && mounts+=(-v "$projects:/projects:ro")  # reads a project's saved layout

golden_mounts=()
[ -d "$golden" ] && golden_mounts=(-v "$golden:/golden:ro" -e OPENPOINT_GOLDEN_DIR=/golden)

# Dev mode: source bind-mounted read only, container open-point-workspace-dev.
is_dev=0; has_flag -Dev "${rest[@]+"${rest[@]}"}" && is_dev=1
workspace_container="$workspace_name"; workspace_extra=()
if [ "$is_dev" = "1" ]; then
  workspace_container="$workspace_name-dev"
  workspace_extra=(-v "$root/open_point_stitch:/app/open_point_stitch:ro" -v "$root/tools:/app/tools:ro"
               -v "$root/tests:/app/tests:ro" -v "$root/workspace.html:/app/workspace.html:ro" -v "$root/fonts:/app/fonts:ro"
               -e OPENPOINT_DEV_MODE=1)
fi

run_workspace() {
  # Loopback only, detached and named.
  docker run -d "${gpu_args[@]+"${gpu_args[@]}"}" --name "$workspace_container" \
    -v "$scans:/scans:ro" -v "$out:/out" -v "$projects:/projects" \
    -p 127.0.0.1:8080:8080 "${golden_mounts[@]+"${golden_mounts[@]}"}" "${workspace_extra[@]+"${workspace_extra[@]}"}" "$image" workspace
}

# The container's names before 0.70.0 (bench) and before 0.50.0 (nomad-bench); removed so they do not fight over port 8080.
remove_legacy_containers() {
  for old in open-point-bench nomad-bench; do
    docker rm -f "${workspace_container/open-point-workspace/$old}" >/dev/null 2>&1 || true
  done
}

# The launcher commands before 0.70.0, kept for one release: warn, then run the renamed one.
case "$cmd" in
  bench|bench-stop|bench-logs|bench-update)
    cmd="workspace${cmd#bench}"
    echo "warning: renamed to '$cmd'; the 'bench' commands are deprecated and will be removed in the next release." >&2 ;;
esac

case "$cmd" in
  ui)
    # Node runs in a throwaway container, then tools/build_react_ui.py splices the result in. Touches no running workspace.
    echo "Step 1 of 2: building the interface in a Node container (a few minutes the first time)..."
    if ! MSYS_NO_PATHCONV=1 docker run --rm -v "$root:/repo" -w /repo/ui-src -e NPM_CONFIG_UPDATE_NOTIFIER=false node:20-slim \
        sh -c "npm ci --no-audit --no-fund --loglevel=error && npm run build"; then
      echo "Step 1 failed: the interface did not build. The messages above say why; workspace.html is unchanged." >&2; exit 1
    fi
    echo "Step 2 of 2: putting it into workspace.html..."
    if ! PYTHONUTF8=1 python3 "$root/tools/build_react_ui.py"; then
      echo "Step 2 failed: workspace.html was not updated (is Python 3 installed?)." >&2; exit 1
    fi
    echo "Done. To see it: './stitch.sh workspace -Dev' shows it on the next page reload; a workspace started without -Dev needs './stitch.sh workspace-update'."
    exit 0 ;;
  workspace)
    if [ -n "$(docker ps -a -q -f "name=^$workspace_container\$")" ]; then
      echo "A container named $workspace_container already exists. Use './stitch.sh workspace-update' or './stitch.sh workspace-stop' first." >&2
      exit 1
    fi
    echo "OpenPointStitcher ($version): http://localhost:8080"
    run_workspace
    echo "running as '$workspace_container'. './stitch.sh workspace-logs' to watch it, './stitch.sh workspace-stop' to stop it."
    exit 0 ;;
  workspace-stop)
    docker rm -f "$workspace_container" >/dev/null 2>&1 || true
    remove_legacy_containers
    echo "stopped and removed '$workspace_container' (if it existed)."
    exit 0 ;;
  workspace-logs)
    exec docker logs -f "$workspace_container" ;;
  workspace-update)
    do_build
    docker rm -f "$workspace_container" >/dev/null 2>&1 || true
    remove_legacy_containers
    run_workspace
    echo "replaced '$workspace_container': now running $version. Reload the browser tab to pick it up."
    exit 0 ;;
esac

# QA writes to out-qa and projects-qa, never the real ones; venues are mounted read only.
qa_mounts() {
  local with_venues="$1"
  local out_qa="${OUT_QA:-$root/out-qa}" projects_qa="${PROJECTS_QA:-$root/projects-qa}"
  mkdir -p "$out_qa" "$projects_qa"
  qa_m=(-v "$scans:/scans:ro" -v "$out_qa:/out" -v "$projects_qa:/projects"
        -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e MKL_NUM_THREADS=1 -e NUMEXPR_NUM_THREADS=1)
  [ -d "$scans_regression" ] && qa_m+=(-v "$scans_regression:/scans-regression:ro")
  [ -d "$golden" ] && qa_m+=(-v "$golden:/golden:ro" -e OPENPOINT_GOLDEN_DIR=/golden)
  [ "$with_venues" = "1" ] && qa_m+=(-v "$projects:/venues:ro")
  return 0
}

# Same hash as stitch.ps1's Get-ImageInputsHash, so both scripts share the cached QA images.
inputs_hash() {
  (cd "$root" && cat Dockerfile Dockerfile.qa requirements-lock.txt requirements-dev.txt docker-entrypoint.sh) | sha256sum | cut -c1-12
}

extra=()
for a in "${rest[@]+"${rest[@]}"}"; do
  case "$a" in -Changed|-FreshImage) ;; -KeepGoing) extra+=(--keep-going) ;; *) extra+=("$a") ;; esac
done
fresh=0; has_flag -FreshImage "${rest[@]+"${rest[@]}"}" && fresh=1
action="$cmd"
if [ -n "$picked_areas" ] || { [ -n "$suite" ] && [ "$fresh" = 0 ]; }; then action=qa-run; fi

case "$action" in
  qa-quick|qa-medium|qa-slow|qa-run)
    if [ -n "$picked_areas" ]; then speed="picked tests ($picked_areas)"; elif [ -n "$suite" ]; then speed="$suite"; else speed="${cmd#qa-}"; fi
    tag="inputs-$(inputs_hash)"
    qa_image="open-point-stitcher-qa:$tag"
    if [ -z "$(docker images -q "$qa_image")" ]; then
      echo "Image inputs changed (or first run): building $qa_image once..."
      docker build -t "open-point-stitcher:$tag" --build-arg "BUILD_TIME=$(build_time)" "$root"
      docker build -t "$qa_image" --build-arg "STITCH_VERSION=$tag" -f "$root/Dockerfile.qa" "$root"
    fi
    src=(-v "$root/open_point_stitch:/app/open_point_stitch:ro" -v "$root/tools:/app/tools:ro"
         -v "$root/tests:/app/tests:ro" -v "$root/pyproject.toml:/app/pyproject.toml:ro" -v "$root/ui-src/src:/app/ui-src/src:ro"
         -v "$root/workspace.html:/app/workspace.html:ro" -v "$root/README.md:/app/README.md:ro"
         -v "$root/CHANGELOG.md:/app/CHANGELOG.md:ro"
         -v "$root/stitch.ps1:/app/stitch.ps1:ro" -v "$root/stitch.sh:/app/stitch.sh:ro"
         -v "$root/uninstall.ps1:/app/uninstall.ps1:ro" -v "$root/uninstall.sh:/app/uninstall.sh:ro"
         -v "$root/docker-entrypoint.sh:/app/docker-entrypoint.sh:ro")
    if [ -n "$picked_areas" ]; then qa_args=(--areas "$picked_areas"); elif [ -n "$suite" ]; then qa_args=(--suite "$suite"); else qa_args=("--$speed"); fi
    qa_args+=("${extra[@]+"${extra[@]}"}")
    if has_flag -Changed "${rest[@]+"${rest[@]}"}"; then
      changed="$( { git -C "$root" diff --name-only HEAD; git -C "$root" ls-files --others --exclude-standard; } | paste -sd, -)"
      qa_args+=(--touched "$changed")
    fi
    echo "QA $speed on the working tree ($qa_image)..."
    venues=0; [ "$speed" = "slow" ] && venues=1
    [ -n "$suite" ] && list_suites | grep -q "^  $suite .*slow" && venues=1
    qa_mounts "$venues"
    exec docker run --rm "${gpu_args[@]+"${gpu_args[@]}"}" --shm-size=1g "${qa_m[@]}" "${src[@]}" "$qa_image" python tools/qa.py "${qa_args[@]}" ;;
  qa)
    # The developer's docs check runs first when present (it is not part of the public repository).
    if [ ! -f "$root/tools/check_docs.py" ]; then
      :
    elif command -v python3 >/dev/null 2>&1; then
      python3 "$root/tools/check_docs.py" || { echo "QA stopped before building: the docs are out of step with the code (listed above)."; exit 1; }
    else
      echo "NOTE: python3 is not on this machine's PATH, so the docs check was skipped (it is not part of this run)."
    fi
    do_build
    qa_image="open-point-stitcher-qa:$version"
    echo "Building $qa_image on top of $image..."
    docker build -t "$qa_image" --build-arg "STITCH_VERSION=$version" -f "$root/Dockerfile.qa" "$root"
    qa_mounts 1
    echo "Running qa $suite on the image just built (scans and venues read only)..."
    set +e
    docker run --rm "${gpu_args[@]+"${gpu_args[@]}"}" --shm-size=1g "${qa_m[@]}" "$qa_image" qa --suite "$suite" "${extra[@]+"${extra[@]}"}"
    qa_exit=$?
    set -e
    exit "$qa_exit" ;;
esac

# Anything else (inspect, stitch, hunt, gpu-info, test...) goes straight to the image.
exec docker run --rm "${gpu_args[@]+"${gpu_args[@]}"}" "${mounts[@]}" "$image" "$cmd" "${rest[@]+"${rest[@]}"}"
