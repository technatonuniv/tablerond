@echo off
rem Double-click: open CC-CHAT in the browser (starts its server if needed).
where pwsh >nul 2>nul && (pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-CC-Chat.ps1" %*) || (powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-CC-Chat.ps1" %*)
