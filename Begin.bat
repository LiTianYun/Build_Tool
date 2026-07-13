@echo off
REM e2 studio pre-build stub → Message.h timestamp
set "DIR=%~dp0"
if exist "%DIR%build_tool.exe" (
    "%DIR%build_tool.exe" --timestamp -p "%~1"
) else (
    python "%DIR%Soft\gen_timestamp.py" "%~1"
)
exit /b %ERRORLEVEL%
