# Etapa 4: dashboards no Power BI

## Objetivo

Apresentar os indicadores do projeto em um dashboard interativo, lendo os
arquivos Parquet da camada gold.

## Como abrir

- Pelo menu: `iniciar.bat` → opção **8. Abrir dashboard no Power BI**.
- Ou dê duplo clique em `bi\PokemonDataPlatform.pbip`.

Para atualizar os dados: rode o pipeline (opção 1 do menu) e, no Power BI,
clique em **Página Inicial → Atualizar**.

**Em outro computador:** a pasta dos Parquet é o parâmetro `PastaGold`.
Ajuste em **Página Inicial → Transformar dados → Editar parâmetros**, ou rode
`python bi/build_semantic_model.py` no novo PC (ele grava o caminho certo).

## Formato do projeto: `.pbip` em vez de `.pbix`

| | `.pbix` (tradicional) | `.pbip` (projeto Power BI) |
|---|---|---|
| Conteúdo | Um arquivo binário compactado | Pastas com arquivos de texto (TMDL e JSON) |
| Git | Não dá para ver o que mudou | Cada medida, tabela e visual é uma linha revisável |
| Geração por código | Impossível | O modelo e as páginas são gerados por scripts Python |

**Por que `.pbip`:** é o formato recomendado pela Microsoft para versionamento e
mostra no portfólio práticas de "BI como código".

```
bi/
├── PokemonDataPlatform.pbip                 ← abre o projeto
├── PokemonDataPlatform.SemanticModel/       ← modelo (dados, relacionamentos, DAX)
│   └── definition/
│       ├── model.tmdl, database.tmdl
│       ├── expressions.tmdl                 ← parâmetro PastaGold
│       ├── relationships.tmdl
│       └── tables/*.tmdl                    ← uma tabela por arquivo, com medidas
├── PokemonDataPlatform.Report/              ← relatório (páginas e visuais)
│   ├── definition/pages/<página>/visuals/<visual>/visual.json
│   └── StaticResources/RegisteredResources/ ← tema importado
├── build_semantic_model.py                  ← gera o modelo
├── build_report.py                          ← gera as páginas
└── tema-pokemon.json                        ← tema visual
```

## Conexão: Power BI → Parquet

Cada tabela do modelo tem uma consulta Power Query (linguagem M):

```
let
    Fonte = Parquet.Document(File.Contents(PastaGold & "\dim_pokemon.parquet"))
in
    Fonte
```

- `File.Contents` lê o arquivo do disco; `Parquet.Document` interpreta o Parquet
  já com os tipos corretos (inteiro, decimal, texto, booleano).
- Modo **Import**: o Power BI copia os dados para a memória dele. Os gráficos ficam
  rápidos e o arquivo do DuckDB nunca é aberto pelo Power BI (sem conflito de acesso).
- Os dados só mudam quando você clica em **Atualizar**.

## Modelo semântico (`build_semantic_model.py`)

### Tabelas (9)

| Tabela | Papel |
|---|---|
| `dim_pokemon` | Dimensão central: nome, geração, região, categoria, tipos, sprite |
| `dim_type` | 18 tipos com a cor oficial (`type_color`) |
| `dim_ability` | Habilidades |
| `dim_type_effectiveness` | Matriz 18 x 18 atacante x defensor |
| `fct_pokemon_stats` | Atributos, índices e rankings |
| `fct_type_defense` | Dano recebido de cada tipo |
| `fct_evolution` | Evoluções e ganho de atributos |
| `bridge_pokemon_type` | Ponte Pokémon ↔ tipo (nova na gold, `08_bridge_pokemon_type.sql`) |
| `bridge_pokemon_ability` | Ponte Pokémon ↔ habilidade |

Os agregados `agg_*` da gold **não** entram: as medidas DAX calculam o mesmo
resultado e ainda respeitam os filtros (geração, categoria...).

### Relacionamentos (7)

```
dim_type ──1:N── bridge_pokemon_type ──N:1 (⇄)── dim_pokemon ──1:N── fct_pokemon_stats
dim_ability ─1:N─ bridge_pokemon_ability ─N:1 (⇄)─┘        ├──1:N── fct_type_defense
                                                           └──1:N── fct_evolution (to_pokemon_id)
```

- **Por que filtro nos dois sentidos (⇄) nas pontes:** ao selecionar o tipo
  "poison", o filtro vai de `dim_type` para a ponte e precisa "subir" até
  `dim_pokemon`. Assim aparecem todos os Pokémon com poison em qualquer slot.
