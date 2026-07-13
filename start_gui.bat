@echo off
REM Launch RA BMU Build Tool GUI (double-click to open)
REM pythonw = no console window; start "" = detached, batch exits immediately
start "" pythonw "%~dp0Soft\ra_build_tool.pyw" 2>nul || start "" python "%~dp0Soft\ra_build_tool.pyw"
