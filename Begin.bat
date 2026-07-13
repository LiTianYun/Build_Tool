@echo off
"%~dp0build_tool.pyw" --timestamp -p "%~1"
exit /b %ERRORLEVEL%
