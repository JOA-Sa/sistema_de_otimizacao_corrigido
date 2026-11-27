@echo off
title WinOptimizer Pro - Executando como Administrador...
cd /d "%~dp0"

net session >nul 2>&1
if %errorlevel% == 0 (
    python main.py
) else (
    echo Solicitando privilegios de Administrador UAC...
    powershell -NoProfile -Command "Start-Process python -ArgumentList '\"%~dp0main.py\"' -WorkingDirectory '%~dp0' -Verb RunAs"
)
