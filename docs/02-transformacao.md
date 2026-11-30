# Etapa 2: transformação (bronze → silver → gold → Parquet)

## Objetivo

Transformar os dados brutos em um **modelo pronto para análise**, validar a
qualidade e exportar para o Power BI.

## Arquitetura medalhão (bronze, silver, gold)

| Camada | Pergunta que responde | Ferramenta | Onde fica |
|---|---|---|---|
| **Bronze** | "O que a API mandou?" | dlt | schema `bronze` |
| **Silver** | "Quais são os fatos, limpos e padronizados?" | Polars | schema `silver` |
| **Gold** | "O que o negócio/BI precisa consumir?" | SQL (DuckDB) | schema `gold` + `data/gold/*.parquet` |

**Por que separar em camadas:** cada camada tem uma responsabilidade. Se uma
regra de negócio mudar, só a gold é refeita; se a API mudar, só a bronze/silver
são ajustadas. Também permite reprocessar a partir da bronze sem chamar a API de novo.

## Fluxo de execução

```
python -m pokemon_platform.transformation.run
        │
        ├─ connect()            abre data/pokemon.duckdb (escrita)
        ├─ run_silver(con)      bronze ──Polars──> silver   (9 tabelas)
        ├─ run_gold(con)        silver ──SQL────> gold      (sql/gold/01..07)
        ├─ run_quality(con)     12 regras; se falhar, PARA aqui
        └─ export_parquet(con)  gold ──COPY──> data/gold/*.parquet (12 arquivos)
```

Tudo roda em **uma única conexão**, que é fechada ao final (`with connect() as con`).

## Conexões

### Python ↔ DuckDB (`src/pokemon_platform/db.py`)
`connect(read_only=False)` abre o arquivo do banco. Não existe servidor: o
DuckDB roda dentro do próprio processo Python. Regra importante: **só um processo
pode abrir o arquivo para escrita por vez**. Por isso o Power BI lê os arquivos
Parquet, e não o `.duckdb`.

### DuckDB ↔ Polars (Apache Arrow)
- Leitura: `con.sql("select ...").pl()` devolve um DataFrame Polars.
- Escrita: `con.register("_df", df.to_arrow())` expõe o DataFrame ao DuckDB como
  se fosse uma tabela, e `create or replace table ... as select * from _df` grava.

Os dois usam o formato de memória **Apache Arrow**, então os dados passam de um
para o outro **sem conversão linha a linha** (rápido e sem perder tipos).

### DuckDB → Parquet → Power BI
`copy gold.<tabela> to 'data/gold/<tabela>.parquet' (format parquet)` grava cada
tabela gold em um arquivo. No Power BI: *Obter dados → Parquet* (ou *Pasta*).

## Camada silver (`transformation/silver.py`)

Funções `build_*` são **puras** (DataFrame entra, DataFrame sai), por isso têm testes.

| Função | O que faz | Por quê |
|---|---|---|
| `read_bronze` | Lê uma tabela da bronze e remove as colunas técnicas `_dlt_*` | Elas só interessam ao dlt. |
| `write_table` | Grava um DataFrame como tabela do DuckDB | Centraliza a escrita via Arrow. |
| `generation_number` | `"generation-iv"` → `4` | Número ordena e filtra melhor no BI. |
| `build_pokemon` | Pivota tipos (slot 1/2 → `primary_type`/`secondary_type`) e atributos (6 linhas → 6 colunas + `total`); converte dm → m e hg → kg | Um Pokémon por linha é o formato natural para análise. |
| `build_pokemon_types` | Mantém o formato longo (Pokémon, tipo) | Para contar "quantos são do tipo X" considerando os dois tipos. |
| `build_species` | Número da geração + `category` (Lendário, Mítico, Bebê, Comum) | Base do indicador lendários x não lendários. |
| `build_types` | Mantém só os 18 tipos usados por Pokémon | Remove `unknown`, `shadow` e `stellar`, que não são tipos de Pokémon. |
| `build_type_effectiveness` | Matriz 18 x 18 atacante x defensor com multiplicador (2, 1, 0.5, 0) | A API só lista exceções; a matriz completa simplifica os cálculos. |
| `build_abilities`, `build_pokemon_abilities`, `build_generation`, `build_evolution` | Renomeiam e padronizam | Nomes claros e consistentes (`*_id`, `*_name`). |
| `run_silver` | Executa tudo e grava o schema `silver` | Ponto único de execução da camada. |

