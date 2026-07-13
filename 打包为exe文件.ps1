<#
.SYNOPSIS
    Build_Tool — PyInstaller 打包脚本
.DESCRIPTION
    将 Soft/*.py 打包为单文件 EXE, 输出到 out/Build_Tool/
    config.ini/CMakeLists.txt/build/Message.h 在 exe 同目录自动生成
#>

$ProjectRoot = $PSScriptRoot
$SoftDir     = Join-Path $ProjectRoot "Soft"
$OutDir      = Join-Path (Join-Path $ProjectRoot "out") "Build_Tool"
$AppName     = "build_tool"

function Write-Step { param($msg) Write-Host ""; Write-Host $msg -ForegroundColor Cyan }
function Write-OK   { param($msg) Write-Host "  $msg" -ForegroundColor Green }
function Write-Err  { param($msg) Write-Host "[ERROR] $msg" -ForegroundColor Red; exit 1 }
function Write-Info { param($msg) Write-Host "  $msg" -ForegroundColor Gray }

$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "Build_Tool Pack"

# ---- Detect Python (prioritize 3.13) ----
Write-Step "[Check] Python"
$PythonCandidates = @(
    "$env:LOCALAPPDATA\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "C:\Program Files\Python313\python.exe"
)
$PythonExe = $null
foreach ($c in $PythonCandidates) {
    if (Test-Path $c) { $PythonExe = $c; break }
}
if (-not $PythonExe) {
    $PythonExe = (Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1).Source
}
if (-not $PythonExe) { Write-Err "Python not found" }
Write-OK "Python: $PythonExe"

# ---- Check PyInstaller ----
Write-Step "[Check] PyInstaller"
& $PythonExe -m PyInstaller --version 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Info "Installing PyInstaller..."
    & $PythonExe -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) { Write-Err "PyInstaller install failed" }
}
Write-OK "PyInstaller ready"

# ---- Clean ----
Write-Step "[Clean] Previous artifacts"
$distDir  = Join-Path $ProjectRoot "dist"
$buildDir = Join-Path $ProjectRoot "build"
$specFile = Join-Path $ProjectRoot "$AppName.spec"
@($distDir, $buildDir) | ForEach-Object { if (Test-Path $_) { Remove-Item $_ -Recurse -Force } }
if (Test-Path $specFile) { Remove-Item $specFile -Force }
if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
New-Item -Path $OutDir -ItemType Directory -Force | Out-Null
Write-OK "Cleaned"

# ---- PyInstaller: 单文件 EXE (CLI 入口) ----
Write-Step "[Build] PyInstaller --onefile"
Push-Location $SoftDir
try {
    $pyiArgs = @(
        "build.py", "--onefile", "--clean",
        "--name", $AppName,
        "--noconfirm",
        "--hidden-import", "config_manager",
        "--hidden-import", "gen_cmake",
        "--hidden-import", "gen_timestamp",
        "--hidden-import", "post_build",
        "--hidden-import", "build_worker",
        "--hidden-import", "ra_build_tool",
        "--collect-all", "PySide6",
        "--exclude-module", "config.ini"
    )
    & $PythonExe -m PyInstaller @pyiArgs
    if ($LASTEXITCODE -ne 0) { Write-Err "PyInstaller failed" }
}
finally { Pop-Location }
Write-OK "Build complete"

# ---- Copy EXE to out/ ----
Write-Step "[Copy] EXE → out/Build_Tool/"
$distPath = Join-Path $SoftDir "dist"
Copy-Item -Path (Join-Path $distPath "$AppName.exe") -Destination $OutDir -Force
Write-OK "EXE copied"

# ---- Copy srec_cat.exe to out/ ----
Write-Step "[Copy] srec_cat.exe"
Copy-Item -Path (Join-Path $SoftDir "srec_cat.exe") -Destination $OutDir -Force
Write-OK "srec_cat.exe copied"

# ---- Copy Begin.bat / Brun.bat (e2 studio stubs) ----
Write-Step "[Copy] e2 studio stubs"
$stubs = @("Begin.bat", "Brun.bat")
foreach ($s in $stubs) {
    $src = Join-Path $ProjectRoot $s
    if (Test-Path $src) { Copy-Item $src -Destination $OutDir -Force }
}
Write-OK "Stubs copied"

# ---- Write AI_README.md ----
Write-Step "[Generate] AI_README.md"
$README_PATH = Join-Path $OutDir "AI_README.md"
@"
# Build_Tool.exe - AI Agent Interface

## Usage
  build_tool.exe                         # Incremental build
  build_tool.exe --clean                 # Clean rebuild
  build_tool.exe --json                  # JSON output
  build_tool.exe --status                # Toolchain status
  build_tool.exe --status --json         # Status as JSON
  build_tool.exe --generate-only         # Only generate CMakeLists.txt
  build_tool.exe --timestamp             # Only update Message.h
  build_tool.exe --post-build            # Only run post-build (srec_cat)
  build_tool.exe -p <path>               # Override project root

## Exit Codes
  0 = Success
  1 = Build failed (compile/link error)
  2 = Config error (missing toolchain)

## JSON Output (--json)
  {"success":true,"exit_code":0,"warnings":8,"errors":0,"elapsed_ms":12345}

## Status Output (--status)
  {"project_root":"...","toolchain":{"arm_gcc":{"found":true}},"total_source_files":64}

## Auto-detection
  Tool auto-detects e2studio (.cproject) or Keil (.uvprojx) project type.
  config.ini is auto-generated on first run.
  For Keil projects, UV4.exe is invoked instead of CMake+GCC.
"@ | Set-Content -Path $README_PATH -Encoding UTF8
Write-OK "AI_README.md generated"

# ---- Cleanup PyInstaller temp files ----
Write-Step "[Cleanup] Temp files"
if (Test-Path $buildDir) { Remove-Item $buildDir -Recurse -Force }
if (Test-Path $distDir)  { Remove-Item $distDir  -Recurse -Force }
if (Test-Path $specFile) { Remove-Item $specFile -Force }
Write-OK "Temp files cleaned"

# ---- Summary ----
$exePath = Join-Path $OutDir "$AppName.exe"
$size = "N/A"
if (Test-Path $exePath) { $size = [math]::Round((Get-Item $exePath).Length / 1MB, 2).ToString() + " MB" }

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "  BUILD SUCCESS" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Size    : $size" -ForegroundColor White
Write-Host "  Output  : $OutDir\" -ForegroundColor White
Write-Host ""
Get-ChildItem $OutDir | ForEach-Object {
    Write-Host "    $($_.Name)" -ForegroundColor Gray
}
Write-Host ""
