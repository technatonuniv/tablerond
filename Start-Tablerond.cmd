@echo off
rem Double-click: open Tablerond in the browser (starts its server if needed).
where pwsh >nul 2>nul && (pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Tablerond.ps1" %*) || (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Tablerond.ps1" %*)
