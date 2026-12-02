-- Dimensão de itens, com bolso da mochila (pocket) e atributos em uma lista de texto.
create or replace table gold.dim_item as
select
    i.item_id,
    i.item_name,
    i.item_display,
    i.category,
    i.category_display,
    i.pocket_pt,
    i.fling_power,
    i.short_effect,
    i.flavor_text,
    i.sprite_url,
    (select string_agg(a.attribute, ', ' order by a.attribute)
       from silver.item_attribute a where a.item_id = i.item_id) as attributes,
    (select count(*) from silver.pokemon_held_item h where h.item_id = i.item_id) as held_by_count
from silver.item i;

-- Ponte Pokémon <-> item que pode ser encontrado segurando na natureza.
create or replace table gold.bridge_pokemon_item as
select h.pokemon_id, h.item_id
from silver.pokemon_held_item h
join silver.pokemon p on p.pokemon_id = h.pokemon_id;
