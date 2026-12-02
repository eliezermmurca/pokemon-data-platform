# Etapa 5.1: filtros instantâneos, novas abas e geração das formas

Esta etapa melhora a aplicação web da [Etapa 5](06-aplicacao-web.md). Para isso, alguns dados novos tiveram de entrar no pipeline.

## 1. O que mudou para o usuário

| Aba | Melhoria |
|---|---|
| Visão geral | Tabela "Média de atributos por tipo" ordenável por coluna (agora com a quantidade de Pokémon). KPI de tipo duplo × tipo único. Novo relatório **Combinações de tipos**: matriz 18×18 clicável e tabela pesquisável e ordenável. |
| Pokédex | Os filtros se aplicam **enquanto se digita ou clica**, sem botão "Buscar". Dá para combinar vários tipos (algum / todos / exatamente), várias gerações e várias categorias. A geração pode ser a da **forma** ou a da **espécie**, e há a opção "só formas que estrearam depois da espécie". Filtros avançados: habilidade, mínimo/máximo de cada atributo, fraco a, resiste a e imune a. Mais 8 ordenações. Os filtros ficam na URL. |
| Ficha do Pokémon | Mostra a geração em que a forma estreou (ex.: Rattata de Alola → Geração 7). Habilidades e golpes viraram links. A tabela de golpes é ordenável. Nova seção de itens que o Pokémon segura na natureza. |
| Golpes | Filtros instantâneos por texto, tipos, classe, **família** (Soco, Chute, Mordida...), **efeitos** (Paralisia, Envenenamento, Faz recuar, Drena HP...), geração, prioridade e faixas de poder, precisão e PP. Todas as colunas são ordenáveis. O gráfico e os KPIs seguem os filtros. Clicar no golpe abre **/golpe/{id}**, com quem aprende, como e em que nível. |
| Comparador | Até **9 Pokémon**, cada um com uma cor. A escolha é digitando o nome, com autocompletar que inclui formas (megas, regionais...). Mostra radar, barras de total, tabela de atributos (maior valor em destaque) e tabela de defesa com contagem de fraquezas e resistências. |
| Novas abas | **Habilidades** (com página de detalhe), **Itens** (com página de detalhe) e **Tipos** (tabela de efetividade completa e calculadora de defesa com 1 ou 2 tipos). |

## 2. Dados novos no pipeline

### 2.1 Ingestão (`ingestion/parsers.py`, `pokeapi_source.py`)

Entraram quatro endpoints novos no dicionário `RESOURCES`. O dlt cria as tabelas bronze automaticamente.

| Endpoint | Função | Para quê |
|---|---|---|
| `pokemon-form` | `parse_pokemon_form` | Saber em que jogo (`version_group`) cada forma estreou. |
| `version-group` | `parse_version_group` | Traduzir o jogo para a geração (`sun-moon` → geração 7). |
| `item` | `parse_item` | Nome, categoria, efeito, sprite, atributos e `held_by` (Pokémon selvagens que seguram o item). Os dois últimos viram as tabelas filhas `item__attributes` e `item__held_by`. |
| `item-category` | `parse_item_category` | Bolso da mochila (Frutas, Pokébolas...). |

Em `parse_move` passamos a ler o bloco `meta` do golpe: `ailment` (condição causada), `ailment_chance`, `flinch_chance`, `drain` (positivo drena, negativo é dano de recuo), `healing`, `crit_rate`, `min_hits`/`max_hits` e `category`.

**Por que a geração da forma não vinha antes?** O endpoint `pokemon-species` só informa a geração da espécie. Rattata é da geração 1, mas o Rattata de Alola só existe a partir de Sun/Moon (geração 7). Essa informação está no `pokemon-form` → `version_group` → `generation`.

### 2.2 Silver (`transformation/silver.py`)

- `build_pokemon_forms(forms, version_groups)`: gera uma linha por Pokémon com `form_generation`. Um Pokémon pode ter várias formas cosméticas (Unown A–Z, por exemplo). Nesse caso usamos a forma padrão dele.
- `build_move_meta(moves)`: adiciona `ailment_pt` (dicionário `AILMENT_PT`), `family` (função `move_family`) e as marcações booleanas `causes_flinch`, `drains`, `heals`, `recoil`, `high_crit` e `multi_hit`.
- `move_family(name)`: **a PokéAPI não classifica golpes como "soco" ou "chute"**. A família é deduzida das palavras do nome em inglês (`mega-punch` → Soco, `thunder-fang` → Mordida), pela lista `MOVE_FAMILIES`. É uma aproximação transparente e documentada na própria página.
- `build_items(items, categories)`: gera nome de exibição, categoria e bolso em português (`POCKET_PT`).

### 2.3 Gold (`sql/gold`)

