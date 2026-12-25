<#
  Uninstalls OpenPointStitcher on Windows. Run it from the tool's folder, with Docker Desktop running:

    .\uninstall.ps1

  It asks four questions, and pressing Enter always means no:
    1. Remove the tool's Docker container?
    2. Also remove its Docker images (frees disk space)?
    3. Also delete your project and scan files, for good? Only after you type the words it asks for.
    4. Also uninstall Docker Desktop? Only after you type the words it asks for.

  Answer yes to the first and no to the rest to remove the tool and keep everything of yours.
#>
param([switch]$Help)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
if ($Help) { (Get-Content $PSCommandPath -TotalCount 13) -notmatch '^(<#|#>)$'; exit 0 }

# As in stitch.ps1: Windows PowerShell 5.1 turns a native command's stderr into a terminating error under 'Stop'.
function Invoke-Docker {
  $saved = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try { docker @args } finally { $ErrorActionPreference = $saved }
}

# Enter, or no keyboard to answer from (a scheduled or piped run), is always a no.
function Read-Answer([string]$question) {
  try { return "$(Read-Host $question)".Trim() } catch { return '' }
}
function Confirm-Yes([string]$question) { return (Read-Answer "$question [y/N]") -match '^(y|yes)$' }

$problems = 0
function Write-Problem([string]$text) { $script:problems++; Write-Host "  $text" -ForegroundColor Yellow }

Write-Host "Uninstall OpenPointStitcher. Pressing Enter at any question means no."
$hasDocker = [bool](Get-Command 'docker' -ErrorAction SilentlyContinue)
$containers = @(); $images = @()
if (-not $hasDocker) {
  Write-Host "`nDocker is not installed, so there is no container or image to remove."
} else {
  # The names stitch.ps1 gives its containers (current and older), or any container made from the tool's own images
  # (Docker Compose, a command-line run). Nothing else in Docker is ever listed here.
  $all = @(Invoke-Docker ps -a --format '{{.ID}}|{{.Names}}|{{.Image}}' 2>$null)
  if ($LASTEXITCODE -ne 0) {
    Write-Host "`nDocker is not answering. Start Docker Desktop, wait until it says it is running, then run this again. Nothing was changed."
    exit 1
  }
  $containers = @($all | Where-Object {
    $id, $name, $image = "$_" -split '\|'
    $name -match '^(open-point-workspace|open-point-bench|nomad-bench)(-dev)?$' -or $image -match '^open-point-stitcher(-qa)?(:|$)'
  })
  $images = @(Invoke-Docker images --format '{{.Repository}}:{{.Tag}}|{{.Size}}' 2>$null |
    Where-Object { $_ -match '^open-point-stitcher(-qa)?:' })
}

# ---- 1. the container ----------------------------------------------------------------------------------------------
$containersLeft = $containers.Count -gt 0
if ($containers.Count) {
  Write-Host "`n1. The tool's container:"
  foreach ($c in $containers) { Write-Host "     $(($c -split '\|')[1])" }
  Write-Host "   Your projects and scans are ordinary folders on this computer, not in the container, so they stay."
  Write-Host "   Save your placement in the workspace first: anything unsaved, and any run still working, is lost."
  if (Confirm-Yes "   Remove it?") {
    $containersLeft = $false
    foreach ($c in $containers) {
      $id, $name, $null = $c -split '\|'
      Invoke-Docker rm -f $id 2>$null | Out-Null
      if ($LASTEXITCODE -eq 0) { Write-Host "   Removed $name." }
      else { $containersLeft = $true; Write-Problem "Docker could not remove $name." }
    }
  } else { Write-Host "   Kept." }
} elseif ($hasDocker) { Write-Host "`n1. The tool has no container here." }

# ---- 2. the images -------------------------------------------------------------------------------------------------
if ($images.Count -and $containersLeft) {
  Write-Host "`n2. The tool's images stay, because its container is still here."
} elseif ($images.Count) {
  Write-Host "`n2. The tool's images (the built program, which only takes up disk space now):"
  foreach ($i in $images) { $tag, $size = $i -split '\|'; Write-Host "     $tag  $size" }
  Write-Host "   If you use the tool again it has to be built again, which takes several minutes and needs internet."
  if (Confirm-Yes "   Remove them too?") {
    foreach ($i in $images) {
      $tag = ($i -split '\|')[0]
      Invoke-Docker rmi $tag 2>$null | Out-Null
      if ($LASTEXITCODE -eq 0) { Write-Host "   Removed $tag." } else { Write-Problem "Docker could not remove $tag." }
    }
  } else { Write-Host "   Kept." }
} elseif ($hasDocker) { Write-Host "`n2. The tool has no images here." }

# ---- 3. projects and scans -----------------------------------------------------------------------------------------
# Only the tool's own three folders can be deleted. A folder kept somewhere else (SCANS, PROJECTS or OUT, or a link)
# may hold other things, so it is never touched.
$found = @()
foreach ($name in 'projects', 'scans', 'out') {
  $item = Get-Item -LiteralPath (Join-Path $root $name) -Force -ErrorAction SilentlyContinue
  if (-not $item) { continue }
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    Write-Host "`n   '$name' is a link to a folder somewhere else, so this script leaves it alone."
  } elseif (Get-ChildItem -LiteralPath $item.FullName -Force | Select-Object -First 1) { $found += $item.FullName }
}
if ($found.Count -and $containersLeft) {
  Write-Host "`n3. Your project and scan files stay."
} elseif ($found.Count) {
  Write-Host "`n3. Your files, in the tool's own folders:"
  foreach ($f in $found) { Write-Host "     $f" }
  Write-Host "   projects holds your work, scans may hold your only copy of a scan, out holds command-line results."
  Write-Host "   Deleting is for good: they do not go to the Recycle Bin."
  if ((Read-Answer "   Press Enter to keep them, or type 'delete my files' to delete them") -eq 'delete my files') {
    foreach ($f in $found) {
      # .NET's delete removes a link inside the folder without following it; Remove-Item in PowerShell 5.1 may not.
      try { [IO.Directory]::Delete($f, $true); Write-Host "   Deleted $f." }
      catch { Write-Problem "Could not delete all of ${f}: $($_.Exception.GetBaseException().Message)" }
    }
  } else { Write-Host "   Kept." }
} else { Write-Host "`n3. There are no project or scan files in the tool's own folders." }

# ---- 4. Docker Desktop ---------------------------------------------------------------------------------------------
if ($hasDocker -and -not $containersLeft) {
  Write-Host "`n4. Docker Desktop. Other programs may use it, and removing it can delete all of their containers and data too."
  if ((Read-Answer "   Press Enter to keep it, or type 'remove docker' to uninstall it") -eq 'remove docker') {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
      & { $ErrorActionPreference = 'Continue'; winget uninstall -e --id Docker.DockerDesktop }
      if ($LASTEXITCODE -eq 0) { Write-Host "   Docker Desktop was uninstalled." }
      else { Write-Problem "It did not uninstall. Use Windows Settings, Apps, Installed apps, Docker Desktop." }
    } else { Write-Problem "winget is not here. Use Windows Settings, Apps, Installed apps, Docker Desktop." }
  } else { Write-Host "   Kept." }
}

if ($containersLeft) { Write-Host "`nFinished. The tool's container is still installed." }
else { Write-Host "`nFinished. This folder is still here: $root" }
if ($problems) { Write-Host "$problems thing(s) could not be done, listed above." -ForegroundColor Yellow; exit 1 }
if (-not $containersLeft) { Write-Host "Delete it yourself when you no longer need it, and move out any projects or scans you want to keep first." }
exit 0
