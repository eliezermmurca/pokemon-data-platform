-- Dimensão principal: um registro por Pokémon/forma, com dados da espécie.
-- is_default = true marca a forma "oficial" (ex.: charizard); false são
-- formas alternativas (megas, regionais...). Use is_default nos filtros do BI
-- para não contar a mesma espécie duas vezes.
create or replace table gold.dim_pokemon as
select
    p.pokemon_id,
    p.pokemon_name,
    p.is_default,
    s.species_id,
    s.species_name,
    s.generation_number,
    g.region,
    s.category,
    s.is_legendary,
    s.is_mythical,
    s.is_baby,
    p.primary_type,
    p.secondary_type,
    case
        when p.secondary_type is null then p.primary_type
        else p.primary_type || '/' || p.secondary_type
    end as type_combo,
    p.secondary_type is null as is_single_type,
    p.height_m,
    p.weight_kg,
    p.base_experience,
    s.capture_rate,
    s.color,
    s.habitat,
    p.sprite_url
from silver.pokemon p
join silver.species s on s.species_id = p.species_id
left join silver.generation g on g.generation_number = s.generation_number;
