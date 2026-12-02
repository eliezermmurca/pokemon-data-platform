# Pokémon Data Platform

Projeto de portfólio de Engenharia de Dados que coleta dados da [PokéAPI](https://pokeapi.co/),
processa em camadas (bronze, silver, gold) e disponibiliza indicadores no Power BI.

## Arquitetura

```
PokéAPI ──> Python + dlt ──> DuckDB + Parquet ──> Polars + SQL ──> Power BI
 (fonte)     (ingestão)       (armazenamento)     (transformação)   (visualização)
                         └──────────── Prefect (orquestração) ────────────┘
```

| Camada   | Ferramenta       | Função                                  |
|----------|------------------|-----------------------------------------|
| Fonte    | PokéAPI          | Dados de Pokémon, espécies, tipos etc.  |
| Ingestão | Python + dlt     | Extração e carga da camada bronze       |
| Storage  | DuckDB + Parquet | Armazenamento e consultas analíticas    |
| Transf.  | Polars + SQL     | Limpeza (silver) e modelagem (gold)     |
| Orquest. | Prefect          | Execução, agendamento e monitoramento   |
| BI       | Power BI         | Dashboards e indicadores                |

Por que cada ferramenta foi escolhida: [docs/ferramentas.md](docs/ferramentas.md)

## Indicadores planejados

- Distribuição de Pokémon por tipo e geração
- Média de atributos por tipo
- Lendários x não lendários
- Evoluções, habilidades e combinações de tipos
- Ranking de atributos ofensivos e defensivos

## Estrutura

```
src/pokemon_platform/
  ingestion/        # pipelines dlt (PokéAPI -> bronze)
  transformation/   # Polars + SQL (bronze -> silver -> gold)
  orchestration/    # flows Prefect
scripts/            # atalhos PowerShell (servidor Prefect e agendamento)
sql/                # consultas SQL das camadas silver e gold
data/               # bronze, silver, gold (gerados, fora do Git)
bi/                 # projeto Power BI (.pbip) e geradores do modelo e do relatório
docs/               # documentação e diagramas
tests/              # testes
```

## Início rápido (Windows)

Dê **duplo clique em `iniciar.bat`**. Na primeira vez ele cria o ambiente e instala
as dependências; depois mostra um menu para rodar o pipeline, iniciar o agendamento
com a interface do Prefect, abrir os arquivos do Power BI e rodar os testes.
Detalhes em [docs/inicializador.md](docs/inicializador.md).

## Como executar (linha de comando)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m pokemon_platform.ingestion.run        # PokéAPI -> bronze
python -m pokemon_platform.transformation.run   # bronze -> silver -> gold -> Parquet
pytest
```

Ou o pipeline completo orquestrado pelo Prefect:

```powershell
python -m pokemon_platform.orchestration.flows  # execução única
# agendado (segunda 06:00) + interface web: ver docs/03-orquestracao.md
python -m pokemon_platform.web                  # site + API em http://127.0.0.1:8000 (docs em /docs)
```

## Roadmap

- [x] Etapa 0: estrutura do repositório ([docs](docs/00-estrutura-inicial.md))
- [x] Etapa 1: ingestão com dlt ([docs](docs/01-ingestao.md))
- [x] Etapa 2: transformação e modelagem ([docs](docs/02-transformacao.md))
- [x] Etapa 3: orquestração com Prefect ([docs](docs/03-orquestracao.md))
- [x] Etapa 4: dashboards no Power BI ([docs](docs/04-powerbi.md))
- [x] Etapa 4.1: Pokédex, golpes, comparador, formas alternativas e rankings dinâmicos ([docs](docs/05-pokedex-golpes.md))
- [x] Etapa 5: aplicação web com FastAPI (API REST + Pokédex, rankings, comparador) ([docs](docs/06-aplicacao-web.md))
- [x] Etapa 5.1: filtros instantâneos e combinados, combinações de tipos, golpes por família/efeito, comparador de 9, abas Habilidades, Itens e Tipos ([docs](docs/07-web-filtros-e-novas-abas.md))
- [x] Etapa 5.2: naturezas, locais de encontro por jogo, árvores de evolução com condições e montador de times com exportação de imagem ([docs](docs/08-evolucoes-naturezas-times.md))
- [x] Etapa 5.3: EVs com limite 252/510 e calculadora de dano (fórmula dos jogos, 16 rolls, chance de nocaute) com teste em dummy ([docs](docs/09-calculadora-de-dano.md))
