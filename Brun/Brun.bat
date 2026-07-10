@echo off
REM ============================================================
REM  Brun.bat -- e2 studio compatibility stub
REM
REM  Called by e2 studio post-build step:
REM    call ..\Build_Tool\Brun\Brun.bat ..\ ${ProjName}
REM
REM  Delegates to the Python post-build module.
REM  Default source: Debug\ (e2 studio output).
REM ============================================================

set "SCRIPT_DIR=%~dp0"
python "%SCRIPT_DIR%..\Soft\post_build.py" %1 %2
exit /b %ERRORLEVEL%
