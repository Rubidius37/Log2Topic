@echo off
chcp 65001 > nul 2>&1
setlocal

set "ROOT=%~dp0.."
set "SCRIPT_DIR=%~dp0"
cd /d "%ROOT%"

set "NO_PAUSE="
for %%A in (%*) do (
    if /I "%%~A"=="--nopause" set "NO_PAUSE=1"
)

call "%SCRIPT_DIR%resolve_python.bat"
if errorlevel 1 exit /b 1

%PYTHON_CMD% -u "%ROOT%\log2topic.py" rebuild %*
set "REBUILD_EXIT_CODE=%ERRORLEVEL%"
if not "%REBUILD_EXIT_CODE%"=="0" (
    echo [ERROR] Source ID rebuild failed.
    if not defined NO_PAUSE pause
    exit /b %REBUILD_EXIT_CODE%
)
if not defined NO_PAUSE pause
exit /b 0
