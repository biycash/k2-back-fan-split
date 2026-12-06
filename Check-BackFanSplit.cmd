@echo off
rem Show the back_fan_split state on the printer. Changes nothing.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\BackFanSplit.ps1" -Check %*
pause
