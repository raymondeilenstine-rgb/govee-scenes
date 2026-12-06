@echo off
rem Makes the scene board start by itself, in a minimized window, each time you
rem sign in to Windows. It adds one shortcut to your own Startup folder and
rem changes nothing else. autostart-off.bat removes it.
rem Starting the board sends nothing to the lamps.
setlocal
set "BOARD_FOLDER=%~dp0"
set "BOARD_START=%~dp0start-board.bat"
set "BOARD_LINK=Bedroom lamps - scene board.lnk"
title Bedroom lamps - start at sign-in
if not exist "%BOARD_START%" goto :nostart
if not exist "%~dp0.venv\Scripts\python.exe" goto :noenv
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $link = Join-Path ([Environment]::GetFolderPath('Startup')) $env:BOARD_LINK; $s = (New-Object -ComObject WScript.Shell).CreateShortcut($link); $s.TargetPath = $env:BOARD_START; $s.WorkingDirectory = $env:BOARD_FOLDER.TrimEnd('\'); $s.WindowStyle = 7; $s.Description = 'Starts the bedroom lamps scene board when you sign in'; $s.Save(); if (-not (Test-Path -LiteralPath $link)) { exit 1 }; Write-Host ('Added: ' + $link)"
if errorlevel 1 goto :failed
echo.
echo The scene board now starts by itself each time you sign in to Windows,
echo in a minimized window on the taskbar. Closing that window stops the board.
echo.
echo It has not been started now. If it is not already running, double-click
echo start-board.bat, or sign out and back in.
echo To undo this, double-click autostart-off.bat.
goto :done
:nostart
echo start-board.bat is not beside this file, so there is nothing to start.
echo Nothing was changed.
goto :done
:noenv
echo This tool has no Python environment of its own yet, so the board could
echo not start. Set it up once with the two commands under Setup in README.md,
echo then run this again. Nothing was changed.
goto :done
:failed
echo.
echo The shortcut could not be added. Nothing was changed.
:done
echo.
echo Press any key to close this window.
pause >nul
endlocal
