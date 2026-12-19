<#
.SYNOPSIS
  Prepares a 100% self-contained, removable local build toolchain for Min Browser
  inside D:\Application\Min\.build-env\ (MozillaBuild + sccache + mozbuild state + tmp).

.DESCRIPTION
  - Does NOT pollute drive C:
  - Does NOT modify Windows System/User PATH or global environment variables
  - Everything is isolated in a single `.build-env` folder that you can delete anytime
    by running `.\fork\scripts\clean-build-env.ps1` (or manually deleting `.build-env`).
#>

[CmdletBinding()]
param(
    [switch]$ForceRedownload
)

$ErrorActionPreference = "Stop"

$RepoRoot   = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BuildEnv   = Join-Path $RepoRoot ".build-env"
$MozBuild   = Join-Path $BuildEnv "mozilla-build"
$SccacheDir = Join-Path $BuildEnv "sccache"
$SccacheBin = Join-Path $SccacheDir "sccache.exe"
$SccacheCache = Join-Path $SccacheDir "cache"
$MozState   = Join-Path $BuildEnv "mozbuild"
$TmpDir     = Join-Path $BuildEnv "tmp"
$DownloadDir = Join-Path $BuildEnv "downloads"

Write-Host "=== Min Browser — Self-Contained Local Build Setup ===" -ForegroundColor Cyan
Write-Host "Repo root : $RepoRoot"
Write-Host "Build env : $BuildEnv (100% removable single folder)"
Write-Host ""

