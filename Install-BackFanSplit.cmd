@echo off
rem Install back_fan_split on a Creality K2 Pro (asks for IP and root password). Options: -UnfilteredPin PB1, -PrinterIp x.x.x.x
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\BackFanSplit.ps1"  %*
pause
