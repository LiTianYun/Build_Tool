@echo off
cd /d "%~dp0.."
where build_tool.exe >nul 2>nul
if not errorlevel 1 (
    start "" build_tool.exe
    exit /b 0
)
if exist "C:\Program Files\Build_Tool\build_tool.exe" (
    start "" "C:\Program Files\Build_Tool\build_tool.exe"
    exit /b 0
)
echo [ERROR] Build_Tool not found. Please run the installer.
pause
exit /b 1