## Camada gold (`sql/gold/*.sql` + `transformation/gold.py`)

Modelo **dimensional** (estrela): dimensões descrevem, fatos medem.

| Arquivo | Tabela | Tipo | Conteúdo |
|---|---|---|---|
| 01 | `dim_type` | Dimensão | 18 tipos |
| 01 | `dim_type_effectiveness` | Dimensão | Matriz 18 x 18 |
| 02 | `dim_pokemon` | Dimensão | Pokémon + espécie + geração + região + categoria + `type_combo` |
| 03 | `fct_type_defense` | Fato | Dano recebido de cada tipo (18 linhas por Pokémon; tipos duplos multiplicam: ice em dragon/flying = 4x) |
| 04 | `fct_pokemon_stats` | Fato | Atributos, `offensive_score`, `defensive_score`, fraquezas/resistências/imunidades e rankings |
| 05 | `dim_ability`, `bridge_pokemon_ability` | Dimensão + ponte | Habilidades e relação muitos-para-muitos com Pokémon |
| 06 | `fct_evolution` | Fato | Evoluções com ganho de atributos (`total_gain`) |
| 07 | `agg_type_generation`, `agg_stats_by_type`, `agg_stats_by_category`, `agg_type_combo` | Agregados | Indicadores prontos para o dashboard |

**Definições:**
- `offensive_score = attack + sp_attack + speed`
- `defensive_score = hp + defense + sp_defense`
- Rankings (`rank_total`, `rank_offensive`, `rank_defensive`) só para formas padrão
  (`is_default`), para megas e formas alternativas não distorcerem o ranking.
- Agregados consideram apenas `is_default` (uma linha por espécie).

**Funções Python:**

| Função | O que faz |
|---|---|
| `run_sql_folder` | Executa os `.sql` em ordem alfabética; a numeração garante as dependências. |
| `run_gold` | Cria o schema `gold` e executa `sql/gold/`. |
| `gold_tables` | Lista as tabelas do schema `gold`. |
| `export_parquet` | Exporta cada tabela gold para `data/gold/<tabela>.parquet`. |

## Testes de qualidade (`transformation/quality.py`)

Cada regra é uma consulta que **conta violações**; o esperado é zero. Se alguma
falhar, `QualityError` interrompe o pipeline **antes** da exportação, e o Power BI
continua com os Parquet anteriores (válidos).

Regras: chaves únicas (Pokémon, tipo, habilidade), campos obrigatórios sem nulos,
nenhum Pokémon perdido entre silver e gold, matriz de tipos com 324 linhas,
18 multiplicadores por Pokémon, `total` = soma dos 6 atributos, atributos entre 1 e 255.

## Resultado da execução

- Silver: 1.351 Pokémon, 1.025 espécies, 18 tipos, 324 combinações de efetividade.
- Gold: 12 tabelas, 12 testes de qualidade OK, 12 Parquet exportados. Tempo: menos de 1 segundo.
- Conferências: Charizard (fire/flying) tem fraqueza 4x a rock e imunidade a ground;
  lendários têm total médio de 593,9 contra 413,9 dos comuns.

## Como executar

```powershell
.\.venv\Scripts\Activate.ps1
python -m pokemon_platform.ingestion.run        # se a bronze ainda não existir
python -m pokemon_platform.transformation.run
pytest
```
