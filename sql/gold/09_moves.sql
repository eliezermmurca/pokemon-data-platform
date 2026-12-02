-- Dimensão de golpes.
create or replace table gold.dim_move as
select
    move_id,
    move_name,
    move_display,
    type_name,
    damage_class,
    damage_class_pt,
    power,
    accuracy,
    pp,
    priority,
    generation_number,
    short_effect,
    -- O que o golpe causa (bloco "meta" da PokéAPI).
    target,
    meta_category,
    ailment,
    ailment_pt,
    ailment_chance,
    flinch_chance,
    stat_chance,
    crit_rate,
    drain,
    healing,
    min_hits,
    max_hits,
    family,          -- família pelo nome: Soco, Chute, Mordida...
    causes_flinch,
    drains,
    heals,
    recoil,
    high_crit,
    multi_hit
from silver.move;

-- Ponte Pokémon <-> golpe (muitos-para-muitos): como e em que nível aprende.
create or replace table gold.bridge_pokemon_move as
select
    pm.pokemon_id,
    pm.move_id,
    pm.learn_method,
    pm.learn_method_pt,
    nullif(pm.level_learned_at, 0) as level_learned_at,  -- 0 = não é por nível
    pm.version_group
from silver.pokemon_move pm;
