<#
.SYNOPSIS
  Syncs upstream Zen Browser (including latest Firefox security patches) into Min Browser
  with ZERO manual merge conflicts on upstream-owned files.

.DESCRIPTION
  1. Fetches `upstream/dev` from zen-browser/desktop
  2. Fast-forwards local `dev` branch to match `upstream/dev`
  3. Merges `upstream/dev` into `min`, preferring upstream on upstream-managed files
  4. Re-runs `python fork/apply.py` to cleanly re-apply all Min Browser branding,
     minimal prefs, UI/JS, and context-menu cleanup on top of the latest upstream!
#>

[CmdletBinding()]
param(
    [switch]$Push
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

$status = git status --porcelain
if ($status) {
    throw "Working tree is not clean. Commit or stash your changes before syncing upstream."
}

$currentBranch = (git branch --show-current).Trim()
if ($currentBranch -ne "min") {
    Write-Host "Switching to branch 'min'..." -ForegroundColor Yellow
    git checkout min
}

Write-Host "[1/4] Fetching upstream zen-browser/desktop (dev)..." -ForegroundColor Cyan
git fetch upstream dev

Write-Host "[2/4] Updating clean upstream mirror branch 'dev'..." -ForegroundColor Cyan
git branch -f dev upstream/dev

Write-Host "[3/4] Merging upstream/dev into 'min' (preferring upstream on touched upstream files)..." -ForegroundColor Cyan
git merge upstream/dev -X theirs --no-commit --no-ff
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Merge reported conflicts. Resetting known overlay target files to upstream/dev before re-applying fork/apply.py..."
    $overlayTargets = @(
        "surfer.json",
        "configs/common/mozconfig",
        "src/zen/common/jar.inc.mn",
        "src/zen/common/styles/zen-theme.css",
        "src/zen/common/ZenPreloadedScripts.js",
        "src/zen/settings/jar.inc.mn",
        "src/zen/settings/zen-settings-window.inc.xhtml",
        "src/zen/settings/zen-settings-window.css",
        "src/zen/library/zen-library.css",
        "src/zen/about/zen-about.css",
        "src/browser/themes/shared/preferences/zen-preferences.css",
        "locales/en-US",
        "prefs"
    )
    foreach ($t in $overlayTargets) {
        git checkout upstream/dev -- $t 2>$null
    }
}

Write-Host "[4/4] Re-applying Min Browser fork overlay..." -ForegroundColor Cyan
python fork/apply.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python fork/apply.py --check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

git add -A
$staged = git diff --cached --name-only
if (-not $staged) {
    Write-Host "Already up to date with upstream Zen Browser!" -ForegroundColor Green
    exit 0
}

$ffVer = (Get-Content surfer.json -Raw | ConvertFrom-Json).version.version
$zenVer = (Get-Content surfer.json -Raw | ConvertFrom-Json).brands.release.release.displayVersion
git commit -m "chore(sync): sync upstream Zen $zenVer (Firefox $ffVer) & reapply Min overlay"

if ($Push) {
    git push origin dev min
    Write-Host "[OK] Pushed synced 'dev' and 'min' branches to origin." -ForegroundColor Green
} else {
    Write-Host "[OK] Synced & committed locally. Run 'git push origin dev min' when ready." -ForegroundColor Green
}
