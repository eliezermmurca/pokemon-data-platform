-- Evoluções "de -> para" com o ganho de atributos.
-- Liga pelo nome da espécie à forma padrão de cada Pokémon.
create or replace table gold.fct_evolution as
select
    e.chain_id,
    e.stage,
    e.from_species,
    e.to_species,
    e.trigger,
    e.min_level,
    e.item,
    e.condition_pt,
    pf.pokemon_id as from_pokemon_id,
    pt.pokemon_id as to_pokemon_id,
    sf.total as from_total,
    st.total as to_total,
    st.total - sf.total as total_gain
from silver.evolution e
left join gold.dim_pokemon pf on pf.species_name = e.from_species and pf.is_default
left join gold.dim_pokemon pt on pt.species_name = e.to_species and pt.is_default
left join silver.pokemon sf on sf.pokemon_id = pf.pokemon_id
left join silver.pokemon st on st.pokemon_id = pt.pokemon_id;
