-- Fato de atributos: um registro por Pokémon com atributos, índices e rankings.
--
-- offensive_score = attack + sp_attack + speed
--   (quem bate forte, físico ou especial, e age primeiro)
-- defensive_score = hp + defense + sp_defense
--   (quanto dano aguenta)
-- Rankings calculados só entre as formas padrão (is_default), para não
-- misturar megas/formas alternativas no ranking oficial.
create or replace table gold.fct_pokemon_stats as
with defense_summary as (
    select
        pokemon_id,
        count(*) filter (where multiplier > 1) as weaknesses,
        count(*) filter (where multiplier > 0 and multiplier < 1) as resistances,
        count(*) filter (where multiplier = 0) as immunities
    from gold.fct_type_defense
    group by pokemon_id
),
base as (
    select
        p.pokemon_id,
        p.is_default,
        p.hp, p.attack, p.defense, p.sp_attack, p.sp_defense, p.speed,
        p.total,
        p.attack + p.sp_attack + p.speed as offensive_score,
        p.hp + p.defense + p.sp_defense as defensive_score,
        d.weaknesses, d.resistances, d.immunities
    from silver.pokemon p
    left join defense_summary d using (pokemon_id)
)
select
    * exclude (is_default),
    case when is_default then rank() over (partition by is_default order by total desc) end
        as rank_total,
    case when is_default then rank() over (partition by is_default order by offensive_score desc) end
        as rank_offensive,
    case when is_default then rank() over (partition by is_default order by defensive_score desc) end
        as rank_defensive
from base;
