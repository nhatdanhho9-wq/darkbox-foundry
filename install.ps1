# DarkBox Foundry v0.4.6 — Zero-Prereq Blank-Machine Installer for Windows 10/11
# Checks/installs Git, Python 3.12, Node.js LTS + optional vendor CLIs, and optional Docker Desktop via winget,
# clones or updates darkbox-foundry, and launches `foundry up`.
#
# Usage:
#   .\install.ps1 [-DryRun] [-Check] [-InstallDir C:\path] [-RepoUrl https://...]
#                 [-HostAddr 127.0.0.1] [-Port 8787] [-WithDocker]
#                 [-InstallClis "codex claude"] [-NoDockerBuild] [-NoLaunch]

[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$Check,
    [string]$InstallDir = "",
    [string]$RepoUrl = $env:FOUNDRY_REPO_URL,
    [string]$HostAddr = "127.0.0.1",
    [int]$Port = 8787,
    [switch]$WithDocker,
    [string]$InstallClis = "",
    [switch]$NoDockerBuild,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"

$ScriptRoot = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
if (-not $InstallDir) {
    if ((Test-Path (Join-Path $ScriptRoot "darkbox_foundry\cli.py")) -and (Test-Path (Join-Path $ScriptRoot "pyproject.toml"))) {
        $InstallDir = $ScriptRoot
    } else {
        $InstallDir = Join-Path $HOME "darkbox-foundry"
    }
}

function Write-Log([string]$Message) {
    Write-Host "[foundry-install] $Message"
}

function Invoke-Step([string]$Description, [scriptblock]$Action) {
    if ($DryRun) {
        Write-Host "[dry-run] $Description"
    } else {
        Write-Log $Description
        & $Action
    }
}

function Find-Python311 {
    $candidates = @(
        @{ Exe = "py"; Args = @("-3.12") },
        @{ Exe = "py"; Args = @("-3.11") },
        @{ Exe = "py"; Args = @("-3") },
        @{ Exe = "python"; Args = @() },
        @{ Exe = "python3"; Args = @() }
    )
    foreach ($cand in $candidates) {
        if (Get-Command $cand.Exe -ErrorAction SilentlyContinue) {
            try {
                $checkArgs = @($cand.Args + @("-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"))
                & $cand.Exe @checkArgs 2>$null | Out-Null
                if ($LASTEXITCODE -eq 0) {
                    return $cand
                }
            } catch {
                continue
            }
        }
    }
    return $null
}

function Install-WingetPackage([string]$PackageId, [string]$Label) {
    if (-not $DryRun -and -not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget is required to install $Label ($PackageId)."
    }
    Invoke-Step "winget install --id $PackageId --exact --accept-source-agreements --accept-package-agreements" {
        winget install --id $PackageId --exact --accept-source-agreements --accept-package-agreements
        if ($LASTEXITCODE -ne 0) { throw "winget failed to install $PackageId" }
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                    [Environment]::GetEnvironmentVariable("Path", "User") + ";" + $env:Path
    }
}

function Show-Audit {
    $hasGit = [bool](Get-Command git -ErrorAction SilentlyContinue)
    $py = Find-Python311
    $hasNode = [bool](Get-Command node -ErrorAction SilentlyContinue)
    $hasDocker = [bool](Get-Command docker -ErrorAction SilentlyContinue)
    $hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

    Write-Log "OS=Windows target_dir=$InstallDir winget=$hasWinget"
    Write-Log ("git:     " + $(if ($hasGit) { "OK" } else { "MISSING (will install Git.Git via winget)" }))
    Write-Log ("python:  " + $(if ($py) { "OK ($($py.Exe) $($py.Args -join ' '))" } else { "MISSING (will install Python.Python.3.12 via winget)" }))
    Write-Log ("node:    " + $(if ($hasNode) { "OK" } else { "MISSING (OpenJS.NodeJS.LTS via winget)" }))
    Write-Log ("docker:  " + $(if ($hasDocker) { "OK" } else { "OPTIONAL (Docker.DockerDesktop via winget with -WithDocker)" }))

    $clis = @("codex", "claude", "grok", "agy", "opencode") | Where-Object { Get-Command $_ -ErrorAction SilentlyContinue }
    if ($clis.Count -gt 0) {
        Write-Log ("vendor CLIs found: " + ($clis -join ", "))
    } else {
        Write-Log "vendor CLIs found: none (demo mode still works with 0 credentials)"
    }
}

Show-Audit
if ($Check) {
    exit 0
}

# 1. Ensure Git
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Install-WingetPackage -PackageId "Git.Git" -Label "Git"
}

