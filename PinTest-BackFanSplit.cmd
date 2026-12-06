@echo off
rem Pin test: run the back fan in FILTERED mode and check which outlet blows.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\BackFanSplit.ps1" -PinTest %*
pause
