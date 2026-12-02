@echo off
rem ==========================================================================
rem  Pokemon Data Platform - inicializador
rem  Duplo clique neste arquivo para abrir o menu.
rem  Na primeira vez, cria o ambiente Python (.venv) e instala as dependencias.
rem ==========================================================================
setlocal
title Pokemon Data Platform
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
set "PREFECT=%~dp0.venv\Scripts\prefect.exe"
set "PYTHONIOENCODING=utf-8"
set "PREFECT_URL=http://127.0.0.1:4200"

if not exist "%PY%" call :setup || goto :fim

:menu
cls
echo ============================================================
echo                 POKEMON DATA PLATFORM
echo ============================================================
echo.
echo   1. Executar pipeline completo agora (API ate Parquet)
echo   2. Reprocessar so a transformacao (sem chamar a API)
echo   3. Iniciar agendamento semanal + interface web do Prefect
echo   4. Abrir interface web do Prefect
echo   5. Abrir pasta dos arquivos Parquet (Power BI)
echo   6. Rodar testes automatizados
echo   7. Reinstalar dependencias
echo   8. Abrir dashboard no Power BI
echo   9. Abrir aplicacao web (Pokedex, rankings, API)
echo   0. Sair
echo.
set "OPCAO="
set /p "OPCAO=Escolha uma opcao: "

if "%OPCAO%"=="1" goto :pipeline
if "%OPCAO%"=="2" goto :transformacao
if "%OPCAO%"=="3" goto :agendamento
if "%OPCAO%"=="4" goto :abrir_ui
if "%OPCAO%"=="5" goto :abrir_parquet
if "%OPCAO%"=="6" goto :testes
if "%OPCAO%"=="7" goto :reinstalar
if "%OPCAO%"=="8" goto :dashboard
if "%OPCAO%"=="9" goto :web
if "%OPCAO%"=="0" goto :fim
goto :menu

rem ---------------------------------------------------------------- opcoes

:pipeline
echo.
echo Executando: PokeAPI -^> bronze -^> silver -^> gold -^> qualidade -^> Parquet
"%PY%" -m pokemon_platform.orchestration.flows
set "RC=%errorlevel%"
call :resultado
goto :menu

:transformacao
echo.
echo Executando: bronze -^> silver -^> gold -^> qualidade -^> Parquet
"%PY%" -m pokemon_platform.transformation.run
set "RC=%errorlevel%"
call :resultado
goto :menu

:agendamento
echo.
call :servidor_ativo
if errorlevel 1 (
    echo Iniciando o servidor do Prefect em uma nova janela...
    start "Prefect - Servidor" cmd /k ""%PREFECT%" server start --host 127.0.0.1 --port 4200"
    call :aguardar_servidor || goto :menu
) else (
    echo Servidor do Prefect ja esta rodando.
)
echo Iniciando o agendamento semanal em uma nova janela...
start "Prefect - Agendamento" cmd /k "set PREFECT_API_URL=%PREFECT_URL%/api&& "%PY%" -m pokemon_platform.orchestration.serve"
start "" "%PREFECT_URL%"
echo.
echo Pronto. Mantenha as duas janelas abertas para o agendamento funcionar.
echo Para encerrar, feche as janelas "Prefect - Servidor" e "Prefect - Agendamento".
pause
goto :menu

:abrir_ui
call :servidor_ativo
if errorlevel 1 (
    echo.
    echo O servidor do Prefect nao esta rodando. Use a opcao 3 primeiro.
    pause
) else (
    start "" "%PREFECT_URL%"
)
goto :menu

:abrir_parquet
if not exist "data\gold" mkdir "data\gold"
start "" explorer "%~dp0data\gold"
goto :menu

:testes
echo.
"%PY%" -m pytest
pause
goto :menu

:reinstalar
call :instalar
pause
goto :menu

:dashboard
if not exist "data\gold\dim_pokemon.parquet" (
    echo.
    echo Ainda nao ha dados. Rode a opcao 1 primeiro.
    pause
    goto :menu
)
start "" "%~dp0bi\PokemonDataPlatform.pbip"
goto :menu

:web
if not exist "data\gold\dim_pokemon.parquet" (
    echo.
    echo Ainda nao ha dados. Rode a opcao 1 primeiro.
    pause
    goto :menu
)
echo.
echo Iniciando o site em uma nova janela (feche a janela para parar)...
start "Pokemon - Site" cmd /k ""%PY%" -m pokemon_platform.web --port 8000"
rem pausa de ~3 s para o servidor subir antes de abrir o navegador
ping -n 4 127.0.0.1 >nul
start "" "http://127.0.0.1:8000"
goto :menu

rem ---------------------------------------------------------------- funcoes

:setup
echo Primeira execucao: criando o ambiente Python (.venv)...
where python >nul 2>nul || (
    echo ERRO: Python nao encontrado. Instale em https://www.python.org/downloads/
    pause
    exit /b 1
)
python -m venv .venv || (echo ERRO ao criar o .venv & pause & exit /b 1)
call :instalar
exit /b %errorlevel%

:instalar
echo Instalando dependencias (pode levar alguns minutos)...
"%PY%" -m pip install --upgrade pip -q
"%PY%" -m pip install -e ".[dev]" -q || (echo ERRO na instalacao & exit /b 1)
echo Dependencias instaladas.
exit /b 0

:servidor_ativo
rem Retorna 0 se o servidor do Prefect responder, 1 caso contrario.
powershell -NoProfile -Command "try { Invoke-WebRequest '%PREFECT_URL%/api/health' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0 } catch { exit 1 }"
exit /b %errorlevel%

:aguardar_servidor
echo Aguardando o servidor responder...
for /l %%i in (1,1,30) do (
    call :servidor_ativo && (echo Servidor pronto. & exit /b 0)
    rem pausa de ~2 s (ping funciona mesmo sem teclado/console interativo)
    ping -n 3 127.0.0.1 >nul
)
echo ERRO: o servidor nao respondeu em 60 segundos. Veja a janela "Prefect - Servidor".
pause
exit /b 1

:resultado
echo.
if not "%RC%"=="0" (
    echo *** Terminou com ERRO. Veja as mensagens acima. ***
) else (
    echo Concluido com sucesso. Arquivos para o Power BI em data\gold\
)
pause
exit /b 0

:fim
endlocal
