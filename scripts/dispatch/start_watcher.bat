@echo off
title Unity Agent Workflow - agy Dispatch Watcher
:loop
powershell -NoLogo -ExecutionPolicy Bypass -File "%~dp0watch_dispatch.ps1" -AllowAllTools %*
if "%ERRORLEVEL%"=="42" (
    echo.
    echo [dispatch] Detected script update ^(exit 42^). Reloading watcher in 1s...
    timeout /t 1 /nobreak >nul
    goto loop
)
if errorlevel 1 (
    echo.
    echo [dispatch] Watcher exited with error code %ERRORLEVEL%.
    pause
)
