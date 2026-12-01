# Terminal 2: registra o deployment "pokemon-semanal" e fica executando o
# pipeline nos horários agendados (ou quando você clicar em "Run" na interface).
# Requer o servidor do Terminal 1 (scripts\prefect_server.ps1) rodando.
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PREFECT_API_URL = "http://127.0.0.1:4200/api"
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pokemon_platform.orchestration.serve
