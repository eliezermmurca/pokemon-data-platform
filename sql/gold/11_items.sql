-- Dimensão de itens, com bolso da mochila (pocket) e atributos em uma lista de texto.
--
-- is_holdable: o item pode ser segurado por um Pokémon em batalha?
-- O atributo "holdable" da PokéAPI está incompleto: itens mais novos (mega pedras,
-- Z-Crystals, Assault Vest, Heavy-Duty Boots, Booster Energy...) vêm sem atributo nenhum.
-- Por isso também consideramos seguráveis as categorias de itens de batalha.
create or replace table gold.dim_item as
with attrs as (
    select item_id, string_agg(attribute, ', ' order by attribute) as attributes
    from silver.item_attribute group by item_id
)
select
    i.item_id,
    i.item_name,
    -- Z-Crystals existem duas vezes na API: "firium-z--held" (segurado) e "firium-z--bag".
    -- O sufixo vira "Firium Z (segurado)" para não aparecer como "Firium Z  Held".
    regexp_replace(regexp_replace(i.item_display, '\s+Held$', ' (segurado)'), '\s+Bag$', ' (mochila)')
        as item_display,
    i.category,
    i.category_display,
    i.pocket_pt,
    i.fling_power,
    i.short_effect,
    i.flavor_text,
    i.sprite_url,
    a.attributes,
    (select count(*) from silver.pokemon_held_item h where h.item_id = i.item_id) as held_by_count,
    i.item_name not like '%--bag' and (coalesce(a.attributes like '%holdable%', false)
        or i.category in (
            'held-items', 'choice', 'mega-stones', 'z-crystals', 'plates', 'memories', 'jewels',
            'type-enhancement', 'type-protection', 'bad-held-items', 'in-a-pinch', 'picky-healing',
            'medicine', 'scarves', 'species-specific', 'effort-training', 'evolution'
        )) as is_holdable
from silver.item i
left join attrs a using (item_id);

-- Ponte Pokémon <-> item que pode ser encontrado segurando na natureza.
create or replace table gold.bridge_pokemon_item as
select h.pokemon_id, h.item_id
from silver.pokemon_held_item h
join silver.pokemon p on p.pokemon_id = h.pokemon_id;