- `02_dim_pokemon.sql`: novas colunas `form_generation`, `form_region`, `is_mega` e `form_name`. A forma padrão herda a geração da espécie. Uma forma alternativa usa a geração do seu jogo de estreia (e cai na da espécie se não houver jogo).
- `05_abilities.sql`: `ability_display` e `hidden_label`.
- `09_moves.sql`: colunas do bloco meta, família e marcações.
- `11_items.sql` (novo): `dim_item` (com `attributes` agregados e `held_by_count`) e `bridge_pokemon_item`.
- Qualidade (`quality.py`): 20 regras. São novas: `form_generation` não nulo, `item_id` único e "forma alternativa não estreia antes da espécie".

O modelo do Power BI foi regenerado (`bi/build_semantic_model.py`) para incluir as colunas novas. Ao abrir o `.pbip`, clique em **"Atualizar agora"** nos avisos amarelos.

## 3. Como funciona na web

### 3.1 Filtros no navegador (por que não no servidor?)

As páginas de exploração (Pokédex, Golpes, Habilidades, Itens) recebem **a base inteira** embutida como JSON (`{{ dados | tojson }}`). O JavaScript filtra e ordena em memória. São cerca de 1.350 Pokémon, 920 golpes e 2.200 itens, no máximo ~0,7 MB por página, que o navegador filtra em milissegundos. Vantagens:

- Filtros instantâneos a cada tecla, sem uma requisição por tecla.
- Combinações livres (vários tipos, gerações, atributos, fraquezas) sem montar SQL dinâmico para cada caso.
- O `GZipMiddleware` (em `app.py`) compacta a resposta em cerca de 85%.

Para a Pokédex, `Repository.pokedex_dataset()` usa um formato compacto: `t1`/`t2` (tipos), `g` (geração da espécie), `fg` (geração da forma), `st` (atributos), `ab` (ids de habilidades) e `dm` (multiplicador de dano recebido de cada tipo, na ordem de `tipos`). É com o `dm` que os filtros "fraco/resiste/imune" funcionam. Esse cálculo considera só os tipos: habilidades como Levitate não entram.

A API continua tendo a busca no servidor (`GET /api/pokemon?tipos=fire,flying&modo=todos&geracoes=1,7`) para quem consome os dados por fora.

### 3.2 `static/app.js` (utilitários compartilhados)

| Função | O que faz |
|---|---|
| `esc`, `badge` | Escapa HTML; desenha a etiqueta colorida do tipo. |
| `norm` | Remove acentos e caixa ("Elétrico" casa com "eletrico"). |
| `debounce` | Espera ~150 ms sem digitação antes de refiltrar. |
| `urlState` | Lê e grava os filtros na URL com `history.replaceState`. Qualquer busca vira um link compartilhável (ex.: `/pokedex?tipos=fire,flying&modo=exato`). |
| `chips`, `typeChips` | Grupo de botões liga/desliga para seleção múltipla. |
| `DataTable` | Tabela gerada em JS: clique no cabeçalho ordena (números começam do maior), vazios ficam sempre no fim, botão "Mostrar mais". |
| `makeSortable` | Torna ordenável qualquer `<table class="sortable">` montada pelo servidor (usa `data-sort` da célula quando existe). |

### 3.3 Rotas novas

| Página | API | Fonte (Repository) |
|---|---|---|
| `/golpe/{id}` | `GET /api/golpes/{id}` | `move_detail` |
| `/habilidades`, `/habilidade/{id}` | `GET /api/habilidades[/{id}]` | `abilities`, `ability_detail` |
| `/itens`, `/item/{id}` | `GET /api/itens[/{id}]` | `items`, `item_detail` |
| `/tipos` | `GET /api/tipos/efetividade` | `type_matrix` |
| – | `GET /api/combinacoes` | `type_combos` |
| – | `GET /api/pokedex` | `pokedex_dataset` |
| `/comparar?ids=6,9,3` | `GET /api/comparar?ids=...` | `compare(ids)` (até 9) |

Mudanças de contrato:

- `GET /api/golpes` agora devolve uma lista de golpes, cada um com `efeitos`, `family` e `aprendem`.
- `GET /api/comparar` recebe `ids=` em vez de `a`/`b`.
- `GET /api/pokemon` recebe `tipos`, `modo` e `geracoes` como listas separadas por vírgula.

### 3.4 Combinações de tipos

`type_combos()` agrupa por par **não ordenado**: `least(tipo1, tipo2)` e `greatest(...)`. Assim Fogo/Voador e Voador/Fogo contam juntos. Tipo único aparece com `tipo2` nulo (diagonal da matriz). `arg_max(display_name, total)` traz o Pokémon mais forte de cada combinação.

## 4. Testes

- `tests/test_web.py`: gold de exemplo com uma Mega X (forma da geração 6) para testar combinação de tipos, geração da forma, efeitos, quem aprende, habilidades, itens, efetividade, comparador com vários ids e todas as páginas.
- `tests/test_forms_items.py`: parsers e builders novos (geração da forma, família de golpe, dreno × recuo, itens e bolso).

## 5. Ideias para próximas abas

Naturezas (efeito em atributos), berries (sabores e efeitos), locais de encontro por jogo, árvores de evolução com condições (nível, item, troca) e uma aba de "times" (montar 6 Pokémon e ver a cobertura de tipos).
