@echo off
setlocal
call "%~dp0scripts\resolve_python.bat"
if errorlevel 1 exit /b 1
%PYTHON_CMD% -B -u "%~dp0log2topic.py" %*
exit /b %ERRORLEVEL%
