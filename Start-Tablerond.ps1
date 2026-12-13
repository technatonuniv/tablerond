<#
.SYNOPSIS
  Opens Tablerond in the browser; starts its server in a minimized window when it is not running.
.EXAMPLE
  .\Start-Tablerond.ps1
.EXAMPLE
  .\Start-Tablerond.ps1 -Project C:\code\my-app
.EXAMPLE
  .\Start-Tablerond.ps1 -Demo
#>
param(
    [string]$Project,
    [int]$Port,
    [switch]$Demo
)
$ErrorActionPreference = 'Stop'
$python = foreach ($name in 'python', 'python3', 'py') {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { $cmd.Source; break }
}
if (-not $python) {
    Write-Host 'Python 3.11+ was not found in PATH. Install it from https://www.python.org/downloads/' -ForegroundColor Red
    Read-Host 'Press Enter to close'
    exit 1
}
$arguments = @('-I', "`"$(Join-Path $PSScriptRoot 'tablerond.py')`"", '--open')
if ($Project) { $arguments += @('--project', "`"$Project`"") }
if ($Port) { $arguments += @('--port', $Port) }
if ($Demo) { $arguments += '--demo' }
Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -WindowStyle Minimized
