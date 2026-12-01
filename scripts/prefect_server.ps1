# Terminal 1: sobe o servidor do Prefect (API + agendador + interface web).
# Interface: http://127.0.0.1:4200
# Deixe este terminal aberto enquanto quiser que os agendamentos funcionem.
Set-Location (Split-Path $PSScriptRoot -Parent)
.\.venv\Scripts\prefect.exe server start --host 127.0.0.1 --port 4200
