@echo off
rem Runs govee_scenes.py with this tool's own Python, .venv.
rem Example:  scenes list
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo This tool has no Python environment of its own yet.
  echo Set it up once with the two commands under Setup in README.md.
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0govee_scenes.py" %*
