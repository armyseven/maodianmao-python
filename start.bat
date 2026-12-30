@echo off
rem PyLearn Windows launcher. Real logic lives in start.ps1.
rem Keep this file ASCII-only: cmd.exe mangles UTF-8 Chinese in .bat files.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
if errorlevel 1 pause
