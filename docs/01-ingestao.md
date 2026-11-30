# Etapa 1: ingestão (PokéAPI → dlt → DuckDB bronze)

## Objetivo

Baixar da PokéAPI os dados necessários para os indicadores e gravá-los,
quase sem tratamento, na camada **bronze** do banco DuckDB.

## Visão geral do fluxo

```
                 HTTPS (GET, JSON)                       arquivo local
PokéAPI  ───────────────────────────>  Python + dlt  ───────────────────>  data/pokemon.duckdb
(pokeapi.co)   pokeapi_client.py       parsers.py                           schema "bronze"
                                       pokeapi_source.py
                                       run.py
```

1. `run.py` cria o **pipeline** dlt e manda executar o **source** da PokéAPI.
2. O source cria um **resource** por endpoint (pokemon, species, type...).
3. Cada resource lista as URLs do endpoint, baixa os detalhes em paralelo
   e passa cada JSON por um **parser**.
4. O dlt recebe os registros, infere o schema, cria as tabelas e grava no DuckDB.

## Arquivos e funções

### `src/pokemon_platform/config.py`
Concentra caminhos e parâmetros (URL da API, caminho do banco, nº de threads).
**Por quê:** mudar algo (ex.: local do banco) exige editar um único lugar.

### `src/pokemon_platform/ingestion/pokeapi_client.py` (conexão com a API)

| Função | O que faz |
|---|---|
| `get_json(url)` | Faz um GET e devolve o JSON. Usa o `requests` do dlt, que já tem **retry com backoff** para falhas de rede, erro 429 (muitas requisições) e 5xx. |
| `list_resource_urls(endpoint, limit)` | Percorre as páginas da listagem (`?limit=&offset=`), seguindo o campo `next` até o fim, e devolve as URLs de detalhe. |
| `fetch_many(urls, max_workers)` | Baixa várias URLs em paralelo com `ThreadPoolExecutor`, mantendo a ordem. |

**Como funciona a conexão:** a PokéAPI é pública, sem login nem token. Cada
chamada é um GET HTTPS que devolve JSON. Não há conexão persistente: cada
requisição abre, responde e fecha (o `requests` reaproveita a conexão TCP
quando possível).

**Por que paralelismo:** a API exige uma requisição por item. São cerca de
3.000 requisições no total; em série levaria vários minutos. Limitamos a 8
threads para respeitar a política de uso justo da PokéAPI.

### `src/pokemon_platform/ingestion/parsers.py` (seleção dos campos)

Funções **puras** (sem rede), por isso são testadas isoladamente.

| Função | Entrada → saída |
|---|---|
| `parse_pokemon` | Pokémon → id, nome, altura, peso, sprite + listas `types`, `stats`, `abilities`. Descarta `moves` (enorme e fora do escopo). |
| `parse_species` | Espécie → geração, lendário, mítico, bebê, taxa de captura, cor, habitat, de quem evolui, id da cadeia de evolução. |
| `parse_type` | Tipo → nome, geração + `damage_relations` achatado (ex.: fire → `double_damage_to` → grass). Base para análise ofensiva/defensiva. |
| `parse_ability` | Habilidade → geração e descrição curta em inglês. |
| `parse_generation` | Geração → região principal e quantidade de espécies. |
| `flatten_evolution_chain` | Árvore de evolução → uma linha por evolução (`from_species` → `to_species`, estágio, gatilho, nível, item). |

**Por que achatar e repetir o id do pai:** o dlt transforma listas em tabelas
filhas (`pokemon__types`, `pokemon__stats`...). Incluindo `pokemon_id` em cada
item, essas tabelas já podem ser unidas por JOIN direto, sem depender das
chaves técnicas do dlt (`_dlt_parent_id`).

**Por que a evolução é achatada na ingestão:** a API devolve uma árvore
recursiva de profundidade variável. Gravada como está, viraria tabelas aninhadas
difíceis de consultar. A forma "de → para" é a mais natural para SQL e BI.

### `src/pokemon_platform/ingestion/pokeapi_source.py` (integração com o dlt)

- `RESOURCES`: mapa *endpoint → (tabela, parser, chave primária)*. Para incluir
  um novo endpoint basta adicionar uma linha.
- `_extract(...)`: gerador genérico (listar → baixar → parsear → `yield`).
- `pokeapi_source(limit, max_workers, endpoints)`: o `@dlt.source`. Cria um
  `dlt.resource` por endpoint com `write_disposition="replace"`.

**Por que `replace`:** os dados mudam raramente e são pequenos. Recriar a tabela
a cada execução é simples, **idempotente** (rodar duas vezes dá o mesmo resultado)
e nunca gera duplicados.

### `src/pokemon_platform/ingestion/run.py` (conexão com o banco)

| Função | O que faz |
|---|---|
| `build_pipeline()` | Cria o `dlt.pipeline` com destino `duckdb` apontando para `data/pokemon.duckdb` e dataset `bronze`. |
| `run_ingestion(...)` | Executa extração, normalização e carga; devolve o relatório (`LoadInfo`). |
| `bronze_row_counts()` | Abre o DuckDB **somente leitura** e conta as linhas de cada tabela da bronze. |
| `main()` | Interface de linha de comando (`--limit`, `--workers`, `--endpoints`). |

**Como funciona a conexão com o DuckDB:** o DuckDB é um banco **embutido**,
sem servidor, guardado em um único arquivo. O dlt abre o arquivo, cria o
schema `bronze` (o `dataset_name`), cria/recria as tabelas e fecha a conexão.
O estado do pipeline (schema inferido, histórico de cargas) fica em
`~/.dlt/pipelines/pokeapi_bronze` e nas tabelas `_dlt_*` do próprio banco.

## Tabelas geradas (schema `bronze`)

| Tabela | Conteúdo | Chave |
|---|---|---|
| `pokemon` | Um registro por Pokémon/forma | `id` |
| `pokemon__types` | Tipos de cada Pokémon (slot 1 e 2) | `pokemon_id` + `slot` |
| `pokemon__stats` | Atributos base (hp, attack, defense, special-attack, special-defense, speed) | `pokemon_id` + `stat_name` |
| `pokemon__abilities` | Habilidades (normal/oculta) | `pokemon_id` + `slot` |
| `pokemon_species` | Dados da espécie (geração, lendário etc.) | `id` |
| `type` | Tipos | `id` |
| `type__damage_relations` | Vantagens/desvantagens entre tipos | `type_id` + `relation` + `target_type` |
| `ability` | Habilidades | `id` |
| `generation` | Gerações | `id` |
| `evolution` | Evoluções "de → para" | `chain_id` + `to_species` |

> Ligação Pokémon ↔ espécie: `pokemon.species_id = pokemon_species.id`.
> Formas alternativas (ids acima de 10000, ex.: mega evoluções) apontam para a mesma espécie.

## Como executar

```powershell
.\.venv\Scripts\Activate.ps1
python -m pokemon_platform.ingestion.run --limit 10   # teste rápido
python -m pokemon_platform.ingestion.run              # carga completa
pytest                                                # testes dos parsers
```

## Testes

`tests/test_parsers.py` valida os parsers com JSONs mínimos, sem rede:
seleção de campos, listas com id do pai, campos opcionais nulos, relações de dano
e evolução com ramificação (ex.: Eevee).
