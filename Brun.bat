@echo off
REM e2 studio post-build stub → .hex→.s19 + merge bootloader
set "DIR=%~dp0"
if exist "%DIR%build_tool.exe" (
    "%DIR%build_tool.exe" --post-build -p "%~1"
) else (
    python "%DIR%Soft\post_build.py" "%~1" "%~2"
)
exit /b %ERRORLEVEL%
