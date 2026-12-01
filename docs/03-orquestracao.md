# Etapa 3: orquestração com Prefect

## Objetivo

Executar o pipeline completo **na ordem certa, de forma agendada e monitorada**,
com repetição automática em falhas, logs e histórico de execuções.

## O que é orquestração (e por que precisamos)

Até a etapa 2, o pipeline era rodado à mão com dois comandos. Em produção, alguém
precisa garantir que:

1. os passos rodem **na ordem** (não dá para montar a gold antes da bronze);
2. uma falha **pare** o que depende dela (dados ruins não chegam ao Power BI);
3. falhas temporárias (ex.: API fora do ar) sejam **repetidas** automaticamente;
4. tudo rode **sozinho** no horário certo;
5. exista **histórico**: quando rodou, quanto demorou, o que falhou e por quê.

Esse "alguém" é o orquestrador. Usamos o **Prefect** (motivos em [ferramentas.md](ferramentas.md#prefect--orquestração-etapa-3)).

## Conceitos do Prefect usados

| Conceito | O que é | No projeto |
|---|---|---|
| **Task** (`@task`) | Um passo do pipeline. O Prefect registra estado, duração e logs, e pode repetir em falha. | `ingest`, `build_silver`, `build_gold`, `check_quality`, `export_gold` |
| **Flow** (`@flow`) | O pipeline: função que chama as tasks na ordem. | `pokemon_pipeline` |
| **Flow run** | Uma execução do flow (ganha um nome aleatório, ex.: `military-goose`). | Cada carga |
| **Deployment** | O flow registrado no servidor com agendamento e parâmetros. | `pokemon-semanal` |
| **Servidor Prefect** | API + banco de histórico + agendador + interface web. | `http://127.0.0.1:4200` |
| **Artifact** | Conteúdo exibido na interface junto da execução. | Tabela com o resultado dos testes de qualidade |

## Fluxo

```
pokemon_pipeline(limit=None, skip_ingestion=False)
   │
   ├─ ingest            PokéAPI -> bronze      (retries=2, espera 60 s)
   ├─ build_silver      bronze  -> silver
   ├─ build_gold        silver  -> gold
   ├─ check_quality     12 regras; se falhar: flow "Failed", PARA aqui
   ├─ export_gold       gold    -> data/gold/*.parquet
   └─ artifact          tabela de qualidade na interface
```

## Arquivos e funções

### `src/pokemon_platform/orchestration/flows.py`

As tasks **apenas embrulham** funções das etapas 1 e 2. Motivo: a lógica continua
testável e executável sem o Prefect; ele só adiciona retry, logs, histórico e agendamento.

| Função | O que faz | Detalhe |
|---|---|---|
| `ingest(limit)` | Roda `run_ingestion` e devolve as contagens da bronze | **Única task com retry** (2 tentativas, 60 s de espera), porque é a única que depende da rede. |
| `build_silver()` | Roda `run_silver` | Abre e fecha a própria conexão. |
| `build_gold()` | Roda os SQL de `sql/gold/` | Idem. |
| `check_quality()` | Roda as 12 regras | Lança `QualityError` se alguma falhar; o flow para. |
| `export_gold()` | Exporta os Parquet | Só roda se a qualidade passou. |
| `pokemon_pipeline(limit, skip_ingestion)` | O flow | `skip_ingestion=True` reprocessa só a transformação, sem chamar a API (útil ao mudar uma regra). |

**Por que cada task abre a própria conexão com o DuckDB:** tasks são unidades
independentes e podem ser repetidas isoladamente. Além disso, o DuckDB aceita
**um escritor por vez**; abrir e fechar a cada passo garante que nenhuma conexão
fique presa entre passos ou após uma falha.

### `src/pokemon_platform/orchestration/serve.py`

Cria o deployment `pokemon-semanal` com o agendamento **toda segunda-feira às
06:00 (horário de Brasília)** (`cron "0 6 * * 1"`) e fica aguardando execuções.

**Por que semanal:** os dados da PokéAPI mudam raramente (novos jogos, correções).
Uma carga por semana mantém tudo atualizado sem uso desnecessário da API.

### `scripts/prefect_server.ps1` e `scripts/serve_pipeline.ps1`
Atalhos para subir o servidor e o deployment (veja abaixo).

## Conexões

| De → Para | Como |
|---|---|
| Script `serve` → Servidor Prefect | HTTP local em `http://127.0.0.1:4200/api`, definido pela variável `PREFECT_API_URL`. O processo `serve` consulta o servidor periodicamente ("polling") para saber se há execução agendada ou pedida pela interface. |
| Servidor Prefect → histórico | Banco SQLite interno do Prefect em `~/.prefect/prefect.db` (separado do banco de dados do projeto). |
| Tasks → PokéAPI / DuckDB | As mesmas conexões das etapas 1 e 2 (HTTPS e arquivo local). |

**Importante:** sem servidor rodando, o Prefect sobe um **servidor temporário**
que some ao final da execução. Serve para rodar uma vez, mas **não agenda** nem
guarda histórico. Para agendar, o servidor precisa estar ligado.

## Como executar

**Execução única (sem agendamento):**
```powershell
.\.venv\Scripts\Activate.ps1
python -m pokemon_platform.orchestration.flows
```

**Com agendamento e interface web (dois terminais):**
```powershell
# Terminal 1: servidor + interface (http://127.0.0.1:4200)
powershell -ExecutionPolicy Bypass -File scripts\prefect_server.ps1

# Terminal 2: deployment agendado (segunda, 06:00)
powershell -ExecutionPolicy Bypass -File scripts\serve_pipeline.ps1
```
Na interface: **Deployments → pokemon-semanal → Run → Quick run** executa na hora.
Os dois terminais precisam ficar abertos para o agendamento acontecer.

## Testes

`tests/test_orchestration.py` sobe um servidor Prefect isolado
(`prefect_test_harness`) e substitui as etapas por funções falsas (sem API e sem banco):
- os passos rodam na ordem `ingest → silver → gold → quality → export`;
- `skip_ingestion=True` pula a ingestão;
- uma falha de qualidade **interrompe o flow antes da exportação**.

## Resultado da validação

- Execução única: flow `Completed` em ~15 s (ingestão completa incluída).
- Com servidor: deployment `pokemon-semanal` registrado com cron `0 6 * * 1`
  (America/Sao_Paulo); execução disparada pela linha de comando concluída em ~11 s.
- 12 testes automatizados passando.
