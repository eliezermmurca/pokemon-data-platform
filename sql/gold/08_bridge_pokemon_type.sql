-- Ponte Pokémon <-> tipo (muitos-para-muitos), para o Power BI.
-- Um Pokémon grass/poison tem 2 linhas. Filtrar "poison" no BI mostra todos
-- os Pokémon que TÊM esse tipo, em qualquer slot (não só o tipo primário).
create or replace table gold.bridge_pokemon_type as
select
    pt.pokemon_id,
    t.type_id,
    pt.type_name,
    pt.slot,
    case when pt.slot = 1 then 'Primário' else 'Secundário' end as slot_name
from silver.pokemon_type pt
join silver.type t on t.type_name = pt.type_name;
