@echo off
REM DarkBox Foundry v0.4.0 — 1-Command Launcher (Windows 10/11)
setlocal
cd /d "%~dp0"

where foundry >nul 2>nul
if %ERRORLEVEL%==0 (
    foundry up %*
    goto :finish
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 -m darkbox_foundry.cli up %*
    goto :finish
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
    python -m darkbox_foundry.cli up %*
    goto :finish
)

echo ERROR: Python 3.11+ not found. Run powershell -ExecutionPolicy Bypass -File .\install.ps1 first.
exit /b 1

:finish
exit /b %ERRORLEVEL%
