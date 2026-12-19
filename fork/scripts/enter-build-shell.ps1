<#
.SYNOPSIS
  Activates Min Browser's isolated `.build-env\` environment ONLY for the current shell
  (or launches MozillaBuild bash with `-Bash`), keeping drive C: and Windows PATH clean.

.EXAMPLE
  .\fork\scripts\enter-build-shell.ps1
  .\fork\scripts\enter-build-shell.ps1 -Bash
#>

[CmdletBinding()]
param(
    [switch]$Bash
)

$ErrorActionPreference = "Stop"

$RepoRoot     = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BuildEnv     = Join-Path $RepoRoot ".build-env"
$SevenZipDir  = Join-Path $BuildEnv "7zip"
$MozBuild     = Join-Path $BuildEnv "mozilla-build"
$SccacheDir   = Join-Path $BuildEnv "sccache"
$SccacheCache = Join-Path $SccacheDir "cache"
$MozState     = Join-Path $BuildEnv "mozbuild"
$TmpDir       = Join-Path $BuildEnv "tmp"

if (-not (Test-Path $BuildEnv)) {
    throw ".build-env not found at $BuildEnv. Run '.\fork\scripts\setup-local-env.ps1' first."
}

foreach ($d in @($SccacheCache, $MozState, $TmpDir)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
}

# Scoped environment variables (disappear automatically when this shell exits)
$env:MOZILLABUILD        = $MozBuild
$env:MOZBUILD_STATE_PATH = $MozState
$env:SCCACHE_DIR         = $SccacheCache
$env:SCCACHE_CACHE_SIZE  = "10G"
$env:SCCACHE_GHA_ENABLED = "true"
$env:SURFER_COMPAT       = "x86_64"
$env:ZEN_DISABLE_LTO     = "1"
$env:ZEN_GA_DISABLE_PGO  = "1"
$env:TEMP                = $TmpDir
$env:TMP                 = $TmpDir

$extraPaths = @(
    $SevenZipDir,
    $SccacheDir,
    (Join-Path $MozBuild "bin"),
    (Join-Path $MozBuild "msys2\usr\bin")
) | Where-Object { Test-Path $_ }

$env:PATH = ($extraPaths -join ";") + ";" + $env:PATH

Set-Location $RepoRoot

Write-Host "=== Min Browser Scoped Build Shell Active ===" -ForegroundColor Cyan
Write-Host "  MOZBUILD_STATE_PATH = $env:MOZBUILD_STATE_PATH"
Write-Host "  SCCACHE_DIR         = $env:SCCACHE_DIR"
Write-Host "  TEMP / TMP          = $env:TEMP"
Write-Host "  SURFER_COMPAT       = $env:SURFER_COMPAT (LTO/PGO disabled for fast local builds)"
Write-Host ""
Write-Host "Common commands:" -ForegroundColor Yellow
Write-Host "  First build     : npm ci; npm run download; npm run import; npm run bootstrap; npm run build"
Write-Host "  Fast UI rebuild : python fork/apply.py; npm run build:ui; npm start"
Write-Host "  Package Win64   : npm run package"
Write-Host ""

if ($Bash) {
    $startShell = Join-Path $MozBuild "start-shell.bat"
    if (Test-Path $startShell) {
        & $startShell
    } else {
        $bashExe = Join-Path $MozBuild "msys2\usr\bin\bash.exe"
        if (-not (Test-Path $bashExe)) {
            throw "MozillaBuild bash not found at $bashExe"
        }
        & $bashExe --login -i
    }
}
