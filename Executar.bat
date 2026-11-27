@echo off
title WinOptimizer Pro - Otimizador de Sistema
cd /d "%~dp0"
python main.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Ocorreu um erro ao iniciar a aplicacao.
    echo Certifique-se de ter instalado as dependencias com: pip install -r requirements.txt
    pause
)
