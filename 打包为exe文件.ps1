<#
.SYNOPSIS
    Build_Tool — PyInstaller 打包脚本 (单 exe, GUI+CLI 双模式)
.DESCRIPTION
    将 Soft/*.py 打包为单文件 EXE, 输出到 out/Build_Tool/
    双击 = GUI  /  命令行参数 = CLI (AI agent)
#>

$ProjectRoot = $PSScriptRoot
$SoftDir     = Join-Path $ProjectRoot "Soft"
$OutDir      = Join-Path (Join-Path $ProjectRoot "out") "Build_Tool"
$AppName     = "build_tool"

function Write-Step { param($msg) Write-Host "`n$msg" -ForegroundColor Cyan }
function Write-OK   { param($msg) Write-Host "  $msg" -ForegroundColor Green }
function Write-Err  { param($msg) Write-Host "[ERROR] $msg" -ForegroundColor Red; exit 1 }
function Write-Info { param($msg) Write-Host "  $msg" -ForegroundColor Gray }

$ErrorActionPreference = "Stop"
$doClean = $args -contains "--clean"

# ---- Python ----
Write-Step "[1/5] Python"
$PythonCandidates = @(
    "$env:LOCALAPPDATA\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
)
$PythonExe = $null
foreach ($c in $PythonCandidates) { if (Test-Path $c) { $PythonExe = $c; break } }
if (-not $PythonExe) { $PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $PythonExe) { Write-Err "Python not found" }
Write-OK $PythonExe

# ---- PyInstaller ----
Write-Step "[2/5] PyInstaller"
& $PythonExe -m PyInstaller --version 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { & $PythonExe -m pip install pyinstaller }
Write-OK "ready"

# ---- Clean cache ----
if ($doClean) {
    Write-Step "[Clean]"
    @("dist","build") | ForEach-Object {
        $p = Join-Path $ProjectRoot $_
        if (Test-Path $p) { Remove-Item $p -Recurse -Force }
    }
    Remove-Item (Join-Path $ProjectRoot "$AppName.spec") -Force -ErrorAction SilentlyContinue
}
if (-not (Test-Path $OutDir)) { New-Item $OutDir -ItemType Directory -Force | Out-Null }

# ---- PyInstaller build ----
Write-Step "[3/5] Build (--onefile --windowed)"
Push-Location $SoftDir
try {
    & $PythonExe -m PyInstaller @(
        "gui_entry.py", "--onefile", "--windowed", "--name", $AppName, "--noconfirm",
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
    if ($LASTEXITCODE -ne 0) { Write-Err "PyInstaller failed" }
}
finally { Pop-Location }
Write-OK "done"

# ---- Copy exe ----
Write-Step "[4/5] Copy exe"
$src = Join-Path (Join-Path $SoftDir "dist") "$AppName.exe"
if (Test-Path $src) {
    Copy-Item $src -Destination (Join-Path $OutDir "$AppName.exe") -Force
    $sz = [math]::Round((Get-Item $src).Length / 1MB, 2)
    Write-OK "build_tool.exe ($sz MB)"
} else { Write-Err "exe not found" }

# ---- Write AI_README ----
Write-Step "[5/5] AI_README"
@"
# build_tool.exe - AI Agent Interface

## Usage
  build_tool.exe [OPTIONS]

| Flag | Effect |
|------|--------|
| *(none / double-click)* | Launch GUI |
| --json | JSON output |
| --status | Toolchain + project state |
| --clean | Clean rebuild |
| --generate-only | Generate CMakeLists.txt only |
| --timestamp | Update Message.h only |
| --post-build | srec_cat .hex -> .s19 |
| -p <path> | Override project root |

## Exit Codes
  0 = Success / 1 = Build failed / 2 = Config error

## Auto-detection
  Tool auto-detects e2studio (.cproject) or Keil (.uvprojx).
  config.ini is auto-generated on first run.
  Keil projects invoke UV4.exe; e2studio uses CMake+GCC.
"@ | Set-Content -Path (Join-Path $OutDir "AI_README.md") -Encoding UTF8
Write-OK "AI_README.md"

# ---- Summary ----
Write-Host "`n========================================" -ForegroundColor Green
Write-Host "  BUILD SUCCESS" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host "  Output: $OutDir\" -ForegroundColor White
Get-ChildItem $OutDir | ForEach-Object { Write-Host "    $($_.Name)" -ForegroundColor Gray }
Write-Host ""
