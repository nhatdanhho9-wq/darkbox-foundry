<#
.SYNOPSIS
  1-Command Single-Device Android / Emulator ADB Bridge Launcher (Windows PowerShell).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\contrib\bridges\adb_bridge.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\contrib\bridges\adb_bridge.ps1 -BindLan -Serial emulator-5554
#>
[CmdletBinding()]
param(
    [string]$Serial = "",
    [int]$Port = 8927,
    [switch]$BindLan
)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PyScript = Join-Path $ScriptDir "adb_bridge.py"
$PyCmd = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
$PyArgs = @()
if ($PyCmd -eq "py") { $PyArgs += "-3" }
$PyArgs += @($PyScript, "--port", "$Port")
if ($BindLan) { $PyArgs += @("--host", "0.0.0.0") }
if ($Serial) { $PyArgs += @("--serial", $Serial) }

& $PyCmd @PyArgs
exit $LASTEXITCODE
