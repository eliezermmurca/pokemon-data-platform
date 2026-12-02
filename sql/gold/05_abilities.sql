-- Dimensão de habilidades.
create or replace table gold.dim_ability as
select ability_id, ability_name, ability_display, generation_number, is_main_series, short_effect
from silver.ability;

-- Ponte Pokémon <-> habilidade (relação muitos-para-muitos).
-- hidden_label deixa o tipo de habilidade legível no relatório.
create or replace table gold.bridge_pokemon_ability as
select
    pa.pokemon_id,
    a.ability_id,
    pa.ability_name,
    pa.is_hidden,
    case when pa.is_hidden then 'Oculta' else 'Normal' end as hidden_label,
    pa.slot
from silver.pokemon_ability pa
left join silver.ability a on a.ability_name = pa.ability_name;
