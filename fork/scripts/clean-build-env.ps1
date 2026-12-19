<#
.SYNOPSIS
  Cleanly deletes 100% of Min Browser's local build toolchain & caches (`.build-env\`).

.PARAMETER IncludeEngine
  Also removes `engine/`, `dist/`, `.surfer/`, and `node_modules/` to reclaim ~30-50 GB
  (useful if you switch exclusively to GitHub Actions builds).
#>

[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$IncludeEngine
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BuildEnv = Join-Path $RepoRoot ".build-env"

Write-Host "=== Min Browser — Clean Local Build Environment ===" -ForegroundColor Cyan

# Stop sccache server cleanly so executables/caches are not file-locked
$sccacheExe = Join-Path $BuildEnv "sccache\sccache.exe"
if (Test-Path $sccacheExe) {
    Write-Host "Stopping sccache server..."
    & $sccacheExe --stop-server 2>$null | Out-Null
}

# Run NSIS uninstaller silently if MozillaBuild was installed via NSIS instead of 7-Zip
$mozUninst = Join-Path $BuildEnv "mozilla-build\uninstall.exe"
if (Test-Path $mozUninst) {
    Write-Host "Cleaning MozillaBuild uninstaller entry..."
    Start-Process -FilePath $mozUninst -ArgumentList "/S" -Wait -ErrorAction SilentlyContinue
}

if (Test-Path $BuildEnv) {
    if ($PSCmdlet.ShouldProcess($BuildEnv, "Remove-Item -Recurse -Force")) {
        Write-Host "Removing $BuildEnv ..." -ForegroundColor Yellow
        Remove-Item -LiteralPath $BuildEnv -Recurse -Force
        Write-Host "[OK] Removed .build-env completely." -ForegroundColor Green
    }
} else {
    Write-Host "[INFO] .build-env does not exist (already clean)."
}

if ($IncludeEngine) {
    foreach ($rel in @("engine", "dist", ".surfer", "node_modules")) {
        $target = Join-Path $RepoRoot $rel
        if (Test-Path $target) {
            if ($PSCmdlet.ShouldProcess($target, "Remove-Item -Recurse -Force")) {
                Write-Host "Removing $target ..." -ForegroundColor Yellow
                Remove-Item -LiteralPath $target -Recurse -Force
                Write-Host "[OK] Removed $rel." -ForegroundColor Green
            }
        }
    }
}

Write-Host "Done. Your repo and fork/ customizations remain untouched." -ForegroundColor Green
