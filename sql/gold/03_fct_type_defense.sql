-- Quanto dano cada Pokémon recebe de cada tipo de ataque.
-- Para Pokémon de dois tipos, os multiplicadores se multiplicam:
--   ex.: ataque ice contra dragon/flying = 2 x 2 = 4 (fraqueza 4x).
-- Resultado: 18 linhas por Pokémon.
create or replace table gold.fct_type_defense as
select
    p.pokemon_id,
    a.type_name as attacking_type,
    e1.multiplier * coalesce(e2.multiplier, 1.0) as multiplier
from silver.pokemon p
cross join silver.type a
join silver.type_effectiveness e1
    on e1.attacking_type = a.type_name
   and e1.defending_type = p.primary_type
left join silver.type_effectiveness e2
    on e2.attacking_type = a.type_name
   and e2.defending_type = p.secondary_type;
