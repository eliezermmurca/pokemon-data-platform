# Pokémon Data Platform

Projeto de portfólio de **Engenharia de Dados**. Ele coleta dados da [PokéAPI](https://pokeapi.co/), processa tudo em camadas (bronze, silver, gold) com verificações de qualidade e entrega o resultado em dois lugares: um **dashboard no Power BI** e uma **aplicação web** (FastAPI) com API REST, Pokédex, rankings, montador de times e calculadora de dano.

**Site no ar:** https://eliezermmurca.github.io/pokemon-data-platform/ (versão estática no GitHub Pages, publicada pelo GitHub Actions; ver [docs/11-github-pages.md](docs/11-github-pages.md)).

## Arquitetura

```
PokéAPI ──> Python + dlt ──> DuckDB ──> Polars + SQL ──> Parquet (gold) ──┬──> Power BI
 (fonte)     (ingestão)      (bronze)   (silver / gold)   (camada final)   ├──> FastAPI (API + site)
                                                                            └──> GitHub Pages (site estático)
                  └──────────────── Prefect (orquestração semanal) ────────────────┘
```

| Camada | Ferramenta | Função |
|---|---|---|
| Fonte | PokéAPI | Pokémon, espécies, formas, tipos, golpes, habilidades, itens, naturezas, evoluções e locais de encontro |
| Ingestão | Python + dlt | Extração e carga da camada bronze no DuckDB |
| Transformação | Polars + SQL | Limpeza (silver), modelagem dimensional (gold) e 23 regras de qualidade |
| Armazenamento | DuckDB + Parquet | Banco analítico local; a gold é exportada em Parquet |
| Orquestração | Prefect | Pipeline completo agendado para segunda-feira, 06:00 |
| BI | Power BI (.pbip) | 8 páginas: visão geral, tipos, rankings, Pokédex, golpes, comparador... |
| Aplicação | FastAPI + Jinja2 + Chart.js | API REST documentada (`/docs`) e site com filtros instantâneos |
| Publicação | GitHub Actions + Pages | Gera a versão estática do site a partir da gold e publica a cada push |

Por que cada ferramenta foi escolhida: [docs/ferramentas.md](docs/ferramentas.md)

## O que a aplicação web oferece

- **Pokédex** com filtros instantâneos e combináveis (tipo, geração, categoria, atributos), formas alternativas e ficha completa: atributos, fraquezas, árvore de evolução com condições e onde encontrar em cada jogo.
- **Rankings**, **Comparador** de até 9 Pokémon e abas de **Golpes**, **Habilidades**, **Itens**, **Tipos**, **Naturezas** e **Evoluções**.
- **Montador de times:** ficha por Pokémon (forma, shiny, habilidade, natureza, nível, IVs, EVs, item e golpes), análise de cobertura, link para compartilhar e exportação do time como imagem.
- **Calculadora de dano:** fórmula dos jogos (geração 5+), 16 variações, chance de nocaute, status, clima, itens, habilidades e condições especiais dos golpes, com um **dummy de treino** para testar.
- **Modo escuro.**

## Estrutura

```
src/pokemon_platform/
  ingestion/        # PokéAPI -> bronze (dlt)
  transformation/   # bronze -> silver (Polars) -> gold (SQL) + regras de qualidade
  orchestration/    # flow e agendamento do Prefect
  web/              # FastAPI: API REST, páginas (Jinja2) e arquivos estáticos (JS/CSS)
sql/gold/           # modelos SQL da camada gold (dimensões, fatos, agregados)
data/               # bronze, silver e gold (gerados pelo pipeline; só a gold vai para o Git)
bi/                 # projeto Power BI (.pbip) e scripts que geram modelo e relatório
scripts/            # atalhos PowerShell (servidor Prefect e agendamento)
docs/               # documentação de cada etapa
.github/workflows/  # publicação do site estático no GitHub Pages
tests/              # testes (pytest)
iniciar.bat         # menu para rodar tudo no Windows
```

## Início rápido (Windows)

Dê **duplo clique em `iniciar.bat`**. Na primeira vez ele cria o ambiente e instala as dependências. Depois mostra um menu para rodar o pipeline, iniciar o agendamento com a interface do Prefect, abrir o Power BI, abrir a aplicação web e rodar os testes. Detalhes em [docs/inicializador.md](docs/inicializador.md).

## Como executar (linha de comando)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m pokemon_platform.ingestion.run        # PokéAPI -> bronze
python -m pokemon_platform.transformation.run   # bronze -> silver -> gold -> Parquet
python -m pokemon_platform.web                  # site + API em http://127.0.0.1:8000 (docs em /docs)
pytest --ignore tests/test_orchestration.py     # testes
```

Pipeline completo orquestrado pelo Prefect:

```powershell
python -m pokemon_platform.orchestration.flows  # execução única
# agendado (segunda 06:00) + interface web: ver docs/03-orquestracao.md
```

Versão estática do site (a mesma publicada no GitHub Pages), com prévia local:

```powershell
python -m pokemon_platform.web.static_site --serve   # http://127.0.0.1:8001/pokemon-data-platform/
```

Os dados brutos (`data/pokemon.duckdb`, bronze e silver) não vão para o Git: são reproduzíveis rodando o pipeline. A gold (1,3 MB de Parquet) vai, porque é a fonte do site publicado.

## Roadmap e documentação

Cada etapa tem um documento explicando o que o código faz, por quê, como funcionam as funções novas e as conexões (API, banco, arquivos).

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
- [x] Etapa 5.4: status no atacante e no alvo, condições especiais dos golpes e modo escuro ([docs](docs/10-status-condicoes-e-modo-escuro.md))
- [x] Etapa 6: site estático no GitHub Pages, publicado pelo GitHub Actions ([docs](docs/11-github-pages.md))

Outros documentos: [ferramentas](docs/ferramentas.md) · [inicializador](docs/inicializador.md)

## Comunidade

[Como contribuir](CONTRIBUTING.md) · [Código de conduta](CODE_OF_CONDUCT.md) · [Segurança](SECURITY.md) · [Acessibilidade](ACCESSIBILITY.md) · [Licença](LICENSE)

## Créditos e aviso legal

- **Os dados não são produzidos nem fornecidos pelo autor deste repositório.** Dados vêm da [PokéAPI](https://pokeapi.co/) e imagens do [PokeAPI/sprites](https://github.com/PokeAPI/sprites); este projeto apenas os baixa e transforma.
- **Pokémon, seus nomes, personagens e marcas são propriedade da Nintendo**, Game Freak e The Pokémon Company. Este é um projeto de estudo sem fins comerciais e sem afiliação a essas empresas.
- A [licença MIT](LICENSE) cobre apenas o código. © 2026 Eliézer M. Murça.
