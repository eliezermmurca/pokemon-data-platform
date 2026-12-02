-- Naturezas: cada uma aumenta 10% de um atributo e reduz 10% de outro
-- (5 são neutras). Usada na aba Naturezas e no montador de times.
create or replace table gold.dim_nature as
select nature_id, nature_name, nature_display, increased_stat, decreased_stat,
       aumenta, diminui, is_neutral, sabor_favorito, sabor_odiado
from silver.nature
order by is_neutral, aumenta, diminui;
