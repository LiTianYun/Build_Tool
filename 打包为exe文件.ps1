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

# ---- 仅在 --clean 参数时清除缓存 ----
$doClean = $args -contains "--clean"
if ($doClean) {
    Write-Step "[Clean] PyInstaller cache"
    $distDir  = Join-Path $ProjectRoot "dist"
    $buildDir = Join-Path $ProjectRoot "build"
    $specFile = Join-Path $ProjectRoot "$AppName.spec"
    @($distDir, $buildDir) | ForEach-Object { if (Test-Path $_) { Remove-Item $_ -Recurse -Force } }
    if (Test-Path $specFile) { Remove-Item $specFile -Force }
    Write-OK "Cache cleaned"
}

# ---- Ensure out/ exists (don't delete existing files) ----
if (-not (Test-Path $OutDir)) { New-Item -Path $OutDir -ItemType Directory -Force | Out-Null }

# ---- PyInstaller: CLI exe (console, for AI agent) ----
Write-Step "[Build] CLI exe (console)"
Push-Location $SoftDir
try {
    & $PythonExe -m PyInstaller @(
        "build.py", "--onedir", "--name", $AppName, "--noconfirm",
        "--hidden-import", "config_manager",
        "--hidden-import", "gen_cmake",
        "--hidden-import", "gen_timestamp",
        "--hidden-import", "post_build",
        "--hidden-import", "build_worker"
    )
    if ($LASTEXITCODE -ne 0) { Write-Err "PyInstaller CLI failed" }
}
finally { Pop-Location }
Write-OK "CLI exe done"

# ---- PyInstaller: GUI exe (windowed, no console) ----
Write-Step "[Build] GUI exe (windowed)"
Push-Location $SoftDir
try {
    & $PythonExe -m PyInstaller @(
        "gui_entry.py", "--onedir", "--windowed", "--name", "$AppName-gui", "--noconfirm",
        "--hidden-import", "config_manager",
        "--hidden-import", "gen_cmake",
        "--hidden-import", "gen_timestamp",
        "--hidden-import", "post_build",
        "--hidden-import", "build_worker",
        "--hidden-import", "ra_build_tool",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtQuickWidgets",
        "--exclude-module", "PySide6.QtOpenGL",
        "--exclude-module", "PySide6.QtOpenGLWidgets",
        "--exclude-module", "PySide6.QtPdf",
        "--exclude-module", "PySide6.QtVirtualKeyboard",
        "--exclude-module", "PySide6.QtNetwork",
        "--exclude-module", "PySide6.QtSql",
        "--exclude-module", "PySide6.QtTest",
        "--exclude-module", "PySide6.QtXml",
        "--exclude-module", "PySide6.QtPrintSupport",
        "--exclude-module", "PySide6.QtSvgWidgets",
        "--exclude-module", "PySide6.QtSvg",
        "--exclude-module", "PySide6.QtDesigner",
        "--exclude-module", "PySide6.QtDBus",
        "--exclude-module", "PySide6.QtConcurrent",
        "--exclude-module", "PySide6.QtHelp",
        "--exclude-module", "PySide6.QtLocation",
        "--exclude-module", "PySide6.QtMultimedia",
        "--exclude-module", "PySide6.QtMultimediaWidgets",
        "--exclude-module", "PySide6.QtNfc",
        "--exclude-module", "PySide6.QtPositioning",
        "--exclude-module", "PySide6.QtSensors",
        "--exclude-module", "PySide6.QtSerialPort",
        "--exclude-module", "PySide6.QtTextToSpeech",
        "--exclude-module", "PySide6.QtWebChannel",
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebSockets",
        "--exclude-module", "PySide6.QtCharts",
        "--exclude-module", "PySide6.QtDataVisualization",
        "--exclude-module", "PySide6.QtAxContainer",
        "--exclude-module", "PySide6.Qt3DAnimation",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.Qt3DExtras",
        "--exclude-module", "PySide6.Qt3DInput",
        "--exclude-module", "PySide6.Qt3DLogic",
        "--exclude-module", "PySide6.Qt3DRender",
        "--exclude-module", "PySide6.QtBluetooth",
        "--exclude-module", "PySide6.QtNetworkAuth",
        "--exclude-module", "PySide6.QtStateMachine",
        "--exclude-module", "PySide6.QtRemoteObjects",
        "--exclude-module", "PySide6.QtScxml"
    )
    if ($LASTEXITCODE -ne 0) { Write-Err "PyInstaller GUI failed" }
}
finally { Pop-Location }
Write-OK "GUI exe done"

# ---- Copy exes to out/ ----
Write-Step "[Copy] EXEs → out/Build_Tool/"
$distBase = Join-Path $SoftDir "dist"

# CLI exe (console, no PySide6)
$cliDist = Join-Path $distBase $AppName
if (Test-Path $cliDist) {
    Copy-Item -Path (Join-Path $cliDist "$AppName.exe") -Destination (Join-Path $OutDir "$AppName.exe") -Force
    Write-OK "build_tool.exe (CLI) copied"
} else { Write-Err "CLI exe not found" }

# GUI exe (windowed, no console — double-click to open)
$guiName = "$AppName-gui"
$guiDist = Join-Path $distBase $guiName
if (Test-Path $guiDist) {
    Copy-Item -Path (Join-Path $guiDist "$guiName.exe") -Destination (Join-Path $OutDir "$guiName.exe") -Force
    Write-OK "build_tool-gui.exe (GUI) copied"
}

# Shared _internal/ from GUI exe (includes PySide6)
$outInternal = Join-Path $OutDir "_internal"
if (Test-Path $outInternal) { Remove-Item $outInternal -Recurse -Force }
if (Test-Path (Join-Path $guiDist "_internal")) {
    Copy-Item -Path (Join-Path $guiDist "_internal") -Destination $outInternal -Recurse -Force
    Write-OK "_internal/ copied (from GUI, includes PySide6)"
}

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

## Files
  build_tool.exe       = CLI (console, for AI agents/scripts)
  build_tool-gui.exe   = GUI (double-click, no console window)
  _internal/           = shared Python runtime + deps
  First run auto-generates config.ini in exe directory.
"@ | Set-Content -Path $README_PATH -Encoding UTF8
Write-OK "AI_README.md generated"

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
