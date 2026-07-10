@echo off
REM ============================================================
REM  Begin.bat -- e2 studio compatibility stub
REM
REM  Called by e2 studio pre-build step:
REM    call ..\Build_Tool\Brun\Begin.bat ..\ ${ProjName}
REM
REM  Delegates to the Python timestamp module.
REM ============================================================

set "SCRIPT_DIR=%~dp0"
python "%SCRIPT_DIR%..\Soft\gen_timestamp.py" %1
exit /b %ERRORLEVEL%
