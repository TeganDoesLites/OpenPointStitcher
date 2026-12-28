<#
  Windows convenience wrapper. Saves remembering the docker flags.

    .\stitch.ps1 build
    .\stitch.ps1 ui               rebuild the interface (ui-src) into workspace.html after a theme, CSS or .jsx change
    .\stitch.ps1 inspect
    .\stitch.ps1 test
    .\stitch.ps1 qa               list the test suites (tests\suites.toml)
    .\stitch.ps1 qa <suite>       run one on the working tree: fast, backend, frontend, medium, slow, all
                                  (-KeepGoing: run on past a failing step; -Changed: quick tests the change reaches)
    .\stitch.ps1 qa pick          choose areas from a menu (cleaning, doors, export...) and run only their tests;
                                  or name them: qa pick cleaning doors. For while you work, never a full check
    .\stitch.ps1 qa all -FreshImage   everything on a freshly built image: the one to run before workspace-update
    .\stitch.ps1 qa-quick         pure checks on the working tree, a minute or two (-Changed: only what changed reaches)
    .\stitch.ps1 qa-medium        the browser suite on the working tree
    .\stitch.ps1 qa-slow          the real scans and both venue canaries on the working tree
    .\stitch.ps1 stitch
    .\stitch.ps1 place-merge       merge using a saved placement, no alignment
    .\stitch.ps1 hunt --runs 40
    .\stitch.ps1 workspace
    .\stitch.ps1 workspace -Dev
    .\stitch.ps1 workspace-update
    .\stitch.ps1 update           get the newest version from GitHub, then rebuild and restart the workspace
    .\stitch.ps1 workspace-stop
    .\stitch.ps1 workspace-logs
    .\stitch.ps1 gpu-info
    .\stitch.ps1 accuracy "My Project"   check a project's layout against its tape measurements
    .\stitch.ps1 ml-status       which trained models would be used; never downloads anything

  Reads .\scans and writes .\out unless you set $env:SCANS / $env:OUT.
