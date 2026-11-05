@echo off
cd /d "%~dp0"
where gh >nul 2>nul
if errorlevel 1 (
  echo Install GitHub CLI from cli.github.com first.
  pause
  exit /b 1
)
py -3 setup_tool.py
pause
