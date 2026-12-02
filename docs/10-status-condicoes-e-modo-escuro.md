# Etapa 5.4: status, condições dos golpes e modo escuro

Esta etapa completa a calculadora de dano da aba **Times** (ver [09-calculadora-de-dano.md](09-calculadora-de-dano.md)) e adiciona o **modo escuro** a todo o site.

| Arquivo | O que mudou |
|---|---|
| `src/pokemon_platform/web/static/damage.js` | `STATUS`, `speed()`, `moveRules()` e `AUTO_POWER`. `calc()` agora considera status, HP atual, peso, velocidade e item. |
| `src/pokemon_platform/web/templates/times.html` | Campos de status, HP atual e "age depois do alvo"; no dummy, velocidade base e peso; item "Outro item" e status no alvo. |
| `src/pokemon_platform/web/templates/base.html` | Botão de tema (🌙/☀️), script que aplica o tema antes de a página aparecer e cores dos gráficos por tema. |
| `src/pokemon_platform/web/static/style.css` | Bloco `:root[data-theme="dark"]` com as cores escuras. |
| `src/pokemon_platform/web/pages.py` | Função `asset()`: CSS/JS com `?v=` (data de modificação) para o navegador não usar cópia antiga. |
| `tests/test_web.py` | Teste do botão de tema e das URLs versionadas. |

## 1. Status no atacante e no alvo

Os dois lados têm um campo **Status**: Nenhum, Queimado, Paralisado, Envenenado, Muito envenenado, Dormindo ou Congelado (`DMG.STATUS`).

**Efeitos do status de quem ataca:**

| Situação | Efeito no cálculo |
|---|---|
| Queimado, golpe físico | Dano ×0,5. Não vale com Guts nem com Facade. |
| Guts com qualquer status | Ataque ×1,5. |
| Toxic Boost envenenado | Ataque ×1,5 (golpes físicos). |
| Flare Boost queimado | Atq. Esp. ×1,5 (golpes especiais). |
| Facade queimado, paralisado ou envenenado | Poder ×2 (70 → 140), e a queimadura não reduz o dano (geração 6+). |
| Paralisado | Velocidade ×0,5 (geração 7+). Afeta Gyro Ball e Electro Ball. Quick Feet troca isso por ×1,5. |
| Dormindo ou congelado | Aviso de que o atacante normalmente não age. O dano é mostrado caso ele aja. |

**Efeitos do status do alvo:**

| Golpe ou habilidade | Condição | Efeito |
|---|---|---|
| Hex, Infernal Parade | Alvo com qualquer status | Poder ×2 |
| Venoshock, Barb Barrage | Alvo envenenado | Poder ×2 |
| Smelling Salts | Alvo paralisado | Poder ×2 |
| Wake-Up Slap | Alvo dormindo | Poder ×2 |
| Marvel Scale (habilidade do alvo) | Alvo com status | Defesa ×1,5 |

## 2. Condições dos golpes (`moveRules`)

Antes da fórmula, `moveRules(atk, def, move, field, notes)` ajusta o golpe à situação da batalha. Ela devolve uma cópia do golpe com poder, tipo e atributos ajustados, e escreve em `notes` o motivo de cada ajuste. As notas aparecem embaixo do resultado.

| Grupo | Golpes | Regra aplicada |
|---|---|---|
| HP do atacante | Eruption, Water Spout, Dragon Energy | Poder = 150 × HP atual / HP máximo |
| | Flail, Reversal | Tabela por `⌊48 × HP atual / HP máximo⌋`: 200, 150, 100, 80, 40 ou 20 |
| HP do alvo | Brine | Poder ×2 com o alvo em 50% de HP ou menos |
| | Crush Grip, Wring Out / Hard Press | Poder = 120 (ou 100) × HP atual / HP máximo do alvo |
| Velocidade | Gyro Ball | Poder = ⌊25 × Vel. alvo / Vel. atacante⌋ + 1, até 150 |
| | Electro Ball | Razão Vel. atacante / Vel. alvo: ≥4 → 150, ≥3 → 120, ≥2 → 80, ≥1 → 60, senão 40 |
| Peso | Low Kick, Grass Knot | Peso do alvo: <10 kg → 20, <25 → 40, <50 → 60, <100 → 80, <200 → 100, senão 120 |
| | Heavy Slam, Heat Crash | Razão de pesos: ≥5 → 120, ≥4 → 100, ≥3 → 80, ≥2 → 60, senão 40 |
| Estágios | Stored Power, Power Trip | 20 + 20 por estágio positivo (usa o estágio de ataque informado) |
| Amizade | Return, Frustration | 102 (amizade máxima / mínima) |
| Item | Knock Off | Poder ×1,5 se o alvo segura item |
| | Acrobatics | Poder ×2 se o atacante não segura item |
| Ordem do turno | Payback, Revenge, Avalanche | Poder ×2 com "Age depois do alvo / foi atingido no turno" marcado |
| Clima | Weather Ball | No sol vira Fogo, na chuva vira Água; poder 100 |
| | Solar Beam, Solar Blade | Poder ×0,5 na chuva |
| Atributo usado | Foul Play | Usa o Ataque do alvo |
| | Body Press | Usa a Defesa do atacante |
| | Psyshock, Psystrike, Secret Sword | Golpe especial contra a Defesa física |
| Dano fixo | Endeavor, Final Gambit | HP do alvo menos HP do atacante / HP atual do atacante |
| Nocaute em um golpe | Fissure, Guillotine, Horn Drill, Sheer Cold | Dano = HP atual do alvo. Falha contra alvo de nível maior; Sheer Cold não afeta tipo Gelo. Precisão = 30% + diferença de níveis. |

