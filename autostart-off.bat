@echo off
rem Stops the scene board from starting by itself when you sign in to Windows.
rem It removes the one shortcut autostart-on.bat added, and nothing else.
rem A board that is running now keeps running until its window is closed.
setlocal
set "BOARD_LINK=Bedroom lamps - scene board.lnk"
title Bedroom lamps - start at sign-in
powershell -NoProfile -Command "$ErrorActionPreference = 'Stop'; $link = Join-Path ([Environment]::GetFolderPath('Startup')) $env:BOARD_LINK; if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link; Write-Host ('Removed: ' + $link); Write-Host 'The scene board no longer starts by itself. Start it with start-board.bat.' } else { Write-Host 'The scene board was not set to start at sign-in. Nothing was changed.' }"
if errorlevel 1 echo The shortcut could not be removed.
echo.
echo Press any key to close this window.
pause >nul
endlocal
