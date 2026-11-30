-- Dimensão de tipos (18 tipos jogáveis).
create or replace table gold.dim_type as
select
    type_id,
    type_name,
    generation_number as introduced_in_generation
from silver.type;

-- Matriz de efetividade atacante x defensor (324 linhas).
create or replace table gold.dim_type_effectiveness as
select attacking_type, defending_type, multiplier
from silver.type_effectiveness;