De onde vêm os dados:

- **Peso:** `weight_kg` da ficha do Pokémon (`/api/pokemon/{id}`). No dummy, o campo "Peso (kg)".
- **Velocidade:** atributo final da ficha (com IV, EV e natureza). No alvo, a velocidade base do Pokémon ou do campo "Vel. base" do dummy, com 0 EV. Choice Scarf multiplica por 1,5.
- **HP atual do atacante:** campo "HP atual (%)". O HP do alvo é o da barra do dummy, que desce a cada golpe testado.

`DMG.AUTO_POWER` lista os golpes cujo poder a calculadora deduz sozinha. Para eles, o campo "Poder (variável)" fica escondido.

## 3. Modo escuro

**Só as cores mudam;** o layout é o mesmo.

- **Botão 🌙/☀️** no menu, ao lado de "API". A escolha fica salva no navegador (`localStorage`, chave `pdp.tema`). Sem escolha salva, o site segue o tema do sistema operacional (`prefers-color-scheme`).
- **Sem "piscar":** um script pequeno no `<head>` de `base.html` define `<html data-theme="dark|light">` antes de o CSS carregar. Assim a página já abre com as cores certas.
- **CSS:** as cores principais já eram variáveis (`--bg`, `--card`, `--text`, `--muted`, `--line`). O bloco `:root[data-theme="dark"]` redefine essas variáveis e ajusta as poucas cores fixas: fundos brancos, tons pastel de fraquezas e resistências, matriz de tipos, árvore de evolução, barras de dano e HP.
- **Gráficos (Chart.js):** `applyTheme()` troca a cor do texto, a cor da grade e o contorno das fatias, e chama `update()` em todos os gráficos abertos.
- **Exceção:** a imagem exportada do time continua com fundo claro, porque é um arquivo para compartilhar.

## 4. Versão dos arquivos estáticos

Depois de uma atualização, o navegador podia continuar usando o `style.css` antigo do cache. Era o que fazia o modo escuro "não aparecer" até um recarregamento forçado.

`asset(path)` em `pages.py` gera a URL com a data de modificação do arquivo, como em `/static/style.css?v=1796229492`. Quando o arquivo muda, a URL muda e o navegador baixa a versão nova. Ela está registrada como função global do Jinja (`templates.env.globals["asset"]`) e é usada em `base.html` e `times.html`.

## Validação

Casos conferidos no navegador com `DMG.calc`. Atacante: Garchomp Nv. 50, 252 Atk. Alvo: dummy Normal com base 100/100/100, Nv. 50.

| Caso | Resultado |
|---|---|
| Facade sem status | 40–48 (poder 70) |
| Facade queimado, sem Guts | 80–95 (poder 140, sem redução da queimadura) |
| Facade queimado com Guts | 120–142 |
| Earthquake queimado | 42–51 (metade de 85–102) |
| Hex contra alvo paralisado do tipo Normal | Não afeta (Fantasma × Normal), poder já dobrado |
| Low Kick contra alvo de 150 kg | Poder 100 |
| Reversal com 5 de HP | Poder 200 |
| Knock Off contra alvo com item | Poder 97 (65 × 1,5) |
| Weather Ball no sol | Vira Fogo, poder 100 |
| Fissure | Dano = HP do alvo, precisão 30% |

Testes: 55 passando (`pytest --ignore tests/test_orchestration.py`) e `ruff` sem erros.

## Limitações

- Stored Power conta só o estágio de ataque informado, porque a tela não tem campos para os outros estágios.
- Foul Play usa o Ataque do alvo sem estágio, porque o estágio do alvo informado é o de defesa.
- Golpes com sequência própria de acertos (Triple Axel, Population Bomb) usam a regra geral de múltiplos acertos.
