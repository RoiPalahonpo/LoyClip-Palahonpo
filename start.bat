@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0startup.ps1" start
timeout /t 3 >nul
