@echo off
chcp 65001 >nul
title PaperFlow Studio (Console + Blog Preview)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_ui.ps1" %*
if errorlevel 1 (
    echo.
    echo [ERROR] PaperFlow Studio exited with an error. Press any key to close...
    pause >nul
)
