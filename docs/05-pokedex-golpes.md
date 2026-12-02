# Etapa 4.1: Pokédex, golpes, formas alternativas e rankings dinâmicos

Esta etapa amplia o dashboard da Etapa 4 a partir de três pedidos:

1. Os rankings ignoravam megas e formas regionais, porque usavam uma posição
   **pré-calculada na gold** (`rank_total` etc.), feita só com formas padrão.
2. Faltava um botão explícito para **incluir formas alternativas**.
3. Faltavam relatórios no estilo **Pokédex**: habilidades, atributos, golpes que
   o Pokémon aprende, formas, fraquezas.

## 1. Dados novos (ingestão → silver → gold)

### Ingestão (`ingestion/parsers.py`, `ingestion/pokeapi_source.py`)

| Função | O que faz | Por quê |
|---|---|---|
| `parse_pokemon` (alterada) | Agora devolve a lista `moves` (um registro por golpe que o Pokémon aprende), virando a tabela filha `bronze.pokemon__moves`. | A PokéAPI já manda os golpes no mesmo JSON do Pokémon; antes eles eram descartados. |
| `_latest_learn_detail(details)` | Um golpe tem um registro por versão do jogo. Escolhe o da versão mais recente (maior id do `version_group` na URL), **preferindo** os métodos dos jogos principais: nível, TM/TR, ovo, tutor. | Jogos derivados (ex.: "champions", método `train`) ensinam quase tudo e escondiam a informação útil. |
| `parse_move(data)` | Lê o endpoint `/move/{id}`: tipo, classe (físico/especial/status), poder, precisão, PP, prioridade, geração e efeito curto em inglês (com `$effect_chance` substituído pelo número real). | Detalhe de cada golpe para a página Golpes e a Pokédex. |
| `parse_species` (alterada) | Inclui `genus` ("Flame Pokémon") e `flavor_text` (descrição da Pokédex, versão mais recente em inglês). | Textos da Pokédex. |
| `RESOURCES["move"]` | Registra o endpoint `move` no source dlt (mesmo mecanismo dos outros: listar URLs → baixar em paralelo → parsear). | Reaproveita a conexão HTTP com retry já existente. |

Volume: 938 golpes na bronze e ~102 mil linhas Pokémon × golpe.

### Silver (`transformation/silver.py`)

| Função | O que faz |
|---|---|
| `display_name(col)` | Nome legível: `charizard-mega-x` → `Charizard Mega X`. Usado em Pokémon, espécies, habilidades e golpes. |
| `build_moves(move, types)` | Mantém só golpes de tipos que existem nos jogos (remove `shadow`), traduz a classe (`DAMAGE_CLASS_PT`) e converte a geração em número. |
| `build_pokemon_moves(pokemon_moves, moves)` | Mantém só golpes presentes em `build_moves` (semi join) e traduz o método (`LEARN_METHOD_PT`: Por nível, TM/TR, Ovo, Tutor, Outro). |

### Gold (`sql/gold/*.sql`)

| Arquivo | Tabela | Para quê |
|---|---|---|
| `02_dim_pokemon.sql` | `dim_pokemon` + `evolution_path` | Novas colunas: `display_name`, `form_label` (Padrão/Alternativa), `species_display`, `genus`, `flavor_text`, `evolution_path` ("Charmander → Charmeleon (nível 16) \| ..."). |
| `05_abilities.sql` | `dim_ability`, `bridge_pokemon_ability` | `ability_display` e `hidden_label` (Normal/Oculta). |
| `09_moves.sql` | `dim_move`, `bridge_pokemon_move` | Dimensão de golpes e ponte Pokémon × golpe (nível 0 vira nulo). |
| `10_fct_stat_long.sql` | `fct_stat_long` | Atributos em formato "longo" (uma linha por atributo, com `stat_order` e `stat_label` em português). É o formato que gráficos de barras por atributo precisam. |

Novas regras de qualidade (total 17): golpe único em `dim_move`, par único em
`bridge_pokemon_move`, `display_name` não nulo, 6 atributos por Pokémon em
`fct_stat_long` e todo golpe da ponte existe em `dim_move`.

## 2. Modelo semântico (`bi/build_semantic_model.py`)

### Tabelas novas

- **Do Parquet**: `dim_move`, `bridge_pokemon_move`, `fct_stat_long`, com
  relacionamentos de sentido único para `dim_pokemon` e `dim_move` (sentido
  duplo aqui criaria caminhos ambíguos com as pontes de tipo e habilidade).
- **Calculadas (DAX, sem Parquet)**:
  - `'Opção Formas'` = `DATATABLE(...{"Não"},{"Sim"})`: alimenta o botão.
    Não se relaciona com nada; só é "lida" por uma medida.
  - `Comparar` = `SELECTCOLUMNS(dim_pokemon, ...)`: cópia desconectada da lista
    de Pokémon, para escolher o Pokémon B no Comparador sem mexer no filtro do A.

`fct_stat_long[stat_label]` é ordenada por `stat_order` (`sortByColumn`), para
as barras saírem na ordem do jogo (HP, Ataque, Defesa...).

### Botão "Incluir formas alternativas"

