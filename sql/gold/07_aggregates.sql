-- Agregados prontos para os indicadores do dashboard.
-- Todos consideram apenas formas padrão (is_default).
-- "Por tipo" conta o Pokémon em cada um dos seus tipos (um grass/poison
-- entra em grass e em poison), que é a leitura usual de "quantos são do tipo X".

-- Indicador 1: distribuição por tipo e geração.
create or replace table gold.agg_type_generation as
select
    pt.type_name,
    d.generation_number,
    count(*) as pokemon_count
from silver.pokemon_type pt
join gold.dim_pokemon d using (pokemon_id)
where d.is_default
group by all;

-- Indicador 2: média de atributos por tipo.
create or replace table gold.agg_stats_by_type as
select
    pt.type_name,
    count(*) as pokemon_count,
    round(avg(f.hp), 1) as avg_hp,
    round(avg(f.attack), 1) as avg_attack,
    round(avg(f.defense), 1) as avg_defense,
    round(avg(f.sp_attack), 1) as avg_sp_attack,
    round(avg(f.sp_defense), 1) as avg_sp_defense,
    round(avg(f.speed), 1) as avg_speed,
    round(avg(f.total), 1) as avg_total
from silver.pokemon_type pt
join gold.dim_pokemon d using (pokemon_id)
join gold.fct_pokemon_stats f using (pokemon_id)
where d.is_default
group by all;

-- Indicador 3: lendários x míticos x bebês x comuns.
create or replace table gold.agg_stats_by_category as
select
    d.category,
    count(*) as pokemon_count,
    round(avg(f.total), 1) as avg_total,
    round(avg(f.offensive_score), 1) as avg_offensive,
    round(avg(f.defensive_score), 1) as avg_defensive,
    max(f.total) as max_total,
    min(f.total) as min_total
from gold.dim_pokemon d
join gold.fct_pokemon_stats f using (pokemon_id)
where d.is_default
group by all;

-- Indicador 4: combinações de tipos.
create or replace table gold.agg_type_combo as
select
    d.type_combo,
    d.is_single_type,
    count(*) as pokemon_count,
    round(avg(f.total), 1) as avg_total,
    round(avg(f.weaknesses), 1) as avg_weaknesses
from gold.dim_pokemon d
join gold.fct_pokemon_stats f using (pokemon_id)
where d.is_default
group by all;