- **Por que `fct_type_defense` não se liga a `dim_type`:** criaria dois caminhos
  de `dim_type` até a mesma tabela (ambiguidade, que o Power BI não permite).
  O tipo atacante é usado direto da coluna `attacking_type`.

### Medidas DAX (22)

Todas as medidas de contagem e média aplicam `dim_pokemon[is_default] = TRUE()`,
para megas e formas alternativas não contarem duas vezes a mesma espécie.

| Pasta | Medidas |
|---|---|
| Contagens | Qtd Pokémon, Qtd Lendários, Qtd Míticos, % Lendários e Míticos, Qtd Tipos Duplos, % Tipos Duplos |
| Atributos | Média Total, Média HP/Ataque/Defesa/Ataque Especial/Defesa Especial/Velocidade, Maior Total |
| Índices | Média Índice Ofensivo/Defensivo, Média Fraquezas, Média Resistências |
| Tipos | Cor do Tipo, Dano Médio Recebido, Multiplicador |
| Evolução | Ganho Médio na Evolução |

Exemplos:

```DAX
Qtd Pokémon = CALCULATE(COUNTROWS(dim_pokemon), dim_pokemon[is_default] = TRUE())
% Lendários e Míticos = DIVIDE([Qtd Lendários] + [Qtd Míticos], [Qtd Pokémon])
Cor do Tipo = SELECTEDVALUE(dim_type[type_color])
```

- `CALCULATE` muda o contexto de filtro (aqui: só formas padrão).
- `DIVIDE` evita erro de divisão por zero.
- `SELECTEDVALUE` devolve a cor quando há um único tipo no contexto (cada barra do gráfico).

**Detalhes do gerador:** colunas e tipos são lidos do DuckDB (`describe gold.<tabela>`);
os `lineageTag` são UUIDs determinísticos (mesmo objeto = mesmo id), então regerar
não polui o histórico do Git; ids e códigos (`*_id`, geração, rankings) ficam sem
soma automática.

## Relatório (`build_report.py`)

5 páginas, 24 visuais, cobrindo os 5 indicadores do plano:

| Página | Visuais | Indicador |
|---|---|---|
| **Visão Geral** | 5 cartões (Pokémon, % lendários e míticos, média total, maior total, % dois tipos), filtros de geração e categoria, colunas por geração, rosca por categoria, barras por tipo com a cor oficial | Distribuição por tipo e geração |
| **Atributos por Tipo** | Matriz com as médias dos 6 atributos por tipo, barras ofensivo x defensivo | Média de atributos por tipo |
| **Lendários x Comuns** | Colunas com médias por categoria, tabela com sprites ordenada por total, dispersão ofensivo x defensivo colorida por categoria | Lendários x não lendários |
| **Tipos, Habilidades e Evoluções** | Matriz de efetividade 18 x 18, tabela de combinações de tipos, habilidades mais comuns, ganho médio ao evoluir por gatilho | Evoluções, habilidades e combinações |
| **Rankings** | Top 10 total, ofensivo e defensivo, com sprites | Rankings ofensivo e defensivo |

**Funções do gerador:**

| Função | O que faz |
|---|---|
| `measure()` / `column()` | Montam a referência a um campo do modelo no formato do Power BI. |
| `visual()` | Monta um visual: tipo, posição, campos por papel (eixo, valores, legenda), título, ordenação, filtros e formatação. |
| `card()`, `slicer()`, `ranking()` | Atalhos para visuais repetidos. |
| `top_n_filter()` | Filtro do visual "rank <= 10". |
| `default_only_filter()` | Filtro do visual "só formas padrão". Necessário nos rankings porque o Power BI compara rank vazio (BLANK) como 0, o que deixaria passar formas alternativas no "<= 10". |
| `TYPE_COLOR` | Formatação condicional: a cor de cada barra vem da medida `Cor do Tipo`. |
| `CATEGORICAL_AXIS` | Eixo das gerações como categorias (1, 2, 3...), não escala contínua. |

**Importante:** rode os geradores com o Power BI **fechado**. Se ele estiver
aberto e você salvar, ele sobrescreve os arquivos gerados.

## Tema (`tema-pokemon.json`)

Paleta inspirada em Pokémon (vermelho, azul e amarelo), fundo cinza claro,
cartões brancos com borda arredondada. Foi importado em
**Design → Importar tema** e fica salvo dentro do relatório (`StaticResources`).

## Validação

O projeto foi aberto no Power BI Desktop 2.160: o modelo carregou as 9 tabelas,
os 7 relacionamentos foram aceitos, e as 5 páginas renderizaram com dados.
Conferências: 1.025 espécies, 9,2% lendárias ou míticas, média total 427,7,
maior total 720 (Arceus), 51,3% com dois tipos.
