# Ferramentas do projeto: o que fazem, para que servem e por que foram escolhidas

Cada ferramenta cobre uma etapa do ciclo de vida do dado. A regra de escolha foi:
**ferramentas modernas, gratuitas, que rodam no próprio computador (sem servidor
ou nuvem paga) e que são usadas no mercado de Engenharia de Dados.**

```
PokéAPI ─> Python + dlt ─> DuckDB (bronze) ─> Polars (silver) ─> SQL/DuckDB (gold) ─> Parquet ─> Power BI
                     └──────────────────────── Prefect (orquestração) ───────────────────────┘
```

---

## PokéAPI — fonte dos dados

**O que é:** API REST pública e gratuita com dados de todos os jogos Pokémon
(Pokémon, espécies, tipos, habilidades, evoluções, gerações).

**Para que serve aqui:** é a origem de todos os dados do projeto.

**Por que foi escolhida:**
- Não exige cadastro, chave ou token.
- Dados completos, bem estruturados e mantidos pela comunidade.
- Tem os desafios reais de uma API: paginação, uma requisição por item,
  JSON aninhado e estruturas recursivas (evoluções). Ótimo para portfólio.

---

## Python — linguagem principal

**O que é:** a linguagem mais usada em dados.

**Para que serve aqui:** liga todas as peças: chama a API, roda o dlt, o Polars,
o DuckDB e o Prefect.

**Por que foi escolhida:** todas as outras ferramentas (menos o Power BI) têm
biblioteca Python nativa; é o padrão de mercado para engenharia de dados.

---

## dlt (data load tool) — ingestão

**O que é:** biblioteca Python open source para extrair dados de APIs/arquivos/bancos
e carregá-los em um destino (DuckDB, Postgres, BigQuery, Snowflake...).

**Para que serve aqui:** recebe os registros vindos da PokéAPI e grava a camada
bronze no DuckDB.

**O que ele faz por nós (e que daria trabalho fazer à mão):**
- **Infere o schema**: descobre colunas e tipos a partir dos dados.
- **Cria e evolui as tabelas**: se a API ganhar um campo novo, a coluna aparece.
- **Normaliza JSON**: listas viram tabelas filhas (`pokemon__types`, `pokemon__stats`).
- **Retry automático** nas requisições HTTP (falha de rede, erro 429/5xx).
- **Estratégias de carga**: `replace`, `append` ou `merge` com uma linha de código.
- **Rastreabilidade**: cada carga tem um `_dlt_load_id` e fica registrada em `_dlt_loads`.

**Por que foi escolhido (e não pandas + to_sql, Airbyte, etc.):**
- É só uma biblioteca Python: sem servidor, sem Docker, sem interface para manter
  (diferente do Airbyte).
- Trocar o destino (DuckDB → Postgres/BigQuery) é mudar um parâmetro.
- Ferramenta em ascensão no mercado; aparece cada vez mais em vagas de "Modern Data Stack".

---

## DuckDB — armazenamento e motor SQL analítico

**O que é:** banco de dados analítico **embutido** (como um SQLite, mas otimizado
para análise). Fica em um único arquivo: `data/pokemon.duckdb`.

**Para que serve aqui:** guarda as três camadas (schemas `bronze`, `silver`, `gold`)
e executa as consultas SQL da camada gold.

**Por que foi escolhido (e não Postgres, SQLite ou planilhas):**
- **Zero instalação**: não tem servidor, usuário ou senha; é um `pip install`.
- **Colunar e vetorizado**: agregações (médias, contagens, rankings) são muito
  rápidas, mesmo com milhões de linhas. O Postgres é feito para transações, não análise.
- **SQL completo e moderno**: `group by all`, `exclude`, `filter`, funções de janela.
- **Integra com Polars e Parquet sem cópia** (via Apache Arrow).
- Para um projeto local de análise, é o melhor custo-benefício: o mesmo papel de
  um Snowflake/BigQuery, mas no seu computador.

---

## Parquet — formato de arquivo

