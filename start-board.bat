@echo off
rem Starts the scene board with this tool's own Python, .venv.
rem Leave this window open while you use the board.
cd /d "%~dp0"
title Bedroom lamps - scene board
if not exist ".venv\Scripts\python.exe" (
  echo This tool has no Python environment of its own yet.
  echo Set it up once with the two commands under Setup in README.md.
  echo.
  echo Press any key to close this window.
  pause >nul
  exit /b 1
)
".venv\Scripts\python.exe" scene_board.py
echo.
echo The board has stopped. Press any key to close this window.
pause >nul