# 2. Ensure Python >= 3.11
$PyInfo = Find-Python311
if (-not $PyInfo) {
    Install-WingetPackage -PackageId "Python.Python.3.12" -Label "Python 3.12"
    if ($DryRun) {
        $PyInfo = @{ Exe = "python"; Args = @() }
    } else {
        $PyInfo = Find-Python311
        if (-not $PyInfo) {
            throw "Python >= 3.11 was installed but is not yet in PATH. Open a new PowerShell window and re-run .\install.ps1."
        }
    }
}

# 3. Optional Docker Desktop
if ($WithDocker -and -not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Install-WingetPackage -PackageId "Docker.DockerDesktop" -Label "Docker Desktop"
}

# 4. Node.js LTS and optional vendor CLIs
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    Install-WingetPackage -PackageId "OpenJS.NodeJS.LTS" -Label "Node.js LTS"
}
if ($InstallClis) {
    $cliList = $InstallClis -split "[,\s]+" | Where-Object { $_ }
    foreach ($cliName in $cliList) {
        switch ($cliName.ToLowerInvariant()) {
            "codex"    { Invoke-Step "npm install -g @openai/codex" { npm.cmd install -g @openai/codex } }
            "claude"   { Invoke-Step "npm install -g @anthropic-ai/claude-code" { npm.cmd install -g @anthropic-ai/claude-code } }
            "opencode" { Invoke-Step "npm install -g opencode-ai" { npm.cmd install -g opencode-ai } }
            "all"      { Invoke-Step "npm install -g @openai/codex @anthropic-ai/claude-code opencode-ai" { npm.cmd install -g @openai/codex @anthropic-ai/claude-code opencode-ai } }
            default    { Write-Warning "Unknown vendor CLI '$cliName' (supported via npm: codex, claude, opencode)" }
        }
    }
}

# 5. Clone or update repository
if (Test-Path (Join-Path $InstallDir "darkbox_foundry\cli.py")) {
    Write-Log "Using existing checkout at $InstallDir"
    if (Test-Path (Join-Path $InstallDir ".git")) {
        Invoke-Step "git -C $InstallDir pull --ff-only (if clean & remote configured)" {
            $status = git -C $InstallDir status --porcelain 2>$null
            if (-not $status) {
                try { git -C $InstallDir pull --ff-only 2>$null | Out-Null } catch {}
            }
        }
    }
} else {
    if (-not $RepoUrl -and -not $DryRun) { throw "Pass -RepoUrl or run this script in your checkout." }
    Invoke-Step "git clone --depth 1 $RepoUrl $InstallDir" {
        git clone --depth 1 -- $RepoUrl $InstallDir
        if ($LASTEXITCODE -ne 0) { throw "Clone failed" }
    }
}

# 6. Optional editable install (zero external runtime dependencies)
$pyExe = $PyInfo.Exe
$pyPrefix = $PyInfo.Args
Invoke-Step "$pyExe $($pyPrefix -join ' ') -m pip install --no-deps -e $InstallDir (optional)" {
    try {
        & $pyExe @($pyPrefix + @("-m", "pip", "install", "--no-deps", "-e", $InstallDir)) 2>$null | Out-Null
    } catch {
        Write-Log "Optional editable install skipped; running directly via python -m darkbox_foundry.cli"
    }
}

# 7. Launch 1-command onboarding (`foundry up`)
$upArgs = @("up", "--host", $HostAddr, "--port", "$Port")
if ($NoDockerBuild) { $upArgs += "--no-docker-build" }
if ($NoLaunch) { $upArgs += "--no-serve" }

if ($DryRun) {
    Write-Host "[dry-run] Set-Location $InstallDir; $pyExe $($pyPrefix -join ' ') -m darkbox_foundry.cli $($upArgs -join ' ')"
    exit 0
}

Set-Location $InstallDir
if (Get-Command foundry -ErrorAction SilentlyContinue) {
    & foundry @upArgs
} else {
    & $pyExe @($pyPrefix + @("-m", "darkbox_foundry.cli") + $upArgs)
}
exit $LASTEXITCODE
