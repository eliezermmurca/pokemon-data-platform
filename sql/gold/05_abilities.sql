-- Dimensão de habilidades.
create or replace table gold.dim_ability as
select ability_id, ability_name, generation_number, is_main_series, short_effect
from silver.ability;

-- Ponte Pokémon <-> habilidade (relação muitos-para-muitos).
create or replace table gold.bridge_pokemon_ability as
select
    pa.pokemon_id,
    a.ability_id,
    pa.ability_name,
    pa.is_hidden,
    pa.slot
from silver.pokemon_ability pa
left join silver.ability a on a.ability_name = pa.ability_name;
