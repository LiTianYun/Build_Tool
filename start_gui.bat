@echo off
REM ============================================================
REM  start_gui.bat -- Launch RA BMU Build Tool GUI
REM
REM  Double-click to open the PySide6 configuration & build GUI.
REM ============================================================

set "SCRIPT_DIR=%~dp0"
python "%SCRIPT_DIR%Soft\ra_build_tool.pyw"
pause