**O que é:** formato de arquivo **colunar e comprimido**, padrão em data lakes.

**Para que serve aqui:** a camada gold é exportada para `data/gold/*.parquet`,
que é o que o Power BI lê.

**Por que foi escolhido:**
- O Power BI lê Parquet nativamente; não precisa instalar driver ODBC do DuckDB.
- Preserva os tipos (inteiro, decimal, booleano), ao contrário do CSV.
- Arquivos pequenos e leitura rápida.
- Desacopla o BI do banco: o Power BI pode ler os arquivos enquanto o pipeline
  roda, sem disputar o arquivo do DuckDB.

---

## Polars — transformação da camada silver

**O que é:** biblioteca de DataFrames (como o pandas), escrita em Rust,
multithread e com execução otimizada.

**Para que serve aqui:** limpa e padroniza a bronze: pivota tipos e atributos em
colunas, converte unidades, traduz gerações ("generation-iv" → 4), cria a
categoria (Lendário/Mítico/Bebê/Comum) e monta a matriz de tipos 18 x 18.

**Por que foi escolhido (e não pandas):**
- Muito mais rápido e econômico em memória que o pandas.
- API de expressões (`pl.col(...)`, `when/then`) clara e sem os efeitos colaterais
  do pandas (índices, `SettingWithCopyWarning`).
- Conversa com o DuckDB via Arrow sem copiar dados.
- Permite testar cada transformação como função pura (DataFrame entra, DataFrame sai).

---

## SQL — modelagem da camada gold

**O que é:** a linguagem padrão de consulta a dados, aqui executada pelo DuckDB.

**Para que serve aqui:** monta o modelo dimensional (dimensões, fatos, ponte e
agregados) a partir da silver. Os arquivos ficam em `sql/gold/`.

**Por que SQL nesta camada (e Polars na anterior):**
- A gold é feita de JOINs, agregações e rankings: o ponto forte do SQL.
- É a linguagem que qualquer analista ou recrutador lê sem conhecer Python.
- Mostra no portfólio domínio das duas abordagens (DataFrame e SQL) e o
  critério de quando usar cada uma.

---

## Prefect — orquestração (etapa 3)

**O que é:** orquestrador de pipelines em Python. Define *flows* (o pipeline) e
*tasks* (cada passo), com agendamento, retry, logs e uma interface web.

**Para que vai servir aqui:** executar `ingestão → transformação → testes →
exportação` na ordem certa, de forma agendada e monitorada.

**Por que foi escolhido (e não Airflow):**
- É Python puro: um decorator `@flow`/`@task` transforma funções existentes em pipeline.
- Roda localmente com um comando, sem o conjunto de serviços que o Airflow exige
  (scheduler, webserver, banco de metadados).
- Conceitos (DAG, retry, agendamento, observabilidade) são os mesmos do Airflow,
  então o aprendizado é transferível.

---

## Power BI — visualização (etapa 4)

**O que é:** ferramenta de BI da Microsoft para criar dashboards interativos.

**Para que vai servir aqui:** apresentar os indicadores (distribuição por tipo e
geração, médias de atributos, lendários x comuns, combinações de tipos, rankings).

**Por que foi escolhido:** é a ferramenta de BI mais pedida em vagas no Brasil,
o Power BI Desktop é gratuito e roda no Windows, e lê Parquet nativamente.

---

## Ferramentas de apoio

| Ferramenta | Função | Motivo |
|---|---|---|
| **Git** | Versionamento do código | Histórico de cada etapa e publicação no GitHub. |
| **venv** | Ambiente isolado de Python | As bibliotecas do projeto não interferem em outros projetos. |
| **pyproject.toml** | Declara dependências e configurações | Padrão atual do Python; um único arquivo de configuração. |
| **pytest** | Testes automatizados | Garante que as funções continuam corretas a cada mudança. |
| **ruff** | Linter (verifica estilo e erros comuns) | Extremamente rápido; substitui flake8, isort e outros. |
