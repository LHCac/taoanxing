@echo off
rem AQUA ETERNAL V1 - Windows one-click launcher (double-click me)
rem Optional argument: open / preview / final / 360 / rebuild
title AQUA ETERNAL
if not exist "%~dp0tools\launcher.ps1" (
  echo Please extract the whole ZIP file first, then run this file again.
  pause
  exit /b 1
)
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\launcher.ps1" %*
if errorlevel 1 pause
