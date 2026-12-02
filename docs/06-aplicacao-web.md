# Etapa 5: Aplicação web (FastAPI + páginas)

O Power BI é ótimo para análise, mas limita a navegação (ex.: uma ficha de
Pokémon com links entre formas, busca livre, comparador lado a lado). Esta etapa
cria um site próprio, servido em Python, que lê **os mesmos Parquet da gold**.

```
data/gold/*.parquet ──► DuckDB em memória (VIEWs) ──► Repository ──┬──► API REST  /api/...  (JSON)
                                                                   └──► Páginas  /, /pokedex... (HTML + Chart.js)
```

## Como rodar

```powershell
python -m pokemon_platform.web            # http://127.0.0.1:8000
python -m pokemon_platform.web --port 8080
```

Ou opção **9** do `iniciar.bat`. A documentação interativa da API fica em
`/docs` (Swagger) e `/redoc`.

## Ferramentas novas e por quê

| Ferramenta | Para que serve | Por que esta |
|---|---|---|
| **FastAPI** | Framework web: rotas, validação de parâmetros, documentação automática. | Valida tipos pelos *type hints* do Python e gera o Swagger sozinho, o que é ótimo para portfólio. É o framework de API mais usado hoje em Python. |
| **Uvicorn** | Servidor ASGI que executa a aplicação FastAPI. | Servidor padrão recomendado pelo FastAPI. |
| **Jinja2** | Templates HTML com variáveis, laços e macros. | Gera páginas no servidor sem precisar de um projeto JavaScript separado (React etc.). Menos peças, mesmo resultado. |
| **Chart.js** (CDN) | Gráficos interativos no navegador (barras, rosca, radar). | Leve, sem build, com tooltip e legenda prontos. Carregado de `cdn.jsdelivr.net`, versão fixa 4.4.1. |
| **httpx** (dev) | Usado pelo `TestClient` do FastAPI nos testes. | Permite testar as rotas sem subir servidor. |

## Arquivos (`src/pokemon_platform/web/`)

| Arquivo | Papel |
|---|---|
| `repository.py` | Única camada que fala com os dados. Classe `Repository` com uma função por consulta. |
| `api.py` | Rotas JSON em `/api`. Só validam parâmetros e chamam o `Repository`. |
| `pages.py` | Rotas HTML. Mesmo `Repository`, renderizando templates. |
| `app.py` | `create_app(gold_dir)`: monta a aplicação, o `Repository`, os arquivos estáticos e as rotas. |
| `__main__.py` | Permite `python -m pokemon_platform.web` (sobe o Uvicorn). |
| `templates/*.html` | `base.html` (menu e layout), `_macros.html` (etiqueta de tipo, botão de formas, seletores) e uma página por tela. |
| `static/style.css` | Tema visual (vermelho Pokédex, cartões, etiquetas de tipo com a cor oficial). |

## A conexão com os dados (`Repository`)

```python
self.con = duckdb.connect()                      # banco em memória
create view dim_pokemon as select * from read_parquet('data/gold/dim_pokemon.parquet')
```

- **Por que não abrir `data/pokemon.duckdb`?** O DuckDB aceita só um processo
  escrevendo no arquivo. Com o site lendo os Parquet, o pipeline (Prefect) continua
  podendo gravar a qualquer momento.
- **Mesma fonte do Power BI:** web e BI mostram exatamente os mesmos números.
- **VIEW e não cópia:** depois de uma nova execução do pipeline, o site já mostra
  os dados novos, sem reiniciar.
- **Várias requisições ao mesmo tempo:** cada consulta abre `con.cursor()`, a forma
  indicada pelo DuckDB para usar uma conexão em várias threads.
- **Segurança:** todos os valores vindos da URL entram como parâmetros `?` do SQL.
  A única parte "montada" é a coluna do ranking, que vem de um dicionário fixo
  (`RANK_METRICS`), nunca do texto do usuário.
- Se faltar algum Parquet, o `Repository` falha na inicialização com uma mensagem
  dizendo para rodar a transformação.

### Funções do `Repository`

| Função | O que retorna |
|---|---|
| `types()`, `generations()`, `pokemon_options()` | Catálogos para filtros e seletores. |
| `overview(include_forms)` | Indicadores (contagem, % lendários, média, maior total, % dois tipos) e distribuições por geração, tipo e categoria, mais média de atributos por tipo. |
| `search_pokemon(busca, tipo, geracao, categoria, include_forms, limite, pagina)` | Busca paginada por nome ou número, com total de resultados. |
| `pokemon_detail(id)` | Ficha: dados, atributos, habilidades, dano recebido por tipo, formas da espécie e golpes. |
| `ranking(metrica, include_forms, geracao, tipo, n)` | Top N com `rank()` do SQL (empates recebem a mesma posição). |
| `moves(busca, tipo, classe, include_forms, limite)` | Resumo, golpes por tipo e lista ordenada por poder com quantos Pokémon aprendem. |
| `compare(a, b)` | Ficha resumida de dois Pokémon. |

**Formas alternativas:** o filtro `(? or p.is_default)` aparece em quase toda
consulta. Com o botão desligado o parâmetro é `false` e só entram formas padrão;
ligado, `true` e entram todas. É a mesma regra da medida DAX do Power BI.

## API (`/api`)

| Rota | Parâmetros |
|---|---|
| `GET /api/tipos` | (nenhum) |
| `GET /api/resumo` | `formas` |
| `GET /api/pokemon` | `busca`, `tipo`, `geracao` (1-9), `categoria`, `formas`, `limite` (1-200), `pagina` |
| `GET /api/pokemon/{id}` | 404 se não existir |
| `GET /api/rankings` | `metrica` (`total`, `ofensivo`, `defensivo`), `formas`, `geracao`, `tipo`, `n` |
| `GET /api/golpes` | `busca`, `tipo`, `classe` (`Físico`, `Especial`, `Status`), `formas`, `limite` |
| `GET /api/comparar` | `a`, `b` (ids) |

Parâmetros fora do permitido devolvem **422** com a explicação (validação do FastAPI).

## Páginas

| Página | O que mostra |
|---|---|
| `/` Visão geral | Indicadores, Pokémon por geração, por categoria, por tipo (com a cor do tipo) e tabela de média de atributos por tipo. |
| `/pokedex` | Grade com sprite, número, tipos e total. Busca, filtros de tipo, geração e categoria, paginação. |
| `/pokemon/{id}` | Ficha: descrição, dados físicos, linha evolutiva, formas clicáveis, gráfico de atributos, habilidades, dano recebido por tipo (vermelho = fraqueza, verde = resistência, azul = imune) e golpes com filtro instantâneo. |
| `/rankings` | Top 10 total, ofensivo e defensivo, com filtros. |
| `/golpes` | Indicadores, golpes por tipo e tabela por poder. |
| `/comparar` | Dois Pokémon lado a lado: radar de atributos e dano recebido por tipo. |

O botão **Incluir formas alternativas** é um checkbox que reenvia o formulário
(`?formas=1`), então o estado fica na URL e pode ser compartilhado.

Os gráficos recebem os dados já embutidos na página (`{{ data | tojson }}`): uma
única requisição por página, sem chamadas extras do navegador.

## Testes (`tests/test_web.py`)

Criam uma gold de exemplo com 3 Pokémon (Charizard, Charizard Mega X, Blastoise)
em Parquet numa pasta temporária e sobem a aplicação com `create_app(pasta)`.
Verificam: contagem com e sem formas, Mega X liderando o ranking só com formas,
busca e ficha, contagem de quem aprende um golpe, 404/422 e se todas as páginas abrem.
