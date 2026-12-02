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
 */
const DMG = (() => {
  const pokeRound = x => (x % 1 > 0.5 ? Math.ceil(x) : Math.floor(x));
  const stageMult = s => (s >= 0 ? (2 + s) / 2 : 2 / (2 - s));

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
  // Golpes de dano fixo (não usam a fórmula)
  const FIXED = {
    "seismic-toss": a => a.level, "night-shade": a => a.level, "dragon-rage": () => 40,
    "sonic-boom": () => 20, "super-fang": (a, d) => Math.max(1, Math.floor(d.hpNow / 2)),
    "natures-madness": (a, d) => Math.max(1, Math.floor(d.hpNow / 2)),
    "ruination": (a, d) => Math.max(1, Math.floor(d.hpNow / 2)),
  };

  /* Calcula os 16 danos possíveis de UM acerto.
   * atk/def: {level, stats:[hp,atk,def,spa,spd,spe], types:[..], ability, item, stage, burned}
   * def também tem hpNow (HP atual). move: {name, type, cls: "Físico"|"Especial", power}.
   * field: {crit, weather: ""|"sun"|"rain", screen, matrix (efetividade)}. */
  function calc(atk, def, move, field) {
    const notes = [];
    if (move.cls === "Status") return {rolls: [], eff: 1, notes: ["Golpe de status não causa dano."]};
    let eff = 1;
    for (const t of def.types) eff *= field.matrix?.[move.type]?.[t] ?? 1;
    if (IMMUNE_ABILITIES[def.ability]?.includes(move.type)) { eff = 0; notes.push(`${def.ability} anula golpes desse tipo.`); }
    if (eff === 0) return {rolls: Array(16).fill(0), eff, notes: notes.length ? notes : ["O alvo é imune a esse tipo."]};

    if (FIXED[move.name]) {
      const v = FIXED[move.name](atk, def);
      notes.push("Dano fixo: não depende de atributos nem de efetividade (só da imunidade).");
      return {rolls: Array(16).fill(v), eff: 1, notes, fixed: true};
    }
    let power = move.power;
    if (!power) return {rolls: [], eff, notes: ["Este golpe tem poder variável: informe o poder para calcular."]};

    const physical = move.cls === "Físico";
    // --- poder
    let powMod = 1;
    if (atk.ability === "Technician" && power <= 60) { powMod *= 1.5; notes.push("Technician: poder ×1,5."); }
    if (TYPE_ITEMS[atk.item] === move.type) { powMod *= 1.2; notes.push(`${atk.item}: poder ×1,2.`); }
    power = Math.max(1, pokeRound(power * powMod));

    // --- ataque (crítico ignora estágios negativos de quem ataca)
    let aStage = field.crit ? Math.max(0, atk.stage) : atk.stage;
    let A = Math.floor(atk.stats[physical ? 1 : 3] * stageMult(aStage));
    if (physical && ["Huge Power", "Pure Power"].includes(atk.ability)) { A *= 2; notes.push(`${atk.ability}: Ataque ×2.`); }
    if (physical && atk.ability === "Guts" && atk.burned) { A = Math.floor(A * 1.5); notes.push("Guts: Ataque ×1,5 e ignora a queimadura."); }
    if (physical && atk.item === "Choice Band") { A = Math.floor(A * 1.5); notes.push("Choice Band: Ataque ×1,5."); }
    if (!physical && atk.item === "Choice Specs") { A = Math.floor(A * 1.5); notes.push("Choice Specs: Atq. Esp. ×1,5."); }
    if (def.ability === "Thick Fat" && ["fire", "ice"].includes(move.type)) { A = Math.floor(A / 2); notes.push("Thick Fat do alvo: ataque ×0,5."); }

    // --- defesa (crítico ignora estágios positivos do alvo)
    const dStage = field.crit ? Math.min(0, def.stage) : def.stage;
    let D = Math.floor(def.stats[physical ? 2 : 4] * stageMult(dStage));
    if (!physical && def.item === "Assault Vest") { D = Math.floor(D * 1.5); notes.push("Assault Vest do alvo: Def. Esp. ×1,5."); }
    if (def.item === "Eviolite") { D = Math.floor(D * 1.5); notes.push("Eviolite do alvo: defesa ×1,5."); }
    D = Math.max(1, D);

    // --- fórmula base
    let base = Math.floor(Math.floor(Math.floor(2 * atk.level / 5 + 2) * power * A / D) / 50) + 2;
    if (field.weather === "sun") base = pokeRound(base * (move.type === "fire" ? 1.5 : move.type === "water" ? 0.5 : 1));
    if (field.weather === "rain") base = pokeRound(base * (move.type === "water" ? 1.5 : move.type === "fire" ? 0.5 : 1));
    if (field.crit) base = Math.floor(base * 1.5);

    const stab = atk.types.includes(move.type) ? (atk.ability === "Adaptability" ? 2 : 1.5) : 1;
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
      if (physical && atk.burned && atk.ability !== "Guts") d = Math.floor(d / 2);
      d = pokeRound(d * other);
      rolls.push(Math.max(1, d));
    }
    if (stab > 1) notes.unshift(`STAB (mesmo tipo do atacante): ×${stab === 2 ? "2" : "1,5"}.`);
    if (physical && atk.burned && atk.ability !== "Guts") notes.push("Queimado: golpe físico ×0,5.");
    return {rolls, eff, notes, A, D, power};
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

  return {calc, koChances, stageMult, TYPE_ITEMS};
})();
