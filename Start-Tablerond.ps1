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
# Take the first interpreter that is 3.14 or later; an older python on PATH is skipped, not used.
$candidates = @(
    @{ Name = 'python'; Prefix = @() },
    @{ Name = 'python3'; Prefix = @() },
    @{ Name = 'py'; Prefix = @('-3.14') }
)
$python = $null
$prefix = @()
foreach ($candidate in $candidates) {
    $cmd = Get-Command $candidate.Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $cmd) { continue }
    $probe = $candidate.Prefix + @('-I', '-c', 'import sys; sys.exit(sys.version_info < (3, 14))')
    & $cmd.Source @probe 2>$null
    if ($LASTEXITCODE -eq 0) {
        $python = $cmd.Source
        $prefix = $candidate.Prefix
        break
    }
}
if (-not $python) {
    Write-Host 'Python 3.14+ was not found in PATH. Install it from https://www.python.org/downloads/' -ForegroundColor Red
    Read-Host 'Press Enter to close'
    exit 1
}
$arguments = $prefix + @('-I', "`"$(Join-Path $PSScriptRoot 'run.py')`"", '--open')
if ($Project) { $arguments += @('--project', "`"$Project`"") }
if ($Port) { $arguments += @('--port', $Port) }
if ($Demo) { $arguments += '--demo' }
Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -WindowStyle Minimized