```dax
Incluir Alternativas = SELECTEDVALUE('Opção Formas'[Incluir formas alternativas], "Não") = "Sim"
```

Toda medida que conta ou resume Pokémon passa pela função Python `alt()`:

```dax
VAR _alt = [Incluir Alternativas]
RETURN CALCULATE(<expressão>,
    KEEPFILTERS(FILTER(ALL(dim_pokemon[is_default]), _alt || dim_pokemon[is_default])))
```

- Botão em **Não** (ou nada selecionado): só `is_default = TRUE` → 1.025 Pokémon.
- Botão em **Sim**: todas as formas → 1.351.
- `KEEPFILTERS` preserva qualquer outro filtro já aplicado em `is_default`.

Por que medida e não filtro de página? Um filtro precisaria ser repetido em cada
visual; a medida funciona em qualquer visual automaticamente, e linhas cuja medida
fica em branco somem sozinhas das tabelas.

### Rankings dinâmicos (RANKX)

```dax
Posição Total = IF(NOT ISBLANK([Total Atributos]),
    RANKX(ALLSELECTED(dim_pokemon), [Total Atributos], , DESC))
```

- `[Total Atributos]` já respeita o botão de formas.
- `ALLSELECTED` ranqueia entre os Pokémon **visíveis pelos filtros da página**
  (geração, tipo): escolher "Geração 1" gera o Top 10 da geração 1.
- O Top 10 é um filtro de visual pela medida: `0 < [Posição] <= 10`. O `> 0`
  existe porque o Power BI compara BLANK como 0.
- As colunas `rank_*` continuam na gold (úteis em SQL), mas ficam ocultas no modelo.

### Medidas da Pokédex e do Comparador

- Pokédex: `Nº Pokédex`, `Gênero`, `Descrição`, `Linha Evolutiva`, `Região`,
  `Categoria`, `Taxa de Captura`, `Habitat da Espécie`. Todas leem a **forma
  padrão** da espécie escolhida (`CALCULATE(SELECTEDVALUE(...), is_default = TRUE)`).
- Comparador: `Atributo A`/`Total A`/`Dano A` usam o Pokémon filtrado em
  `dim_pokemon`; `Atributo B`/`Total B`/`Dano B` trocam o filtro pelo id escolhido
  em `Comparar` (`REMOVEFILTERS(dim_pokemon), dim_pokemon[pokemon_id] = _b`).
- Golpes: `Qtd Golpes`, `Poder Médio`, `Precisão Média`, `Qtd Pokémon que Aprendem`,
  `Qtd Golpes Aprendidos` e `Cor do Tipo Golpe` (cor oficial do tipo do golpe).

`check_names()` falha a geração se uma medida tiver o nome de uma coluna da mesma
tabela (o Power BI recusa, sem diferenciar maiúsculas: foi o caso de "Habitat").

## 3. Relatório (`bi/build_report.py`)

| Página | Conteúdo |
|---|---|
| Visão Geral, Atributos por Tipo, Lendários x Comuns, Tipos... | Ganharam o botão de formas (sincronizado entre páginas via `syncGroup`). |
| Rankings | Botão + filtros de geração e tipo; três Top 10 com RANKX. |
| **Pokédex** (página alta, rola na vertical) | Escolha a espécie (abre em Charizard); cartões Nº, espécie, região, categoria, captura, habitat; descrição; linha evolutiva; tabela de formas com sprite, tipos, altura e peso; atributos por forma; habilidades com efeito; matriz de dano recebido por tipo e forma; golpes por tipo; lista de golpes (como aprende e nível). |
| **Golpes** | Filtros de tipo, classe e geração; cartões; golpes por tipo (com a cor do tipo) e por classe; tabela ordenada por poder com quantos Pokémon aprendem. |
| **Comparador** | Escolha A e B (abre em Charizard × Blastoise); totais; atributos lado a lado; dano recebido por tipo de ataque. |

Helpers novos: `in_condition` (filtro "coluna IN valor", também usado para gravar
a seleção inicial de uma segmentação), `top_rank_filter` (filtro por medida),
`toggle` (botão de formas), `color_by` (cor da barra por medida). Tabelas saem sem
linha de total e matrizes sem subtotais.

## Como usar

```powershell
python -m pokemon_platform.ingestion.run        # se ainda não tem golpes na bronze
python -m pokemon_platform.transformation.run
python bi/build_semantic_model.py               # com o Power BI FECHADO
python bi/build_report.py
```

Ao abrir o `.pbip` depois de regerar, o Power BI mostra dois avisos amarelos
("objetos calculados precisam ser atualizados" e "tabelas incompletas"): clique
em **Atualizar agora** nos dois. Isso carrega os Parquet e calcula as tabelas DAX.

## Validação

Aberto no Power BI Desktop: 14 tabelas, 10 relacionamentos, 53 medidas, 8 páginas.
Conferido: botão em Sim muda a contagem de 1.025 para 1.351 e é levado para as
outras páginas; Top 10 total com formas inclui Eternatus Eternamax, Mewtwo Mega X/Y
e Rayquaza Mega; Pokédex de Charizard mostra as 4 formas, habilidades, fraquezas
e golpes; Comparador Charizard (534) × Blastoise (530).