#>
param(
  [Parameter(Position = 0)][string]$Command = 'help',
  [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest
)

$ErrorActionPreference = 'Stop'
$root  = $PSScriptRoot
$scans = if ($env:SCANS) { $env:SCANS } else { Join-Path $root 'scans' }
$out   = if ($env:OUT)   { $env:OUT }   else { Join-Path $root 'out' }
$scansRegression = if ($env:SCANS_REGRESSION) { $env:SCANS_REGRESSION } else { Join-Path $root 'scans-regression' }
# Project folders for workspace: read-write, unlike $scans.
$projects = if ($env:PROJECTS) { $env:PROJECTS } else { Join-Path $root 'projects' }

# The version lives only in open_point_stitch/__init__.py; the image tag, badge and output all read it.
$initPy = Get-Content (Join-Path $root 'open_point_stitch\__init__.py') -Raw
$versionMatch = [regex]::Match($initPy, '__version__\s*=\s*"([^"]+)"')
if (-not $versionMatch.Success) { Write-Error "Could not find __version__ in open_point_stitch\__init__.py" }
$stitchVersion = $versionMatch.Groups[1].Value
$image = "open-point-stitcher:$stitchVersion"
$workspaceName = 'open-point-workspace'

# BUILD_TIME is a build ARG so it changes on every build (a RUN in the Dockerfile would be cached).
function New-BuildTime { [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ') }

# Every docker call goes through here. Windows PowerShell 5.1 turns the first stderr line of a native command
# (Docker's build progress) into a terminating error under 'Stop' when output is redirected. Callers check $LASTEXITCODE.
function Invoke-Docker {
  $saved = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try { docker @args } finally { $ErrorActionPreference = $saved }
}

function Invoke-Build {
  $buildTime = New-BuildTime
  Write-Host "Building $image (build time $buildTime)..."
  Invoke-Docker build -t $image --build-arg "BUILD_TIME=$buildTime" $root
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  Write-Host "Built $image"
}

if ($Command -eq 'build') {
  Invoke-Build
  exit $LASTEXITCODE
}

# The only command that fetches a new version, and only when a person runs it. --ff-only never merges or overwrites
# edits: it either moves to the newest version or changes nothing. The new stitch.ps1 then does the rebuild.
if ($Command -eq 'update') {
  if (-not (Test-Path (Join-Path $root '.git')) -or -not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "This copy cannot update itself: that needs git, and a folder made with 'git clone'."
    Write-Host "Instead, download the ZIP from https://github.com/TeganDoesLites/OpenPointStitcher (Code, Download ZIP), unpack it over this folder, then run: .\stitch.ps1 workspace-update"
    Write-Host "The ZIP has no projects, scans or out folder in it, so yours stay as they are."
    exit 1
  }
  Write-Host "Step 1 of 2: getting the newest version from GitHub (you have $stitchVersion)..."
  $ErrorActionPreference = 'Continue'
  git -C $root pull --ff-only
  if ($LASTEXITCODE -ne 0) {
    Write-Host "Step 1 failed: the messages above say why. Nothing was changed, and a running workspace carries on as it was." -ForegroundColor Red
    exit 1
  }
  Write-Host "Step 2 of 2: rebuilding and restarting the workspace..."
  & $PSCommandPath workspace-update @Rest
  exit $LASTEXITCODE
}

# Rebuild the page's look and controls (ui-src: theme.js, styles\*.css, the .jsx files) into workspace.html: Node runs
# in a throwaway container, then tools\build_react_ui.py splices the result in. Touches no running workspace.
if ($Command -eq 'ui') {
  Write-Host "Step 1 of 2: building the interface in a Node container (a few minutes the first time)..."
  Invoke-Docker run --rm -v "${root}:/repo" -w /repo/ui-src -e NPM_CONFIG_UPDATE_NOTIFIER=false node:20-slim sh -c "npm ci --no-audit --no-fund --loglevel=error && npm run build"
  if ($LASTEXITCODE -ne 0) { Write-Host "Step 1 failed: the interface did not build. The messages above say why; workspace.html is unchanged." -ForegroundColor Red; exit 1 }
  Write-Host "Step 2 of 2: putting it into workspace.html..."
  $env:PYTHONUTF8 = '1'
  $saved = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
  try { python (Join-Path $root 'tools\build_react_ui.py') } catch { $LASTEXITCODE = 1 } finally { $ErrorActionPreference = $saved }
  if ($LASTEXITCODE -ne 0) { Write-Host "Step 2 failed: workspace.html was not updated (is Python installed?)." -ForegroundColor Red; exit 1 }
  Write-Host "Done. To see it: '.\stitch.ps1 workspace -Dev' shows it on the next page reload; a workspace started without -Dev needs '.\stitch.ps1 workspace-update'." -ForegroundColor Green
  exit 0
}

# Docker will happily create a missing mount source as an empty root-owned
# directory, which then looks like "my scans vanished". Better to say so. QA needs no scans of yours (the browser
# layer generates its own), so it mounts an empty folder of its own instead.
if (-not (Test-Path $scans) -and $Command -like 'qa*') {
  $scans = Join-Path $(if ($env:OUT_QA) { $env:OUT_QA } else { Join-Path $root 'out-qa' }) 'no-scans'
  New-Item -ItemType Directory -Force -Path $scans | Out-Null
}
if (-not (Test-Path $scans)) {
  Write-Error "No scans folder at $scans. Create it and put your .pts exports in it, or set `$env:SCANS."
}
if (-not (Test-Path $out)) { New-Item -ItemType Directory -Path $out | Out-Null }
if (-not (Test-Path $projects)) { New-Item -ItemType Directory -Path $projects | Out-Null }

# Every container asks for the GPU unless OPENPOINT_NO_GPU=1. Without NVIDIA container support, --gpus all fails
# loudly on purpose rather than silently running on the CPU.
$gpuArgs = if ($env:OPENPOINT_NO_GPU -eq '1') { @() } else { @('--gpus', 'all') }

# 32 means "don't cap it", not a real core count.
$threads = if ($env:THREADS) { $env:THREADS } else { '32' }
$mounts = @('-v', "${scans}:/scans:ro", '-v', "${out}:/out",
            '-e', "OMP_NUM_THREADS=$threads", '-e', "OPENBLAS_NUM_THREADS=$threads",
            '-e', "MKL_NUM_THREADS=$threads", '-e', "NUMEXPR_NUM_THREADS=$threads")
if (Test-Path $scansRegression) {
  $mounts += @('-v', "${scansRegression}:/scans-regression:ro")
}

# Dev mode bind-mounts the source read-only in a container named open-point-workspace-dev, so code changes show on reload.
function Get-WorkspaceArgs([bool]$dev) {
  if ($dev) {
    # Use string interpolation, not + concatenation, inside @(...): PowerShell splits the latter into separate args.
    $openPointMount = "$(Join-Path $root 'open_point_stitch'):/app/open_point_stitch:ro"
    $toolsMount = "$(Join-Path $root 'tools'):/app/tools:ro"
    $testsMount = "$(Join-Path $root 'tests'):/app/tests:ro"
    $workspaceHtmlMount = "$(Join-Path $root 'workspace.html'):/app/workspace.html:ro"
    $fontsMount = "$(Join-Path $root 'fonts'):/app/fonts:ro"
    return @{
      Name = "$workspaceName-dev"
      ExtraMounts = @(
        '-v', $openPointMount,
        '-v', $toolsMount,
        '-v', $testsMount,
        '-v', $workspaceHtmlMount,
        '-v', $fontsMount,
        '-e', 'OPENPOINT_DEV_MODE=1'
      )
    }
  }
  return @{ Name = $workspaceName; ExtraMounts = @() }
}

# The container's names before 0.70.0 (bench) and before 0.50.0 (nomad-bench); removed so they do not fight over port 8080.
function Remove-LegacyWorkspaceContainers([string]$name) {
  foreach ($old in 'open-point-bench', 'nomad-bench') {
    Invoke-Docker rm -f ($name -replace '^open-point-workspace', $old) 2>$null | Out-Null
  }
}

$isDev = $Rest -contains '-Dev'

# The launcher commands before 0.70.0, kept for one release: warn, then run the renamed one.
if ($Command -match '^bench(-stop|-logs|-update)?$') {
  $Command = $Command -replace '^bench', 'workspace'
  Write-Warning "renamed to '$Command': 'bench' commands are deprecated and will be removed in the next release."
}

# Read only: saved versions the golden folder names are never tidied away.
$golden = Join-Path $root 'golden'
$goldenMounts = @()
if (Test-Path $golden) { $goldenMounts = @('-v', "${golden}:/golden:ro", '-e', 'OPENPOINT_GOLDEN_DIR=/golden') }

if ($Command -eq 'workspace') {
  $b = Get-WorkspaceArgs $isDev
  $workspaceContainerName = $b.Name
  $workspaceExtraMounts = $b.ExtraMounts
  $existing = Invoke-Docker ps -a -q -f "name=^$workspaceContainerName`$"
  if ($existing) {
    Write-Error "A container named $workspaceContainerName already exists. Use '.\stitch.ps1 workspace-update' to replace it, or '.\stitch.ps1 workspace-stop' to remove it first."
  }
  Write-Host "OpenPointStitcher ($stitchVersion$(if($isDev){', dev mode'})): http://localhost:8080"
  # Published on 127.0.0.1 only, so nothing else on the network can reach it. Detached and named.
  Invoke-Docker run -d @gpuArgs --name $workspaceContainerName -v "${scans}:/scans:ro" -v "${out}:/out" -v "${projects}:/projects" `
    -p 127.0.0.1:8080:8080 @goldenMounts @workspaceExtraMounts $image workspace
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  Write-Host "running as '$workspaceContainerName'. '.\stitch.ps1 workspace-logs' to watch it, '.\stitch.ps1 workspace-stop' to stop it."
  exit 0
}

if ($Command -eq 'workspace-stop') {
  $workspaceContainerName = (Get-WorkspaceArgs $isDev).Name
  Invoke-Docker rm -f $workspaceContainerName 2>$null | Out-Null
  Remove-LegacyWorkspaceContainers $workspaceContainerName
  Write-Host "stopped and removed '$workspaceContainerName' (if it existed)."
  exit 0
}

if ($Command -eq 'workspace-logs') {
  $workspaceContainerName = (Get-WorkspaceArgs $isDev).Name
  Invoke-Docker logs -f $workspaceContainerName
  exit $LASTEXITCODE
}

if ($Command -eq 'workspace-update') {
  # Rebuild and replace the running container (a build alone leaves it untouched).
  Invoke-Build
  $b = Get-WorkspaceArgs $isDev
  $workspaceContainerName = $b.Name
  $workspaceExtraMounts = $b.ExtraMounts
  Invoke-Docker rm -f $workspaceContainerName 2>$null | Out-Null
  Remove-LegacyWorkspaceContainers $workspaceContainerName
  Invoke-Docker run -d @gpuArgs --name $workspaceContainerName -v "${scans}:/scans:ro" -v "${out}:/out" -v "${projects}:/projects" `
    -p 127.0.0.1:8080:8080 @goldenMounts @workspaceExtraMounts $image workspace
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  Write-Host "replaced '$workspaceContainerName': now running $stitchVersion. Reload the browser tab to pick it up."
  exit 0
}

# QA folders and mounts shared by every speed. QA writes to out-qa and projects-qa, never the real ones; venue
# projects are mounted read only for the canaries.
function Get-QaMounts([bool]$withVenues) {
  $outQa = if ($env:OUT_QA) { $env:OUT_QA } else { Join-Path $root 'out-qa' }
  $projectsQa = if ($env:PROJECTS_QA) { $env:PROJECTS_QA } else { Join-Path $root 'projects-qa' }
  foreach ($d in @($outQa, $projectsQa)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d | Out-Null } }
  $m = @('-v', "${scans}:/scans:ro", '-v', "${outQa}:/out", '-v', "${projectsQa}:/projects",
         '-e', 'OMP_NUM_THREADS=1', '-e', 'OPENBLAS_NUM_THREADS=1', '-e', 'MKL_NUM_THREADS=1', '-e', 'NUMEXPR_NUM_THREADS=1')
  if (Test-Path $scansRegression) { $m += @('-v', "${scansRegression}:/scans-regression:ro") }
  if (Test-Path $golden) { $m += @('-v', "${golden}:/golden:ro", '-e', 'OPENPOINT_GOLDEN_DIR=/golden') }
  if ($withVenues) { $m += @('-v', "${projects}:/venues:ro") }
  return ,$m
}

# What the images are built from. The same hash means the same images, so the speed commands reuse them.
function Get-ImageInputsHash {
  $sha = [System.Security.Cryptography.SHA256]::Create()
  $bytes = @()
  foreach ($f in @('Dockerfile', 'Dockerfile.qa', 'requirements-lock.txt', 'requirements-dev.txt', 'docker-entrypoint.sh')) {
    $bytes += [System.IO.File]::ReadAllBytes((Join-Path $root $f))
  }
  return ([System.BitConverter]::ToString($sha.ComputeHash([byte[]]$bytes)) -replace '-', '').Substring(0, 12).ToLower()
}

# The suites, and the areas of the pick-your-own menu, are defined once, in tests\suites.toml. $kind: suite or area.
function Get-Suites([string]$kind = 'suite') {
  $suites = [ordered]@{}
  $name = $null
  foreach ($line in Get-Content (Join-Path $root 'tests\suites.toml')) {
    if ($line -match "^\[$kind\.(\w+)\]") { $name = $Matches[1]; $suites[$name] = @{} }
    elseif ($line -match '^\[') { $name = $null }
    elseif ($name -and $line -match '^(about|time|steps)\s*=\s*(.*)$') {
      $key = $Matches[1]
      $suites[$name][$key] = if ($key -eq 'steps') { ($Matches[2] -replace '[\[\]"]', '') -replace ',\s*', ' > ' }
                             else { $Matches[2].Trim('"') }
    }
  }
  return $suites
}

# The areas to test, from the words after 'qa pick' (names or menu numbers) or, without any, from what is typed at the menu.
function Read-Areas([string[]]$words) {
  $areas = Get-Suites 'area'
  $names = @($areas.Keys)
  if (-not $words) {
    Write-Host "Pick what to test. These are for while you work: they are not a full check."
    for ($i = 0; $i -lt $names.Count; $i++) {
      Write-Host ("  {0,2}  {1,-10} {2}" -f ($i + 1), $names[$i], $areas[$names[$i]]['about'])
    }
    if ([Console]::IsInputRedirected) { Write-Host "Then run, for example: .\stitch.ps1 qa pick $($names[0]) $($names[2])"; exit 0 }
    $words = @((Read-Host "Numbers or names, with spaces between (Enter to stop)") -split '[,\s]+' | Where-Object { $_ })
    if (-not $words) { Write-Host "Nothing picked, nothing run."; exit 0 }
  }
  $picked = @()
  foreach ($w in $words) {
    if ($w -match '^\d{1,4}$' -and [int]$w -ge 1 -and [int]$w -le $names.Count) { $w = $names[[int]$w - 1] }
    if ($names -notcontains $w) { Write-Host "There is no test area '$w'. Pick from: $($names -join ', ')"; exit 2 }
    if ($picked -notcontains $w) { $picked += $w.ToLower() }
  }
  return $picked -join ','
}

$suite = $null
$pickedAreas = $null
if ($Command -eq 'qa' -and $Rest -and $Rest[0] -eq 'pick') {
  if ($Rest -contains '-FreshImage') { Write-Host "Picked tests run on the working tree. For a fresh image, run: .\stitch.ps1 qa all -FreshImage"; exit 2 }
  $words = @($Rest | Select-Object -Skip 1 | ForEach-Object { $_ -split '[,\s]+' } | Where-Object { $_ })
  $pickedAreas = Read-Areas @($words | Where-Object { $_ -notlike '-*' })
  $Rest = @($words | Where-Object { $_ -like '-*' })
} elseif ($Command -eq 'qa') {
  $suites = Get-Suites
  $first = if ($Rest) { $Rest[0] } else { '' }
  if (-not $first -or -not $suites.Contains($first)) {
    Write-Host "Test suites (.\stitch.ps1 qa <suite>):"
    foreach ($n in $suites.Keys) {
      $s = $suites[$n]
      Write-Host ("  {0,-9} {1,-42} {2,-13} {3}" -f $n, $s['about'], $s['time'], $s['steps'])
    }
    Write-Host "  pick      choose areas from a menu and run only their tests (not a full check)"
    if ($first) { Write-Host "There is no suite '$first'."; exit 2 }
    exit 0
  }
  $suite = $first
  $Rest = @($Rest | Select-Object -Skip 1)
}
$fresh = $Rest -contains '-FreshImage'
$extra = @($Rest | Where-Object { $_ -and $_ -notin @('-Changed', '-KeepGoing', '-FreshImage') })
if ($Rest -contains '-KeepGoing') { $extra += '--keep-going' }

if ($Command -in @('qa-quick', 'qa-medium', 'qa-slow') -or $pickedAreas -or ($suite -and -not $fresh)) {
  $speed = if ($pickedAreas) { "picked tests ($pickedAreas)" } elseif ($suite) { $suite } else { $Command.Substring(3) }
  $withVenues = if ($suite) { $suites[$suite]['steps'] -match 'slow' } else { $speed -eq 'slow' }
  $tag = "inputs-$(Get-ImageInputsHash)"
  $qaImage = "open-point-stitcher-qa:$tag"
  # `docker images -q` prints nothing for a missing image; `inspect` writes to stderr, fatal under 'Stop' in 5.1
  if (-not (Invoke-Docker images -q $qaImage)) {
    Write-Host "Image inputs changed (or first run): building $qaImage once..."
    Invoke-Docker build -t "open-point-stitcher:$tag" --build-arg "BUILD_TIME=$(New-BuildTime)" $root
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Invoke-Docker build -t $qaImage --build-arg "STITCH_VERSION=$tag" -f (Join-Path $root 'Dockerfile.qa') $root
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  }
  # The working tree, read only, over the image's copy: no rebuild for a code change.
  $src = @('-v', "$(Join-Path $root 'open_point_stitch'):/app/open_point_stitch:ro", '-v', "$(Join-Path $root 'tools'):/app/tools:ro",
           '-v', "$(Join-Path $root 'tests'):/app/tests:ro", '-v', "$(Join-Path $root 'ui-src/src'):/app/ui-src/src:ro",
           '-v', "$(Join-Path $root 'pyproject.toml'):/app/pyproject.toml:ro",
           '-v', "$(Join-Path $root 'workspace.html'):/app/workspace.html:ro",
           '-v', "$(Join-Path $root 'stitch.ps1'):/app/stitch.ps1:ro", '-v', "$(Join-Path $root 'stitch.sh'):/app/stitch.sh:ro",
           '-v', "$(Join-Path $root 'uninstall.ps1'):/app/uninstall.ps1:ro", '-v', "$(Join-Path $root 'uninstall.sh'):/app/uninstall.sh:ro",
           '-v', "$(Join-Path $root 'docker-entrypoint.sh'):/app/docker-entrypoint.sh:ro",
           '-v', "$(Join-Path $root 'README.md'):/app/README.md:ro",
           '-v', "$(Join-Path $root 'CHANGELOG.md'):/app/CHANGELOG.md:ro")
  # The outer @() matters: a one-item result would otherwise be a string, splatted letter by letter.
  $qaArgs = @(if ($pickedAreas) { '--areas'; $pickedAreas } elseif ($suite) { '--suite'; $suite } else { "--$speed" }) + $extra
  if ($Rest -contains '-Changed') {
    $changed = @(git -C $root diff --name-only HEAD) + @(git -C $root ls-files --others --exclude-standard)
    $qaArgs += @('--touched', ($changed -join ','))
  }
  Write-Host "QA $speed on the working tree ($qaImage)..."
  $qaMounts = Get-QaMounts $withVenues
  Invoke-Docker run --rm @gpuArgs --shm-size=1g @qaMounts @src $qaImage python tools/qa.py @qaArgs
  exit $LASTEXITCODE
}

if ($suite) {
  # -FreshImage: build the image from scratch inputs and run the suite on what is baked into it.
  # The developer's docs check runs first when present (it is not part of the public repository).
  $checkDocs = Join-Path $root 'tools\check_docs.py'
  if (-not (Test-Path $checkDocs)) {
    # nothing to check
  } elseif (Get-Command python -ErrorAction SilentlyContinue) {
    & python $checkDocs
    if ($LASTEXITCODE -ne 0) {
      Write-Host "QA stopped before building: the docs are out of step with the code (listed above). Fix them and run qa again."
      exit $LASTEXITCODE
    }
  } else {
    Write-Host "NOTE: python is not on this machine's PATH, so the docs check was skipped (it is not part of this run)."
  }
  Invoke-Build
  $qaImage = "open-point-stitcher-qa:$stitchVersion"
  Write-Host "Building $qaImage on top of $image..."
  Invoke-Docker build -t $qaImage --build-arg "STITCH_VERSION=$stitchVersion" -f (Join-Path $root 'Dockerfile.qa') $root
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

  $qaMounts = Get-QaMounts $true
  Write-Host "Running qa $suite on the image just built (scans and venues read only)..."
  # --shm-size=1g: headless Chromium crashes on Docker's default 64 MB /dev/shm.
  Invoke-Docker run --rm @gpuArgs --shm-size=1g @qaMounts $qaImage qa --suite $suite @extra
  $qaExit = $LASTEXITCODE

  $toolSize = Invoke-Docker image inspect $image --format '{{.Size}}'
  $qaSize = Invoke-Docker image inspect $qaImage --format '{{.Size}}'
  $toGb = { param($bytes) [math]::Round([double]$bytes / 1GB, 2) }
  Write-Host ""
  Write-Host "image sizes: $image = $(& $toGb $toolSize) GB, $qaImage = $(& $toGb $qaSize) GB"
  exit $qaExit
}

# Same --gpus all as workspace, so gpu-info and stitch --gpu can reach the card.
# accuracy reads a project's saved layout and previews: the projects folder, read only.
if ($Command -eq 'accuracy') { $mounts += @('-v', "${projects}:/projects:ro") }
Invoke-Docker run --rm @gpuArgs @mounts $image $Command @Rest
exit $LASTEXITCODE
