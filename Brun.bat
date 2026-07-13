@echo off
REM e2 studio post-build: .hex → .s19 + merge bootloader
"%~dp0build_tool.exe" --post-build -p "%~1"
exit /b %ERRORLEVEL%