# 1. Create isolated directory tree on D:
foreach ($dir in @($BuildEnv, $SccacheDir, $SccacheCache, $MozState, $TmpDir, $DownloadDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

# 2. Verify core prerequisites
Write-Host "[1/4] Checking prerequisites..." -ForegroundColor Yellow
foreach ($tool in @("git", "node", "npm", "python", "rustc", "cargo")) {
    $cmd = Get-Command $tool -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host "  [OK] $tool -> $($cmd.Source)" -ForegroundColor Green
    } else {
        Write-Warning "  [MISSING] $tool was not found in PATH."
    }
}

# Check Visual Studio C++ workload via vswhere
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (Test-Path $vswhere) {
    $vsPath = & $vswhere -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($vsPath) {
        Write-Host "  [OK] Visual Studio C++ -> $vsPath" -ForegroundColor Green
    } else {
        Write-Warning "  [WARN] Visual Studio found, but 'Desktop development with C++' workload was not detected."
        Write-Host "         Install 'Desktop development with C++' + Windows SDK in Visual Studio Installer before running 'npm run build'."
    }
} else {
    Write-Warning "  [WARN] vswhere.exe not found. Make sure Visual Studio (Desktop development with C++) is installed."
}

# Check Rust toolchain channel from rust-toolchain.toml
$rustToml = Join-Path $RepoRoot "rust-toolchain.toml"
if (Test-Path $rustToml) {
    $tomlText = Get-Content $rustToml -Raw
    if ($tomlText -match 'channel\s*=\s*"([^"]+)"') {
        $reqRust = $Matches[1]
        Write-Host "  [INFO] Upstream rust-toolchain.toml requests Rust $reqRust (rustup will auto-select or install when building)."
    }
}

# 3. Install portable sccache into .build-env\sccache\
Write-Host ""
Write-Host "[2/4] Setting up portable sccache in $SccacheDir ..." -ForegroundColor Yellow
if ($ForceRedownload -or -not (Test-Path $SccacheBin)) {
    $headers = @{ "User-Agent" = "min-browser-setup" }
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/mozilla/sccache/releases/latest" -Headers $headers
    $asset = $release.assets | Where-Object { $_.name -match 'x86_64-pc-windows-msvc\.tar\.gz$' } | Select-Object -First 1
    if (-not $asset) {
        throw "Could not find Windows x86_64 sccache asset in latest release."
    }
    $archive = Join-Path $DownloadDir $asset.name
    Write-Host "  Downloading $($asset.name) ..."
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $archive -UseBasicParsing

    $extractTmp = Join-Path $DownloadDir "sccache-extract"
    if (Test-Path $extractTmp) { Remove-Item $extractTmp -Recurse -Force }
    New-Item -ItemType Directory -Path $extractTmp -Force | Out-Null
    & tar -xzf $archive -C $extractTmp
    $foundExe = Get-ChildItem -Path $extractTmp -Filter "sccache.exe" -Recurse | Select-Object -First 1
    if (-not $foundExe) {
        throw "Failed to locate sccache.exe after extraction."
    }
    Copy-Item $foundExe.FullName $SccacheBin -Force
    Remove-Item $extractTmp -Recurse -Force
    Remove-Item $archive -Force
    Write-Host "  [OK] sccache installed at $SccacheBin" -ForegroundColor Green
} else {
    Write-Host "  [OK] sccache already present at $SccacheBin" -ForegroundColor Green
}

# 4. Install MozillaBuild into .build-env\mozilla-build\
Write-Host ""
Write-Host "[3/4] Setting up MozillaBuild in $MozBuild ..." -ForegroundColor Yellow
$bashExe = Join-Path $MozBuild "msys2\usr\bin\bash.exe"
if ($ForceRedownload -or -not (Test-Path $bashExe)) {
    $mozUrl = "https://ftp.mozilla.org/pub/mozilla/libraries/win32/MozillaBuildSetup-Latest.exe"
    $installer = Join-Path $DownloadDir "MozillaBuildSetup-Latest.exe"
    Write-Host "  Downloading MozillaBuildSetup-Latest.exe ..."
    Invoke-WebRequest -Uri $mozUrl -OutFile $installer -UseBasicParsing

    # Prefer pure 7-Zip extraction (zero Windows registry entries) if 7z is installed;
    # otherwise use NSIS silent install directly into .build-env\mozilla-build
    $sevenZip = Get-Command 7z -ErrorAction SilentlyContinue
    if (-not $sevenZip -and (Test-Path "$env:ProgramFiles\7-Zip\7z.exe")) {
        $sevenZip = Get-Item "$env:ProgramFiles\7-Zip\7z.exe"
    }

    if (Test-Path $MozBuild) { Remove-Item $MozBuild -Recurse -Force }
    New-Item -ItemType Directory -Path $MozBuild -Force | Out-Null

    if ($sevenZip) {
        Write-Host "  Extracting MozillaBuild purely via 7-Zip (zero registry footprint)..."
        & $sevenZip.FullName x $installer "-o$MozBuild" -y | Out-Null
    } else {
        Write-Host "  Installing MozillaBuild silently to $MozBuild ..."
        # Note: NSIS requires /D=path to be the last unquoted argument
        $proc = Start-Process -FilePath $installer -ArgumentList "/S /D=$MozBuild" -Wait -PassThru
        if ($proc.ExitCode -ne 0) {
            throw "MozillaBuild silent install exited with code $($proc.ExitCode)."
        }
    }

    Remove-Item $installer -Force -ErrorAction SilentlyContinue

    if (-not (Test-Path $bashExe)) {
        Write-Warning "  Expected bash.exe not found at $bashExe. Check contents of $MozBuild."
    } else {
        Write-Host "  [OK] MozillaBuild ready at $MozBuild" -ForegroundColor Green
    }
} else {
    Write-Host "  [OK] MozillaBuild already present at $MozBuild" -ForegroundColor Green
}

# 5. Clean download scratch folder & verify fork overlay
Write-Host ""
Write-Host "[4/4] Verifying Min Browser fork overlay..." -ForegroundColor Yellow
Remove-Item $DownloadDir -Recurse -Force -ErrorAction SilentlyContinue
& python (Join-Path $RepoRoot "fork\apply.py") --check

Write-Host ""
Write-Host "=== Setup Complete! ===" -ForegroundColor Green
Write-Host "All local build tools & caches are isolated inside:" -ForegroundColor Cyan
Write-Host "  $BuildEnv"
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Open scoped build shell : .\fork\scripts\enter-build-shell.ps1"
Write-Host "  2. First full build        : npm ci ; npm run init ; npm run build"
Write-Host "  3. Fast UI/CSS/JS iteration: python fork/apply.py ; npm run build:ui ; npm start"
Write-Host "  4. Remove everything later : .\fork\scripts\clean-build-env.ps1"
