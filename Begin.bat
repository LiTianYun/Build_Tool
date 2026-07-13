@echo off
REM e2 studio pre-build: update Message.h timestamp
"%~dp0build_tool.exe" --timestamp -p "%~1"
exit /b %ERRORLEVEL%
