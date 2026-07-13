@echo off
"%~dp0build_tool.pyw" --post-build -p "%~1"
exit /b %ERRORLEVEL%
