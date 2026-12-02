# Etapa 5.3: EVs e calculadora de dano

Esta etapa adiciona duas coisas ao montador de times (`/times`):

1. **EVs com limite dos jogos**: contador de pontos restantes, limite por atributo e total.
2. **Calculadora de dano**: a fórmula oficial dos jogos aplicada a um golpe da ficha, com um **dummy de treino** para testar o golpe na prática.

Tudo roda no navegador. Nenhuma tabela nova foi criada no pipeline: a calculadora usa o catálogo que a página já carrega (`/api/times/catalogo`) e os golpes do Pokémon (`/api/pokemon/{id}`). A única mudança no Python foi incluir `move_name`, `priority`, `min_hits` e `max_hits` na lista de golpes do `Repository.pokemon_detail`, para a calculadora saber prioridade e golpes de múltiplos acertos.

## Arquivos

| Arquivo | O que mudou |
|---|---|
| `src/pokemon_platform/web/static/damage.js` | **Novo.** Módulo `DMG` com a fórmula de dano, modificadores e chances de nocaute. |
| `src/pokemon_platform/web/templates/times.html` | EVs com contador, botões "máx", botão "Testar dano" em cada golpe, card da calculadora e dummy. |
| `src/pokemon_platform/web/static/style.css` | Estilos da calculadora, barra de dano, barra de HP e animação do dummy. |
| `src/pokemon_platform/web/repository.py` | Golpes trazem `move_name`, `priority`, `min_hits`, `max_hits`. |
| `tests/test_web.py` | Fixture `dim_move` com `min_hits`/`max_hits`. |

## 1. EVs (Effort Values)

Regras dos jogos (geração 3 em diante):

- Cada atributo aceita no máximo **252** EVs.
- O total do Pokémon é no máximo **510**.
- A cada **4 EVs** o atributo ganha 1 ponto no nível 100, por isso o cálculo usa `floor(EV/4)`.

Como funciona na ficha:

- `evRoom(i)` calcula quanto ainda cabe no atributo `i`: `min(252, 510 - soma_dos_outros)`. Qualquer valor digitado é cortado para esse limite.
- O texto **"restam N pontos para distribuir"** fica acima da tabela de atributos e atualiza a cada mudança.
- O botão **"máx"** de cada atributo preenche o que ainda couber. Exemplo: 252 Atk + 252 Spe deixa 6 para o terceiro atributo.
- A imagem exportada do time mostra os EVs de cada atributo ao lado da barra.

Fórmula dos atributos (já existente em `calcStats`, agora alimentada pelos EVs):

```
HP     = floor((2·Base + IV + floor(EV/4)) · Nível / 100) + Nível + 10
Outros = floor((floor((2·Base + IV + floor(EV/4)) · Nível / 100) + 5) · Natureza)
```

`Natureza` vale 1,1 no atributo que ela aumenta, 0,9 no que diminui e 1,0 nos demais.

## 2. Fórmula de dano

A fórmula segue as gerações 5 em diante, com o mesmo arredondamento usado pelos simuladores de referência (Pokémon Showdown):

```
base = floor( floor( floor(2·Nível/5 + 2) · Poder · A / D ) / 50 ) + 2
```

- `A` é o Ataque (golpe físico) ou o Ataque Especial (golpe especial) do atacante, já com estágios e itens.
- `D` é a Defesa ou a Defesa Especial do alvo.

Depois, os modificadores entram **nesta ordem**, cada um com seu arredondamento:

| Ordem | Modificador | Valor | Arredondamento |
|---|---|---|---|
| 1 | Clima | Sol: Fogo ×1,5 e Água ×0,5; Chuva: o contrário | `pokeRound` |
| 2 | Crítico | ×1,5 | `floor` |
| 3 | Aleatório | 85 a 100, dividido por 100 (16 valores) | `floor` |
| 4 | STAB (mesmo tipo do golpe) | ×1,5; ×2 com Adaptability | `pokeRound` |
| 5 | Efetividade de tipo | ×0, ×0,25, ×0,5, ×1, ×2, ×4 | `floor` |
| 6 | Queimadura (golpe físico) | ×0,5 | `floor` |
| 7 | Outros (telas, Life Orb, Expert Belt, Multiscale, Filter, Tinted Lens...) | multiplicados juntos | `pokeRound` |

`pokeRound` é o arredondamento dos jogos: arredonda para o inteiro mais próximo, mas **0,5 arredonda para baixo**. O dano mínimo é 1, exceto quando o alvo é imune.

### Os 16 valores ("rolls")

O jogo sorteia um número de 85 a 100. Por isso a calculadora mostra a **faixa** (mínimo e máximo), a porcentagem do HP do alvo e os 16 valores possíveis.

### Chance de nocaute (nHKO)

