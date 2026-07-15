@echo off
set "PROJ=%~1"
if "%PROJ:~-1%"=="\" set "PROJ=%PROJ:~0,-1%"
where build_tool.exe >nul 2>nul
if not errorlevel 1 (
    build_tool.exe --post-build -p "%PROJ%"
    exit /b 0
)
if exist "C:\Program Files\Build_Tool\build_tool.exe" (
    "C:\Program Files\Build_Tool\build_tool.exe" --post-build -p "%PROJ%"
    exit /b 0
)
exit /b 0
