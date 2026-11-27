@echo off
title Gerar instalador - Command Center Boost
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_windows.ps1"
if errorlevel 1 (
    echo.
    echo A geracao do instalador falhou. Leia a mensagem acima.
    pause
    exit /b 1
)
echo.
echo Instalador gerado em build\installer\CommandCenterBoost-Setup.exe
pause