`DMG.koChances(rolls, hp, maxHits = 4)` faz uma convolução dos 16 valores, um golpe por vez, e conta quantas combinações somam pelo menos o HP do alvo. O resultado vira textos como "1HKO garantido" ou "2HKO: 37,5%".

### Estágios

Os estágios vão de −6 a +6: `(2 + n) / 2` para positivos e `2 / (2 − n)` para negativos. No crítico, o jogo ignora estágios negativos do atacante e positivos do defensor, e a calculadora faz o mesmo.

### Habilidades e itens suportados

- **Atacante:** Technician, Huge Power, Pure Power, Guts, Adaptability, Tinted Lens, Choice Band, Choice Specs, Life Orb, Expert Belt, itens de tipo (Charcoal, Mystic Water...) e placas (Flame Plate...).
- **Alvo:** Thick Fat, Multiscale, Shadow Shield, Filter, Solid Rock, Prism Armor, imunidades por habilidade (Levitate, Flash Fire, Water Absorb, Volt Absorb, Sap Sipper...), Assault Vest e Eviolite.
- **Dano fixo:** Seismic Toss e Night Shade (dano = nível), Dragon Rage (40), Sonic Boom (20), e Super Fang, Nature's Madness e Ruination (metade do HP atual).

Golpes com poder variável (por exemplo Low Kick, Gyro Ball ou Eruption) não têm poder fixo na PokéAPI. Nesses casos aparece o campo **"Poder"** para digitar o valor.

## 3. Calculadora na tela de times

- Cada golpe de dano na ficha ganha o botão **"Testar dano"**. Ele abre a calculadora com aquele Pokémon e aquele golpe, levando **a ficha inteira** para o teste. Estágio de ataque e queimadura voltam ao padrão, porque são ajustes da batalha e não da ficha.
- **Atacante:** a função `atkFicha` mostra o resumo da ficha usada no cálculo: sprite (shiny se marcado), nível, tipos, natureza com o atributo que sobe (▲) e o que desce (▼), habilidade, item e a tabela Base / IV / EV / Final. A linha do atributo usado pelo golpe (Ataque ou Ataque Especial) fica destacada. Qualquer mudança na ficha recalcula na hora, porque `renderSlots` chama `calcRefresh`, que lê o time salvo.
- Dá para mudar o estágio de ataque e marcar queimadura para simular a batalha.
- **Alvo:** pode ser qualquer Pokémon da Pokédex, digitado na busca, com nível, EVs de HP/Def/SpD, natureza, habilidade e item. Deixando a busca vazia, o alvo é o **dummy**.
- **Campo:** crítico, clima (sol/chuva) e telas (Reflect/Light Screen).
- **Resultado:** faixa de dano, porcentagem, barra visual, efetividade, chance de nocaute, os 16 valores e notas explicando cada modificador aplicado. Um alvo imune mostra **"Não afeta"**.

## 4. Dummy de treino

O dummy é um alvo configurável: tipos (1 ou 2), HP, Defesa, Defesa Especial e nível. O padrão é base 100 em tudo, nível 50.

- **"Usar golpe no dummy"** sorteia um dos 16 valores, como no jogo. Golpes de múltiplos acertos sorteiam 2 a 5 acertos com as chances dos jogos (35%, 35%, 15%, 15%).
- A barra de HP desce e muda de cor: verde acima de 50%, amarelo até 20% e vermelho abaixo disso.
- Cada acerto entra num registro (log). O dummy treme a cada golpe.
- O dano mostrado nunca passa do HP restante. Um golpe de 85 a 102 num dummy com 81 de HP mostra 81.
- **"Curar"** devolve o HP cheio.

## Validação

Cálculos conferidos à mão contra a fórmula:

| Atacante | Golpe | Alvo | Resultado |
|---|---|---|---|
| Garchomp Nv 50, 252 Atk, Jolly | Earthquake | Dummy padrão (100/100/100, Nv 50) | 85–102 |
| Garchomp Nv 50, 252 Atk, Jolly | Earthquake | Heatran | 328–388 (×4) |
| Garchomp | Stone Edge | Dummy Fogo/Voador | 228–272, 1HKO garantido |
| Garchomp | Earthquake | Rotom com Levitate | Não afeta |

EVs: digitar 252/252/252 resulta em 252, 252 e 6, com "restam 0".

Testes automatizados: `pytest` com 54 testes passando, e `ruff` sem erros.

## Limitações conhecidas

- Só as habilidades e os itens mais comuns em batalha estão modelados (lista acima). Os demais não alteram o dano.
- Terrenos, Tera, Dynamax, Z-Moves, golpes em área (spread ×0,75) e efeitos de golpes específicos (Knock Off, Facade...) não entram.
- Golpes de poder variável precisam do poder digitado.
