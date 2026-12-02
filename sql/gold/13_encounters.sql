-- Onde cada Pokémon aparece na natureza, por jogo (uma linha por área, jogo e método).
create or replace table gold.fct_encounter as
select e.pokemon_id,
       e.location_area,
       e.location_display,
       e.version,
       e.version_display,
       e.version_group,
       e.version_group_order,
       e.generation_number,
       e.method_pt,
       e.min_level,
       e.max_level,
       e.chance,
       e.conditions
from silver.encounter e
join gold.dim_pokemon p using (pokemon_id);

-- Lista de jogos (para filtros), na ordem de lançamento.
create or replace table gold.dim_version as
select version, version_display, version_group, version_group_order, generation_number
from silver.version
order by version_group_order, version;
