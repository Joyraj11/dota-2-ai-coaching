@echo off
setlocal
set "KIT=%~dp0"
call "%KIT%capture.cmd" --version >nul || exit /b 1
if not exist "%KIT%.venv\bench-ready-0.1.0" (
  echo First run: installing the two capture libraries.
  "%KIT%.venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e "%KIT%.[bench]" || exit /b 1
  type nul > "%KIT%.venv\bench-ready-0.1.0"
)
"%KIT%.venv\Scripts\python.exe" "%KIT%tools\capture_benchmark.py" %*
exit /b %ERRORLEVEL%
