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
set "CLASSIFY_ARGS="
:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="--nopause" goto no_pause_arg
if /I "%~1"=="--no-persist-source-ids" goto classify_arg
if /I "%~1"=="--initialize-source-ids" goto classify_arg
set SYNC_ARGS=%SYNC_ARGS% %1
goto next_arg
:classify_arg
set CLASSIFY_ARGS=%CLASSIFY_ARGS% %1
goto next_arg
:no_pause_arg
set "NO_PAUSE=1"
:next_arg
shift
goto parse_args
:args_done

echo ======================================================================
echo  [Log2Topic] Update Local Notes and Sync Optional Notion Integration
echo  Execution Time: %date% %time%
echo ======================================================================

call "%SCRIPT_DIR%resolve_python.bat"
if errorlevel 1 exit /b 1

echo 1. Updating local Markdown research notes...
%PYTHON_CMD% -u "%SCRIPT_DIR%hierarchical_classifier.py" --production --output-dir Subject --review-dir Topic_Reviews --metadata-file organizer_metadata.json %CLASSIFY_ARGS%
if errorlevel 1 (
    echo [WARNING] Local update failed. Syncing original daily notes only.
    echo [WARNING] Generated notes and all cleanup will be skipped.
    %PYTHON_CMD% -u "%SCRIPT_DIR%sync_to_notion.py" %SYNC_ARGS% --classification-failed
    echo [PARTIAL FAILURE] Classification failed. See the sync report for original-note results.
    if not defined NO_PAUSE pause
    exit /b 1
)

echo 2. Syncing the optional Notion integration...
%PYTHON_CMD% -u "%SCRIPT_DIR%sync_to_notion.py" %SYNC_ARGS%
if errorlevel 1 (
    echo [ERROR] Optional Notion sync failed. Local files remain available.
    if not defined NO_PAUSE pause
    exit /b 1
)

echo ======================================================================
echo  [SUCCESS] Local update and optional Notion sync completed.
echo ======================================================================
if not defined NO_PAUSE pause
exit /b 0
