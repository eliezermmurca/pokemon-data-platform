/* Calculadora de dano: fórmula dos jogos principais (geração 5 em diante), na mesma
 * ordem e com os mesmos arredondamentos usados pelos jogos (e pelo Pokémon Showdown).
 *
 *   base = ⌊⌊⌊2·Nível/5 + 2⌋ · Poder · A/D⌋ / 50⌋ + 2
 *   dano = base × clima × crítico × aleatório(85..100%) × STAB × efetividade × queimadura × outros
 *
 * A = Ataque (golpe físico) ou Atq. Esp. (especial) de quem ataca; D = Defesa ou Def. Esp.
 * do alvo, já com estágios (+1, -2...) e itens/habilidades. Cada multiplicador é aplicado
 * com o arredondamento do jogo: "pokeRound" (arredonda .5 para baixo) ou piso.
 * O fator aleatório gera 16 resultados possíveis (85%, 86%, ..., 100%).
 *
 * Antes da fórmula, "moveRules" ajusta o golpe às condições da batalha: status de quem
 * ataca e do alvo, HP atual, peso, velocidade, item e clima (Facade, Hex, Eruption,
 * Low Kick, Gyro Ball, Knock Off, Weather Ball, Foul Play, Body Press, Psyshock...).
 */
const DMG = (() => {
  const pokeRound = x => (x % 1 > 0.5 ? Math.ceil(x) : Math.floor(x));
  const stageMult = s => (s >= 0 ? (2 + s) / 2 : 2 / (2 - s));

  // Status principais (códigos usados na tela)
  const STATUS = {"": "Nenhum", brn: "Queimado", par: "Paralisado", psn: "Envenenado",
                  tox: "Muito envenenado", slp: "Dormindo", frz: "Congelado"};
  const poisoned = s => s === "psn" || s === "tox";

  // Itens que aumentam em 20% o poder de golpes de um tipo
  const TYPE_ITEMS = {
    "Charcoal": "fire", "Mystic Water": "water", "Miracle Seed": "grass", "Magnet": "electric",
    "Never Melt Ice": "ice", "Black Belt": "fighting", "Poison Barb": "poison", "Soft Sand": "ground",
    "Sharp Beak": "flying", "Twisted Spoon": "psychic", "Silver Powder": "bug", "Hard Stone": "rock",
    "Spell Tag": "ghost", "Dragon Fang": "dragon", "Black Glasses": "dark", "Metal Coat": "steel",
    "Fairy Feather": "fairy", "Silk Scarf": "normal",
    "Flame Plate": "fire", "Splash Plate": "water", "Meadow Plate": "grass", "Zap Plate": "electric",
    "Icicle Plate": "ice", "Fist Plate": "fighting", "Toxic Plate": "poison", "Earth Plate": "ground",
    "Sky Plate": "flying", "Mind Plate": "psychic", "Insect Plate": "bug", "Stone Plate": "rock",
    "Spooky Plate": "ghost", "Draco Plate": "dragon", "Dread Plate": "dark", "Iron Plate": "steel",
    "Pixie Plate": "fairy",
  };
  // Habilidades do alvo que anulam um tipo de golpe
  const IMMUNE_ABILITIES = {
    "Levitate": ["ground"], "Flash Fire": ["fire"], "Well Baked Body": ["fire"],
    "Water Absorb": ["water"], "Storm Drain": ["water"], "Dry Skin": ["water"],
    "Volt Absorb": ["electric"], "Lightning Rod": ["electric"], "Motor Drive": ["electric"],
    "Sap Sipper": ["grass"], "Earth Eater": ["ground"],
  };
  const OHKO = ["fissure", "guillotine", "horn-drill", "sheer-cold"];
  // Golpes de dano fixo (não usam a fórmula)
  const FIXED = {
    "seismic-toss": a => a.level, "night-shade": a => a.level, "dragon-rage": () => 40,
    "sonic-boom": () => 20, "super-fang": (a, d) => Math.max(1, Math.floor(d.hpNow / 2)),
    "natures-madness": (a, d) => Math.max(1, Math.floor(d.hpNow / 2)),
    "ruination": (a, d) => Math.max(1, Math.floor(d.hpNow / 2)),
    "endeavor": (a, d) => Math.max(0, d.hpNow - a.hpNow),
    "final-gambit": a => a.hpNow,
  };

  /* Velocidade efetiva: paralisia ×0,5 (geração 7+), Quick Feet ×1,5 com status, Choice Scarf ×1,5. */
  function speed(p) {
    let s = p.stats[5];
    if (p.ability === "Quick Feet" && p.status) s = Math.floor(s * 1.5);
    else if (p.status === "par") s = Math.floor(s / 2);
    if (p.item === "Choice Scarf") s = Math.floor(s * 1.5);
    return Math.max(1, s);
  }

  /* Condições dos golpes: devolve {power, type, cls, atkStat, defStat, defSide, ...} já
   * ajustados à situação da batalha, e explica cada ajuste em notes. */
  function moveRules(atk, def, move, field, notes) {
    const m = {...move, atkStat: move.cls === "Físico" ? 1 : 3, defStat: move.cls === "Físico" ? 2 : 4,
               useTargetAtk: false, ignoreBurn: false};
    const n = move.name, twice = why => { m.power *= 2; notes.push(`${why}: poder ×2.`); };
    const hpRatio = p => p.hpNow / p.stats[0];

    // --- status
    if (n === "facade" && ["brn", "par", "psn", "tox"].includes(atk.status)) {
      twice("Facade com o atacante sob status"); m.ignoreBurn = true;
    }
    if (["hex", "infernal-parade"].includes(n) && def.status) twice(`${move.display} contra alvo com status`);
    if (["venoshock", "barb-barrage"].includes(n) && poisoned(def.status)) twice(`${move.display} contra alvo envenenado`);
    if (n === "smelling-salts" && def.status === "par") twice("Smelling Salts contra alvo paralisado (e cura a paralisia)");
    if (n === "wake-up-slap" && def.status === "slp") twice("Wake-Up Slap contra alvo dormindo (e o acorda)");
    // --- HP
    if (n === "brine" && def.hpNow * 2 <= def.stats[0]) twice("Brine com o alvo em 50% de HP ou menos");
    if (["eruption", "water-spout", "dragon-energy"].includes(n)) {
      m.power = Math.max(1, Math.floor(150 * atk.hpNow / atk.stats[0]));
      notes.push(`${move.display}: poder = 150 × HP atual / HP máximo do atacante = ${m.power}.`);
    }
    if (["flail", "reversal"].includes(n)) {
      const p = Math.floor(48 * atk.hpNow / atk.stats[0]);
      m.power = p <= 1 ? 200 : p <= 4 ? 150 : p <= 9 ? 100 : p <= 16 ? 80 : p <= 32 ? 40 : 20;
      notes.push(`${move.display}: quanto menor o HP do atacante, maior o poder (${m.power}).`);
    }
    if (["crush-grip", "wring-out"].includes(n)) {
      m.power = Math.max(1, Math.floor(120 * hpRatio(def)));
      notes.push(`${move.display}: poder = 120 × HP atual / HP máximo do alvo = ${m.power}.`);
    }
    if (n === "hard-press") {
      m.power = Math.max(1, Math.floor(100 * hpRatio(def)));
      notes.push(`Hard Press: poder = 100 × HP atual / HP máximo do alvo = ${m.power}.`);
    }
    // --- velocidade
    if (n === "gyro-ball") {
      m.power = Math.min(150, Math.floor(25 * speed(def) / speed(atk)) + 1);
      notes.push(`Gyro Ball: poder = 25 × Vel. do alvo (${speed(def)}) / Vel. do atacante (${speed(atk)}) + 1 = ${m.power}.`);
    }
    if (n === "electro-ball") {
      const r = speed(atk) / speed(def);
      m.power = r >= 4 ? 150 : r >= 3 ? 120 : r >= 2 ? 80 : r >= 1 ? 60 : 40;
      notes.push(`Electro Ball: Vel. ${speed(atk)} contra ${speed(def)} (×${r.toFixed(2).replace(".", ",")}) → poder ${m.power}.`);
    }
    // --- peso
    if (["low-kick", "grass-knot"].includes(n)) {
      const w = def.weight;
      m.power = w < 10 ? 20 : w < 25 ? 40 : w < 50 ? 60 : w < 100 ? 80 : w < 200 ? 100 : 120;
      notes.push(`${move.display}: alvo com ${String(w).replace(".", ",")} kg → poder ${m.power}.`);
    }
    if (["heavy-slam", "heat-crash"].includes(n)) {
      const r = atk.weight / Math.max(0.1, def.weight);
      m.power = r >= 5 ? 120 : r >= 4 ? 100 : r >= 3 ? 80 : r >= 2 ? 60 : 40;
      notes.push(`${move.display}: atacante pesa ${r.toFixed(1).replace(".", ",")}× o alvo → poder ${m.power}.`);
    }
    // --- estágios, amizade, item, ordem do turno
    if (["stored-power", "power-trip"].includes(n)) {
      const boosts = Math.max(0, atk.stage);
      m.power = 20 + 20 * boosts;
      notes.push(`${move.display}: 20 + 20 por estágio positivo (conta o estágio de ataque informado: +${boosts}) = ${m.power}.`);
    }
    if (["return", "frustration"].includes(n)) { m.power = 102; notes.push(`${move.display}: poder 102 (amizade máxima / mínima).`); }
    if (n === "knock-off" && def.item) { m.power = Math.floor(m.power * 1.5); notes.push("Knock Off contra alvo segurando item: poder ×1,5."); }
    if (n === "acrobatics" && !atk.item) twice("Acrobatics sem item");
    if (["payback", "revenge", "avalanche"].includes(n) && field.late) twice(`${move.display} agindo depois do alvo / após ser atingido`);
    // --- clima
    if (n === "weather-ball" && field.weather) {
      m.type = field.weather === "sun" ? "fire" : "water"; m.power = 100;
      notes.push(`Weather Ball no ${field.weather === "sun" ? "sol (vira Fogo)" : "chuva (vira Água)"}: poder 100.`);
    }
    if (["solar-beam", "solar-blade"].includes(n) && field.weather === "rain") {
      m.power = Math.floor(m.power / 2); notes.push(`${move.display} na chuva: poder ×0,5.`);
    }
    // --- atributo usado na conta
    if (n === "foul-play") { m.useTargetAtk = true; notes.push("Foul Play: usa o Ataque do alvo."); }
    if (n === "body-press") { m.atkStat = 2; notes.push("Body Press: usa a Defesa do atacante."); }
    if (["psyshock", "psystrike", "secret-sword"].includes(n)) { m.defStat = 2; notes.push(`${move.display}: golpe especial que atinge a Defesa física.`); }
    return m;
  }

  /* Calcula os 16 danos possíveis de UM acerto.
   * atk/def: {level, stats:[hp,atk,def,spa,spd,spe], types, ability, item, stage, status, hpNow, weight}
   * move: {name, display, type, cls: "Físico"|"Especial", power}.
   * field: {crit, weather: ""|"sun"|"rain", screen, late, matrix (efetividade)}. */
  function calc(atk, def, move, field) {
    const notes = [];
    if (move.cls === "Status") return {rolls: [], eff: 1, notes: ["Golpe de status não causa dano."]};
    if (atk.status === "slp" || atk.status === "frz") {
      notes.push(`Atenção: ${STATUS[atk.status].toLowerCase()}, o atacante normalmente não age no turno. O cálculo mostra o dano caso ele aja.`);
    }
    const m = moveRules(atk, def, move, field, notes);

    let eff = 1;
    for (const t of def.types) eff *= field.matrix?.[m.type]?.[t] ?? 1;
    if (IMMUNE_ABILITIES[def.ability]?.includes(m.type)) { eff = 0; notes.push(`${def.ability} anula golpes desse tipo.`); }
    if (eff === 0) return {rolls: Array(16).fill(0), eff, notes: notes.length ? notes : ["O alvo é imune a esse tipo."]};

    if (OHKO.includes(m.name)) {
      if (m.name === "sheer-cold" && def.types.includes("ice")) return {rolls: Array(16).fill(0), eff: 0, notes: ["Sheer Cold não afeta Pokémon do tipo Gelo."]};
      if (atk.level < def.level) return {rolls: Array(16).fill(0), eff: 0, notes: ["Golpes de nocaute em um golpe falham contra alvo de nível maior."]};
      notes.push(`Nocaute em um golpe se acertar (precisão ${30 + atk.level - def.level}%).`);
      return {rolls: Array(16).fill(def.hpNow), eff: 1, notes, fixed: true};
    }
    if (FIXED[m.name]) {
      const v = FIXED[m.name](atk, def);
      notes.push("Dano fixo: não depende de atributos nem de efetividade (só da imunidade).");
      return {rolls: Array(16).fill(v), eff: 1, notes, fixed: true};
    }
    let power = m.power;
    if (!power) return {rolls: [], eff, notes: [...notes, "Este golpe tem poder variável: informe o poder para calcular."]};

    const physical = m.cls === "Físico";
    // --- poder
    let powMod = 1;
    if (atk.ability === "Technician" && power <= 60) { powMod *= 1.5; notes.push("Technician: poder ×1,5."); }
    if (TYPE_ITEMS[atk.item] === m.type) { powMod *= 1.2; notes.push(`${atk.item}: poder ×1,2.`); }
    power = Math.max(1, pokeRound(power * powMod));

    // --- ataque (crítico ignora estágios negativos de quem ataca)
    const src = m.useTargetAtk ? def : atk;
    const aStage = field.crit ? Math.max(0, src.stage) : src.stage;
    let A = Math.floor(src.stats[m.useTargetAtk ? 1 : m.atkStat] * stageMult(m.useTargetAtk ? 0 : aStage));
    if (physical && ["Huge Power", "Pure Power"].includes(atk.ability)) { A *= 2; notes.push(`${atk.ability}: Ataque ×2.`); }
    if (physical && atk.ability === "Guts" && atk.status) { A = Math.floor(A * 1.5); notes.push("Guts com status: Ataque ×1,5 (e ignora a queimadura)."); }
    if (physical && atk.ability === "Toxic Boost" && poisoned(atk.status)) { A = Math.floor(A * 1.5); notes.push("Toxic Boost envenenado: Ataque ×1,5."); }
    if (!physical && atk.ability === "Flare Boost" && atk.status === "brn") { A = Math.floor(A * 1.5); notes.push("Flare Boost queimado: Atq. Esp. ×1,5."); }
    if (physical && atk.item === "Choice Band") { A = Math.floor(A * 1.5); notes.push("Choice Band: Ataque ×1,5."); }
    if (!physical && atk.item === "Choice Specs") { A = Math.floor(A * 1.5); notes.push("Choice Specs: Atq. Esp. ×1,5."); }
    if (def.ability === "Thick Fat" && ["fire", "ice"].includes(m.type)) { A = Math.floor(A / 2); notes.push("Thick Fat do alvo: ataque ×0,5."); }

    // --- defesa (crítico ignora estágios positivos do alvo)
    const dStage = field.crit ? Math.min(0, def.stage) : def.stage;
    let D = Math.floor(def.stats[m.defStat] * stageMult(dStage));
    if (m.defStat === 2 && def.ability === "Marvel Scale" && def.status) { D = Math.floor(D * 1.5); notes.push("Marvel Scale do alvo com status: Defesa ×1,5."); }
    if (m.defStat === 4 && def.item === "Assault Vest") { D = Math.floor(D * 1.5); notes.push("Assault Vest do alvo: Def. Esp. ×1,5."); }
    if (def.item === "Eviolite") { D = Math.floor(D * 1.5); notes.push("Eviolite do alvo: defesa ×1,5."); }
    D = Math.max(1, D);

    // --- fórmula base
    let base = Math.floor(Math.floor(Math.floor(2 * atk.level / 5 + 2) * power * A / D) / 50) + 2;
    if (field.weather === "sun") base = pokeRound(base * (m.type === "fire" ? 1.5 : m.type === "water" ? 0.5 : 1));
    if (field.weather === "rain") base = pokeRound(base * (m.type === "water" ? 1.5 : m.type === "fire" ? 0.5 : 1));
    if (field.crit) base = Math.floor(base * 1.5);

    const stab = atk.types.includes(m.type) ? (atk.ability === "Adaptability" ? 2 : 1.5) : 1;
    const burnHalf = physical && atk.status === "brn" && atk.ability !== "Guts" && !m.ignoreBurn;
    // modificadores finais (encadeados): telas, Life Orb, Expert Belt, Multiscale, Filter...
    let other = 1;
    if (field.screen && !field.crit) { other *= 0.5; notes.push((physical ? "Reflect" : "Light Screen") + ": dano ×0,5."); }
    if (atk.item === "Life Orb") { other *= 1.3; notes.push("Life Orb: dano ×1,3."); }
    if (atk.item === "Expert Belt" && eff > 1) { other *= 1.2; notes.push("Expert Belt: dano ×1,2 no super efetivo."); }
    if (["Multiscale", "Shadow Shield"].includes(def.ability) && def.hpNow >= def.stats[0]) { other *= 0.5; notes.push(`${def.ability}: dano ×0,5 com HP cheio.`); }
    if (["Filter", "Solid Rock", "Prism Armor"].includes(def.ability) && eff > 1) { other *= 0.75; notes.push(`${def.ability}: super efetivo ×0,75.`); }
    if (atk.ability === "Tinted Lens" && eff < 1) { other *= 2; notes.push("Tinted Lens: pouco efetivo ×2."); }

    const rolls = [];
    for (let r = 85; r <= 100; r++) {
      let d = Math.floor(base * r / 100);
      d = pokeRound(d * stab);
      d = Math.floor(d * eff);
      if (burnHalf) d = Math.floor(d / 2);
      d = pokeRound(d * other);
      rolls.push(Math.max(1, d));
    }
    if (stab > 1) notes.unshift(`STAB (mesmo tipo do atacante): ×${stab === 2 ? "2" : "1,5"}.`);
    if (burnHalf) notes.push("Queimado: golpe físico ×0,5.");
    else if (physical && atk.status === "brn" && m.ignoreBurn) notes.push("Facade ignora a redução da queimadura (geração 6+).");
    return {rolls, eff, notes, A, D, power, type: m.type};
  }

  /* Chance de nocautear em N golpes (sem críticos), combinando as 16 variações de cada golpe. */
  function koChances(rolls, hp, maxHits = 4) {
    if (!rolls.length || Math.max(...rolls) === 0) return [];
    let dist = new Map([[0, 1]]);
    const out = [];
    for (let n = 1; n <= maxHits; n++) {
      const next = new Map();
      dist.forEach((p, total) => rolls.forEach(r => {
        const t = Math.min(hp, total + r);
        next.set(t, (next.get(t) || 0) + p / rolls.length);
      }));
      dist = next;
      out.push({hits: n, chance: dist.get(hp) || 0});
      if ((dist.get(hp) || 0) >= 0.9999) break;
    }
    return out;
  }

  // Golpes cujo poder a calculadora deduz sozinha (não precisam do campo "Poder")
  const AUTO_POWER = new Set(["eruption", "water-spout", "dragon-energy", "flail", "reversal", "crush-grip",
    "wring-out", "hard-press", "gyro-ball", "electro-ball", "low-kick", "grass-knot", "heavy-slam",
    "heat-crash", "stored-power", "power-trip", "return", "frustration", ...OHKO, ...Object.keys(FIXED)]);

  return {calc, koChances, stageMult, speed, STATUS, TYPE_ITEMS, AUTO_POWER};
})();
