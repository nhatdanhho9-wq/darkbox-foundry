<#
.SYNOPSIS
  1-Command DarkBox Foundry Windows Sandbox Bridge (Zero external dependencies).
.DESCRIPTION
  Exposes a lightweight Bearer-authenticated HTTP bridge with WorkingDirectory set to
  `$env:USERPROFILE\darkbox-win-sandbox` by default so DarkBox Foundry (Local, Docker via
  host.docker.internal, or remote SSH/KVM over a trusted private LAN/Tailscale) can verify
  Windows installers, PowerShell scripts, winget, Python, or Node builds.
  TRUST BOUNDARY: Commands execute under the current Windows user account (NOT an OS
  AppContainer/VM sandbox) and `-BindLan` uses cleartext HTTP. Bind only on localhost or
  a trusted private LAN / Tailscale network, and rotate/protect the Bearer token.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\contrib\bridges\win_sandbox_bridge.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\contrib\bridges\win_sandbox_bridge.ps1 -BindLan -Port 8925
#>
[CmdletBinding()]
param(
    [int]$Port = 8925,
    [switch]$BindLan,
    [string]$SandboxDir = (Join-Path $env:USERPROFILE "darkbox-win-sandbox"),
    [string]$Token = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($Port -lt 1024 -or $Port -gt 65535) {
    throw "Port must be between 1024 and 65535."
}

New-Item -ItemType Directory -Force -Path $SandboxDir | Out-Null
$SandboxResolved = (Resolve-Path $SandboxDir).Path

if (-not $Token) {
    $bytes = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $Token = [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_').TrimEnd('=')
}

function Test-ToolCmd([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Test-FixedTimeEquals([string]$Left, [string]$Right) {
    $a = [System.Text.Encoding]::UTF8.GetBytes([string]$Left)
    $b = [System.Text.Encoding]::UTF8.GetBytes([string]$Right)
    $diff = $a.Length -bxor $b.Length
    $maxLen = [Math]::Max($a.Length, $b.Length)
    for ($i = 0; $i -lt $maxLen; $i++) {
        $va = if ($i -lt $a.Length) { $a[$i] } else { 0 }
        $vb = if ($i -lt $b.Length) { $b[$i] } else { 0 }
        $diff = $diff -bor ($va -bxor $vb)
    }
    return ($diff -eq 0)
}

function Get-PrimaryLanIp {
    try {
        $ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
            Select-Object -First 1 -ExpandProperty IPAddress
        if ($ip) { return $ip }
    } catch {}
    return "127.0.0.1"
}

$Prefix = if ($BindLan) { "http://+:$Port/" } else { "http://127.0.0.1:$Port/" }
$LanIp = Get-PrimaryLanIp

$Listener = New-Object System.Net.HttpListener
$Listener.Prefixes.Add($Prefix)
try {
    $Listener.Start()
} catch {
    Write-Host ""
    Write-Host "[ERROR] Could not bind $Prefix : $($_.Exception.Message)" -ForegroundColor Red
    if ($BindLan) {
        Write-Host "Tip: For -BindLan on Windows, run PowerShell as Administrator once (or omit -BindLan for local/Docker):" -ForegroundColor Yellow
        Write-Host "  netsh http add urlacl url=http://+:$Port/ user=$env:USERNAME" -ForegroundColor Cyan
        Write-Host "  netsh advfirewall firewall add rule name=""DarkBox Win Bridge $Port"" dir=in action=allow protocol=TCP localport=$Port" -ForegroundColor Cyan
    }
    exit 1
}

$HealthUrl = if ($BindLan) { "http://$LanIp`:$Port/health" } else { "http://127.0.0.1:$Port/health" }
$DockerUrl = "http://host.docker.internal:$Port"

Write-Host ""
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host " DarkBox Foundry — Windows Sandbox Bridge READY" -ForegroundColor Green
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host " Listen      : $Prefix"
Write-Host " Work Dir    : $SandboxResolved (runs as user '$env:USERNAME'; use only on localhost/trusted LAN)"
Write-Host " Bearer Token: $Token" -ForegroundColor Yellow
Write-Host ""
Write-Host " Paste into DarkBox Web HUD -> '+ Attach Tool / Device' (+ Gan cong cu):" -ForegroundColor Green
Write-Host "   Name       : windows-sandbox-bridge"
Write-Host "   Kind       : http"
Write-Host "   Endpoint   : $HealthUrl"
Write-Host "   Usage hint : POST /run with Authorization: Bearer <token> and JSON {`"cmd`":`"...`",`"timeout`":60}. Docker URL: $DockerUrl"
Write-Host ""
Write-Host " Quick check : curl -s $HealthUrl"
Write-Host " Press Ctrl+C to stop cleanly." -ForegroundColor DarkGray
Write-Host "=================================================================" -ForegroundColor Cyan

function Write-JsonResponse($Response, [int]$StatusCode, $Obj) {
    $json = $Obj | ConvertTo-Json -Depth 6 -Compress
    $buf = [System.Text.Encoding]::UTF8.GetBytes($json)
    $Response.StatusCode = $StatusCode
    $Response.ContentType = "application/json; charset=utf-8"
    $Response.ContentLength64 = $buf.Length
    $Response.OutputStream.Write($buf, 0, $buf.Length)
    $Response.OutputStream.Close()
}

try {
    while ($Listener.IsListening) {
        $ctx = $Listener.GetContext()
        $req = $ctx.Request
        $res = $ctx.Response
        try {
            $path = $req.Url.AbsolutePath.TrimEnd('/')
            if (-not $path) { $path = "/" }

            if ($req.HttpMethod -eq "GET" -and ($path -eq "/health" -or $path -eq "/")) {
                $info = @{
                    ok          = $true
                    bridge      = "darkbox-windows-sandbox"
                    os          = [System.Environment]::OSVersion.VersionString
                    sandbox_dir = $SandboxResolved
                    tools       = @{
                        powershell = Test-ToolCmd "powershell"
                        pwsh       = Test-ToolCmd "pwsh"
                        winget     = Test-ToolCmd "winget"
                        git        = Test-ToolCmd "git"
                        python     = (Test-ToolCmd "python") -or (Test-ToolCmd "py")
                        node       = Test-ToolCmd "node"
                        adb        = Test-ToolCmd "adb"
                    }
                }
                Write-JsonResponse $res 200 $info
                continue
            }

            if ($req.HttpMethod -eq "POST" -and $path -eq "/run") {
                $auth = [string]$req.Headers["Authorization"]
                if (-not (Test-FixedTimeEquals $auth "Bearer $Token")) {
                    Write-JsonResponse $res 401 @{ ok = $false; error = "Missing or invalid Bearer token." }
                    continue
                }
                $reader = New-Object System.IO.StreamReader($req.InputStream, [System.Text.Encoding]::UTF8)
                $rawBody = $reader.ReadToEnd()
                $reader.Dispose()
                if ($rawBody.Length -gt 65536) {
                    Write-JsonResponse $res 413 @{ ok = $false; error = "Payload too large." }
                    continue
                }
                try {
                    $body = $rawBody | ConvertFrom-Json
                } catch {
                    Write-JsonResponse $res 400 @{ ok = $false; error = "Invalid JSON body." }
                    continue
                }
                $cmdText = [string]$body.cmd
                if (-not $cmdText.Trim()) {
                    Write-JsonResponse $res 400 @{ ok = $false; error = "Field 'cmd' is required." }
                    continue
                }
                $timeoutSec = 60
                if ($null -ne $body.timeout) {
                    if ($body.timeout -is [bool]) {
                        Write-JsonResponse $res 400 @{ ok = $false; error = "Field 'timeout' must be an integer (5..300)." }
                        continue
                    }
                    try {
                        $timeoutSec = [Math]::Max(5, [Math]::Min(300, [int]$body.timeout))
                    } catch {
                        Write-JsonResponse $res 400 @{ ok = $false; error = "Field 'timeout' must be an integer (5..300)." }
                        continue
                    }
                }
                $psi = New-Object System.Diagnostics.ProcessStartInfo
                $psi.FileName = "powershell.exe"
                $psi.Arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command " + ([Management.Automation.Language.CodeGeneration]::QuoteArgument($cmdText))
                $psi.WorkingDirectory = $SandboxResolved
                $psi.UseShellExecute = $false
                $psi.RedirectStandardOutput = $true
                $psi.RedirectStandardError = $true
                $psi.CreateNoWindow = $true

                $proc = New-Object System.Diagnostics.Process
                $proc.StartInfo = $psi
                [void]$proc.Start()
                $stdoutTask = $proc.StandardOutput.ReadToEndAsync()
                $stderrTask = $proc.StandardError.ReadToEndAsync()
                $finished = $proc.WaitForExit($timeoutSec * 1000)
                if (-not $finished) {
                    try { $proc.Kill() } catch {}
                    Write-JsonResponse $res 408 @{
                        ok        = $false
                        timeout   = $true
                        exit_code = -1
                        stdout    = ""
                        stderr    = "Command timed out after ${timeoutSec}s"
                    }
                    continue
                }
                $outText = $stdoutTask.GetAwaiter().GetResult()
                $errText = $stderrTask.GetAwaiter().GetResult()
                if ($outText.Length -gt 32768) { $outText = $outText.Substring($outText.Length - 32768) }
                if ($errText.Length -gt 16384) { $errText = $errText.Substring($errText.Length - 16384) }
                Write-JsonResponse $res 200 @{
                    ok        = ($proc.ExitCode -eq 0)
                    exit_code = $proc.ExitCode
                    stdout    = $outText
                    stderr    = $errText
                    cwd       = $SandboxResolved
                }
                continue
            }

            Write-JsonResponse $res 404 @{ ok = $false; error = "Use GET /health or POST /run." }
        } catch {
            try {
                Write-JsonResponse $res 500 @{ ok = $false; error = $_.Exception.Message }
            } catch {}
        }
    }
} finally {
    $Listener.Stop()
    $Listener.Close()
}
