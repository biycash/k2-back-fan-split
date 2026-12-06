@echo off
rem Remove back_fan_split (stock: both rear fans run together).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\BackFanSplit.ps1" -Uninstall %*
pause
