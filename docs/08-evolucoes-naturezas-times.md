# Etapa 5.2: naturezas, locais de encontro, árvores de evolução e montador de times

## 1. O que mudou para o usuário

| Onde | O que tem |
|---|---|
| **Naturezas** (`/naturezas`) | Explica o que é a natureza e mostra a fórmula. Tem a tabela 5×5 das 25 naturezas (linha = atributo que aumenta, coluna = atributo que reduz, diagonal = neutras), a lista com sabores favoritos e odiados e um **simulador**: escolha um Pokémon, a natureza e o nível para ver os atributos com e sem ela. |
| **Ficha do Pokémon** | **Árvore de evolução** com a condição em cada seta e o caminho até o Pokémon atual em destaque, incluindo formas (ex.: Raichu → Raichu de Alola). Também tem **Onde encontrar**: jogo, geração, local, método, níveis e chance, com filtro por geração e por jogo. |
| **Evoluções** (`/evolucoes`) | Relatório com todas as cadeias desenhadas como árvore e seus galhos. Filtros: Pokémon da cadeia, "só com galhos", número de estágios, forma de evoluir (nível, item, troca, especiais) e mostrar ou não as formas alternativas. Cada cadeia abre em `/evolucao/{id}`, em tela cheia, com a tabela de condições e o ganho de atributos. |
| **Times** (`/times`) | Montador de times com 6 posições e uma ficha por Pokémon: espécie, **forma**, apelido, **shiny**, **habilidade**, **natureza** (com o efeito), **nível**, **IVs**, **EVs**, **item** e **4 golpes** (só os que aquela forma aprende). Os atributos finais são calculados na hora. Também mostra as fraquezas do time e a cobertura ofensiva. Os times ficam salvos no navegador e podem ser compartilhados por link. **Exportar imagem** gera um PNG do time completo. |

## 2. Dados novos no pipeline

### 2.1 Ingestão

| Endpoint | Função | Tabela bronze |
|---|---|---|
| `nature` | `parse_nature` | `nature` (25) |
| `version` | `parse_version` | `version` (53 jogos) |
| `pokemon/{id}/encounters` | `parse_encounters` | `encounter` (~47 mil linhas, 927 Pokémon) |
| `evolution-chain` (já existia) | `flatten_evolution_chain` agora grava `details_json` | `evolution` |

**Encontros não são uma listagem da API.** Para cada Pokémon existe uma URL `/pokemon/{id}/encounters`, e a resposta não diz de qual Pokémon ela é. Por isso:

- O dicionário `DETAIL_ENDPOINTS` em `pokeapi_source.py` diz que `pokemon-encounters` = URLs de `pokemon` + o sufixo `encounters`.
- O `_extract` entrega ao parser `{"url": ..., "data": ...}`, e o id é tirado da URL.

`parse_encounters` resume os detalhes da API em uma linha por (área, jogo, método), com a faixa de níveis e a soma das chances (limitada a 100%). As condições (dia, noite, rádio...) são juntadas em uma coluna.

**Condições de evolução.** A API traz uma lista `evolution_details` por evolução. Há uma entrada por jogo ou variação: o Leafeon, por exemplo, evolui num local específico em alguns jogos e com Leaf Stone em outros. Antes guardávamos só a primeira. Agora `_slim_evolution_detail` limpa cada entrada (tira campos vazios e troca `{name, url}` pelo nome) e todas são gravadas como JSON em `details_json`.

### 2.2 Silver

- `describe_evolution_detail(d)` traduz uma condição para português: `Nível 16`, `Usar Thunder Stone`, `Troca, segurando Kings Rock`, `Subir de nível, amizade ≥ 160, à noite`, `Nível 20, Ataque > Defesa`, `Usar Rage Fist 20x`...
- `describe_evolution(details_json)` junta as condições de todos os jogos, sem repetir, separadas por "· ou ·". Vira a coluna `condition_pt`.
- `build_natures`: atributo aumentado e reduzido em português e marca as 5 neutras (na API elas têm o mesmo atributo dos dois lados).
- `build_versions`: liga jogo → grupo de versões → geração.
- `build_encounters`: nome legível da área (`kanto-route-1-area` → `Kanto Route 1`), método em português (`ENCOUNTER_METHOD_PT`), jogo e geração.

A PokéAPI não tem nomes de naturezas, jogos e locais em português, então eles ficam em inglês. As descrições (atributos, métodos, condições) foram traduzidas.

### 2.3 Gold e qualidade

