@echo off
chcp 65001 > nul 2>&1
setlocal DisableDelayedExpansion

for %%I in ("%~dp0..") do set "ROOT=%%~fI\"
set "SCRIPT_DIR=%~dp0"
cd /d "%ROOT%"

if exist "%ROOT%setup_workspace.bat" (
    call "%ROOT%setup_workspace.bat"
    if errorlevel 1 exit /b 1
)

set "NO_PAUSE="
set "SYNC_ARGS="
:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="--nopause" goto no_pause_arg
set SYNC_ARGS=%SYNC_ARGS% %1
goto next_arg
:no_pause_arg
set "NO_PAUSE=1"
:next_arg
shift
goto parse_args
:args_done

echo ======================================================================
echo  [Log2Topic] Fast Daily Note Sync - Optional Notion Integration
echo  Execution Time: %date% %time%
echo ======================================================================

call "%SCRIPT_DIR%resolve_python.bat"
if errorlevel 1 exit /b 1

%PYTHON_CMD% -u "%SCRIPT_DIR%sync_to_notion.py" --daily-only %SYNC_ARGS%
if errorlevel 1 (
    echo [ERROR] Optional Notion Daily sync failed.
    if not defined NO_PAUSE pause
    exit /b 1
)

echo ======================================================================
echo  [SUCCESS] Optional Notion Daily sync completed.
echo ======================================================================
if not defined NO_PAUSE pause
exit /b 0
