@echo off
title Unity Agent Workflow - agy Orchestrator Watcher
:loop
powershell -NoLogo -ExecutionPolicy Bypass -File "%~dp0runners\watch_dispatch.ps1" -AllowAllTools %*
if "%ERRORLEVEL%"=="42" (
    echo.
    echo [orchestrator] Detected script update ^(exit 42^). Reloading watcher in 1s...
    timeout /t 1 /nobreak >nul
    goto loop
)
if errorlevel 1 (
    echo.
    echo [orchestrator] Watcher exited with error code %ERRORLEVEL%.
    pause
)