- `06_fct_evolution.sql`: nova coluna `condition_pt`.
- `12_natures.sql`: `gold.dim_nature`.
- `13_encounters.sql`: `gold.fct_encounter` e `gold.dim_version`.
- Três regras de qualidade novas (23 no total): 25 naturezas com 5 neutras; chance entre 0 e 100 com nível mínimo ≤ máximo; todo encontro com geração.

## 3. Como funciona na web

### 3.1 Árvore de evolução (`evoTree` em `static/app.js`)

`Repository.evolution_nodes(chain_id)` devolve os nós "planos": cada espécie com `de` (a espécie anterior), `condicao`, dados da forma padrão e a lista `formas` (formas alternativas da espécie). O JavaScript:

1. Indexa os nós por espécie e liga cada um ao pai (`de`). Os que não têm pai são as raízes.
2. Desenha recursivamente da esquerda para a direita: card da espécie e, se houver filhos, uma coluna com uma seta (e a condição) para cada galho. O Eevee gera 8 galhos.
3. Com `focusId`, sobe do Pokémon atual até a raiz e marca esse caminho.

A mesma função desenha a árvore na ficha, no relatório e na tela cheia.

### 3.2 Atributos finais (`calcStats` em `static/app.js`)

Usa a fórmula oficial a partir da geração 3:

```
HP     = ⌊(2·Base + IV + ⌊EV/4⌋) · Nível / 100⌋ + Nível + 10
Outros = ⌊(⌊(2·Base + IV + ⌊EV/4⌋) · Nível / 100⌋ + 5) · Natureza⌋     Natureza = 1,1 | 0,9 | 1
```

Conferido com o Garchomp no nível 50 (31 de IV, 0 de EV, natureza Jolly): HP 183 e Velocidade 134. O Shedinja tem sempre 1 de HP.

### 3.3 Montador de times (`templates/times.html`)

- **Catálogo:** `GET /api/times/catalogo` traz os Pokémon com formas, as naturezas e os itens que podem ser segurados (coluna `is_holdable` da `gold.dim_item`). O atributo `holdable` da PokéAPI está incompleto: mega pedras, Z-Crystals, Assault Vest, Heavy-Duty Boots e outros itens novos vêm sem ele. Por isso `11_items.sql` também considera seguráveis as categorias de itens de batalha (`held-items`, `mega-stones`, `z-crystals`, `choice`, `plates`, `memories`...). Habilidades, golpes e atributos de cada Pokémon vêm de `/api/pokemon/{id}` quando ele entra no time e ficam em cache.
- **Onde fica salvo:** `localStorage` do navegador (chave `pdp.times.v1`). Isso permite vários times, duplicar e excluir sem servidor nem login.
- **Compartilhar:** "Copiar link" coloca o time em JSON codificado em base64 no `#t=` da URL. Quem abre recebe uma cópia do time.
- **Trocar de forma:** mantém natureza, nível, IVs, EVs e item. Troca a habilidade se a nova forma não a tiver e apaga os golpes que a forma não aprende.
- **Análise:** "Fraquezas do time" conta quantos membros levam 2x/4x ou resistem a cada tipo e marca um "ponto fraco" quando 3 ou mais são fracos. "Cobertura ofensiva" usa a tabela de efetividade para dizer quais tipos levam dano super efetivo dos golpes de dano escolhidos.
- **Exportar imagem:** desenha o time num `<canvas>` de 1512×1010 px (cabeçalho, 6 cartões com arte oficial normal ou shiny, tipos, habilidade, natureza, item, golpes coloridos pelo tipo e barras dos atributos finais) e baixa como PNG. As imagens vêm do repositório de sprites da PokéAPI no GitHub, que libera CORS. Com `crossOrigin = "anonymous"` o canvas pode ser exportado.

### 3.4 Rotas novas

| Página | API |
|---|---|
| `/naturezas` | `GET /api/naturezas` |
| `/evolucoes`, `/evolucao/{id}` | `GET /api/evolucoes`, `GET /api/evolucoes/{id}` |
| `/times` | `GET /api/times/catalogo` |
| ficha do Pokémon | `GET /api/pokemon/{id}/encontros`. `GET /api/pokemon/{id}` agora traz `evolucao` e `encontros`. |
| – | `GET /api/jogos` |

## 4. Testes

- `tests/test_forms_items.py`: `parse_encounters` (soma de chances, faixa de níveis, condições), condições de evolução de vários jogos traduzidas (Leafeon) e naturezas neutras.
- `tests/test_web.py`: árvore com forma alternativa sob a espécie, resumo de galhos, encontros, naturezas, catálogo do montador e as páginas novas.
