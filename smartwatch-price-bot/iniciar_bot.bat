@echo off
chcp 65001 >nul
title Bot Monitor de Precos de Smartwatches

cd /d "%~dp0"

echo =====================================================
echo   Bot Monitor de Precos de Smartwatches (Telegram)
echo =====================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ERRO] Python nao encontrado neste PC.
    echo Baixe em: https://www.python.org/downloads/
    echo Na instalacao, marque a opcao "Add python.exe to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Criando ambiente virtual (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERRO] Falha ao criar ambiente virtual.
        pause
        exit /b 1
    )
    echo [2/3] Instalando dependencias...
    .venv\Scripts\pip install -q -r requirements.txt
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar dependencias.
        pause
        exit /b 1
    )
)

if not exist ".env" (
    echo.
    echo [Configuracao inicial do Telegram]
    set /p TG_TOKEN="Cole seu TELEGRAM_BOT_TOKEN (do @BotFather): "
    > .env echo TELEGRAM_BOT_TOKEN=%TG_TOKEN%
    echo.
    echo Agora abra o Telegram, mande "oi" para o SEU bot e pressione Enter aqui...
    pause >nul
    echo Tentando descobrir seu TELEGRAM_CHAT_ID automaticamente...
    .venv\Scripts\python -m smartwatch_bot --get-chat-id
    echo.
    set /p TG_CHAT="Cole o numero do TELEGRAM_CHAT_ID mostrado acima: "
    >> .env echo TELEGRAM_CHAT_ID=%TG_CHAT%
    echo.
    echo Arquivo .env criado! Enviando mensagem de teste...
    .venv\Scripts\python -m smartwatch_bot --test-telegram
    echo.
)

echo [3/3] Iniciando monitoramento continuo (a cada 60 minutos)...
echo Pressione Ctrl+C para encerrar.
echo.
.venv\Scripts\python -m smartwatch_bot --loop --interval 60
pause
