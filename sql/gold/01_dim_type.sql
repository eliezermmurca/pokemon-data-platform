-- Dimensão de tipos (18 tipos jogáveis), com a cor oficial de cada tipo.
-- A cor é usada no Power BI (formatação condicional "valor do campo"),
-- assim cada tipo aparece sempre com a mesma cor em todos os gráficos.
create or replace table gold.dim_type as
select
    type_id,
    type_name,
    generation_number as introduced_in_generation,
    case type_name
        when 'normal'   then '#A8A77A'
        when 'fire'     then '#EE8130'
        when 'water'    then '#6390F0'
        when 'electric' then '#F7D02C'
        when 'grass'    then '#7AC74C'
        when 'ice'      then '#96D9D6'
        when 'fighting' then '#C22E28'
        when 'poison'   then '#A33EA1'
        when 'ground'   then '#E2BF65'
        when 'flying'   then '#A98FF3'
        when 'psychic'  then '#F95587'
        when 'bug'      then '#A6B91A'
        when 'rock'     then '#B6A136'
        when 'ghost'    then '#735797'
        when 'dragon'   then '#6F35FC'
        when 'dark'     then '#705746'
        when 'steel'    then '#B7B7CE'
        when 'fairy'    then '#D685AD'
    end as type_color
from silver.type;

-- Matriz de efetividade atacante x defensor (324 linhas).
create or replace table gold.dim_type_effectiveness as
select attacking_type, defending_type, multiplier
from silver.type_effectiveness;
