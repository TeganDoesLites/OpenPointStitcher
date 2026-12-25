#!/usr/bin/env bash
# Uninstalls OpenPointStitcher on Linux. The twin of uninstall.ps1. Run it from the tool's folder:
#
#   ./uninstall.sh
#
# It asks three questions, and pressing Enter always means no:
#   1. Remove the tool's Docker container?
#   2. Also remove its Docker images (frees disk space)?
#   3. Also delete your project and scan files, for good? Only after you type the words it asks for.
#
# Docker itself is never removed: how to do that depends on your Linux, so the end of the run says where to look.
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-}" in -h|--help) sed -n '/^set -uo/q;2,$p' "$0"; exit 0 ;; esac

# Enter, or no keyboard to answer from (end of input), is always a no.
answer=""
ask() { answer=""; read -r -p "$1 " answer || true; [ -t 0 ] || echo; }
yes_to() { ask "$1 [y/N]"; [[ "$answer" =~ ^[Yy]([Ee][Ss])?$ ]]; }
problems=0
problem() { problems=$((problems + 1)); echo "   $1" >&2; }

echo "Uninstall OpenPointStitcher. Pressing Enter at any question means no."
containers=(); images=(); has_docker=0
if ! command -v docker >/dev/null 2>&1; then
  printf '\nDocker is not installed, so there is no container or image to remove.\n'
else
  has_docker=1
  # The names stitch.sh gives its containers (current and older), or any container made from the tool's own images
  # (Docker Compose, a command-line run). Nothing else in Docker is ever listed here.
  if ! all="$(docker ps -a --format '{{.ID}}|{{.Names}}|{{.Image}}' 2>/dev/null)"; then
    printf '\nDocker is not answering. Start it (or run this with sudo if your account may not use Docker), then run this again. Nothing was changed.\n' >&2
    exit 1
  fi
  while IFS='|' read -r id name image; do
    if [[ "$name" =~ ^(open-point-workspace|open-point-bench|nomad-bench)(-dev)?$ || "$image" =~ ^open-point-stitcher(-qa)?(:|$) ]]; then
      containers+=("$id|$name")
    fi
  done <<< "$all"
  while IFS= read -r line; do
    [[ "$line" =~ ^open-point-stitcher(-qa)?: ]] && images+=("$line")
  done < <(docker images --format '{{.Repository}}:{{.Tag}}|{{.Size}}' 2>/dev/null)
fi

# ---- 1. the container ----
containers_left=0
if [ "${#containers[@]}" -gt 0 ]; then
  containers_left=1
  printf "\n1. The tool's container:\n"
  for c in "${containers[@]}"; do echo "     ${c#*|}"; done
  echo "   Your projects and scans are ordinary folders on this computer, not in the container, so they stay."
  echo "   Save your placement in the workspace first: anything unsaved, and any run still working, is lost."
  if yes_to "   Remove it?"; then
    containers_left=0
    for c in "${containers[@]}"; do
      if docker rm -f "${c%%|*}" >/dev/null 2>&1; then echo "   Removed ${c#*|}."
      else containers_left=1; problem "Docker could not remove ${c#*|}."; fi
    done
  else echo "   Kept."; fi
elif [ "$has_docker" = 1 ]; then printf '\n1. The tool has no container here.\n'; fi

# ---- 2. the images ----
if [ "${#images[@]}" -gt 0 ] && [ "$containers_left" = 1 ]; then
  printf "\n2. The tool's images stay, because its container is still here.\n"
elif [ "${#images[@]}" -gt 0 ]; then
  printf "\n2. The tool's images (the built program, which only takes up disk space now):\n"
  for i in "${images[@]}"; do echo "     ${i/|/  }"; done
  echo "   If you use the tool again it has to be built again, which takes several minutes and needs internet."
  if yes_to "   Remove them too?"; then
    for i in "${images[@]}"; do
      if docker rmi "${i%%|*}" >/dev/null 2>&1; then echo "   Removed ${i%%|*}."
      else problem "Docker could not remove ${i%%|*}."; fi
    done
  else echo "   Kept."; fi
elif [ "$has_docker" = 1 ]; then printf '\n2. The tool has no images here.\n'; fi

# ---- 3. projects and scans ----
# Only the tool's own three folders can be deleted. A folder kept somewhere else (SCANS, PROJECTS or OUT, or a link)
# may hold other things, so it is never touched.
found=()
for name in projects scans out; do
  dir="$root/$name"
  if [ -L "$dir" ]; then printf "\n   '%s' is a link to a folder somewhere else, so this script leaves it alone.\n" "$name"
  elif [ -d "$dir" ] && [ -n "$(ls -A "$dir" 2>&1)" ]; then found+=("$dir"); fi
done
if [ "${#found[@]}" -gt 0 ] && [ "$containers_left" = 1 ]; then
  printf '\n3. Your project and scan files stay.\n'
elif [ "${#found[@]}" -gt 0 ]; then
  printf "\n3. Your files, in the tool's own folders:\n"
  printf '     %s\n' "${found[@]}"
  echo "   projects holds your work, scans may hold your only copy of a scan, out holds command-line results."
  echo "   Deleting is for good."
  ask "   Press Enter to keep them, or type 'delete my files' to delete them:"
  if [ "$answer" = "delete my files" ]; then
    for dir in "${found[@]}"; do
      if rm -rf --one-file-system -- "$dir" 2>/dev/null; then echo "   Deleted $dir."
      else problem "Could not delete all of $dir (some files may belong to another account)."; fi
    done
  else echo "   Kept."; fi
else printf "\n3. There are no project or scan files in the tool's own folders.\n"; fi

if [ "$containers_left" = 1 ]; then printf "\nFinished. The tool's container is still installed.\n"
else printf '\nFinished. This folder is still here: %s\n' "$root"; fi
if [ "$problems" -gt 0 ]; then echo "$problems thing(s) could not be done, listed above." >&2; exit 1; fi
[ "$containers_left" = 1 ] || echo "Delete it yourself when you no longer need it, and move out any projects or scans you want to keep first."
[ "$has_docker" = 1 ] && echo "Docker was left alone. To remove it as well: https://docs.docker.com/engine/install/ (pick your Linux, then Uninstall)."
exit 0
