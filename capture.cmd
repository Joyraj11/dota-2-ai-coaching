@echo off
setlocal
set "KIT=%~dp0"
set "READY=%KIT%.venv\kit-ready-0.1.0"
if exist "%READY%" goto run

set "PYTHON=py -3"
%PYTHON% -c "" >nul 2>nul || set "PYTHON=python"
%PYTHON% -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul
if errorlevel 1 (
  echo Python 3.12 or newer is needed. Install it from https://www.python.org/downloads/windows/
  echo Then open a new PowerShell window and try again.
  exit /b 1
)
echo First run: preparing the kit. This needs an internet connection.
%PYTHON% -m venv "%KIT%.venv" || exit /b 1
"%KIT%.venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e "%KIT%." || exit /b 1
type nul > "%READY%"

:run
"%KIT%.venv\Scripts\python.exe" -m capture_kit %*
exit /b %ERRORLEVEL%
