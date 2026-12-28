@echo off
chcp 65001 > nul 2>&1
setlocal DisableDelayedExpansion

set "NO_PAUSE=0"
for %%A in (%*) do if /I "%%~A"=="--nopause" set "NO_PAUSE=1"

for %%I in ("%~dp0..") do set "ROOT=%%~fI\"
set "SCRIPT_DIR=%~dp0"
cd /d "%ROOT%"

if exist "%ROOT%setup_workspace.bat" (
    call "%ROOT%setup_workspace.bat"
    if errorlevel 1 exit /b 1
)

echo ======================================================================
echo  [Log2Topic] Open Hierarchical Classification Review Dashboard
echo ======================================================================

call "%SCRIPT_DIR%resolve_python.bat"
if errorlevel 1 (
    if "%NO_PAUSE%"=="0" pause
    exit /b 1
)

if not "%NO_PAUSE%"=="1" goto interactive

set "STATE_PATH_FILE=%TEMP%\Log2Topic-state-%RANDOM%-%RANDOM%.txt"
%PYTHON_CMD% -c "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.path.insert(0, sys.argv[1]); from workspace_paths import resolve_workspace_dir, resolve_workspace_state_dir; print(resolve_workspace_state_dir(sys.argv[1], resolve_workspace_dir(sys.argv[1])))" "%ROOT%scripts" > "%STATE_PATH_FILE%"
if errorlevel 1 (
    del /q "%STATE_PATH_FILE%" 2>nul
    echo [ERROR] Could not resolve the workspace log directory.
    exit /b 1
)
set "STATE_DIR="
set /p "STATE_DIR=" < "%STATE_PATH_FILE%"
del /q "%STATE_PATH_FILE%"
if not defined STATE_DIR (
    echo [ERROR] The workspace log directory is empty.
    exit /b 1
)
set "REPORT_DIR=%STATE_DIR%\reports"
if not exist "%REPORT_DIR%" mkdir "%REPORT_DIR%"
if not exist "%REPORT_DIR%" (
    echo [ERROR] Could not create the workspace log directory.
    exit /b 1
)
echo.>> "%REPORT_DIR%\classification_review_dashboard.log"
echo ======================================================================>> "%REPORT_DIR%\classification_review_dashboard.log"
echo [%DATE% %TIME%] Starting classification review dashboard>> "%REPORT_DIR%\classification_review_dashboard.log"
%PYTHON_CMD% -u "%SCRIPT_DIR%classification_review_dashboard.py" %* >> "%REPORT_DIR%\classification_review_dashboard.log" 2>&1
if errorlevel 1 exit /b 1
exit /b 0

:interactive
%PYTHON_CMD% -u "%SCRIPT_DIR%classification_review_dashboard.py" %*
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to start the classification review dashboard.
    echo Check Classification_Rules.md and the console output above.
    echo.
    pause
    exit /b 1
)
exit /b 0
