-- Dimensão principal: um registro por Pokémon/forma, com dados da espécie.
-- is_default = true marca a forma "oficial" (ex.: charizard); false são
-- formas alternativas (megas, regionais...). form_label traduz isso para o BI.

-- Cadeia de evolução em texto, por cadeia. Ex.:
--   "Bulbasaur → Ivysaur (nível 16) → Venusaur (nível 32)"
-- Ramificações (Eevee) aparecem como vários trechos separados por " | ".
create or replace table gold.evolution_path as
with edges as (
    select
        e.chain_id,
        e.stage,
        e.to_species,
        sf.species_display as from_display,
        st.species_display as to_display,
        case
            when e.min_level is not null then 'nível ' || e.min_level
            when e.item is not null then replace(e.item, '-', ' ')
            when e.trigger is not null then replace(e.trigger, '-', ' ')
        end as how
    from silver.evolution e
    left join silver.species sf on sf.species_name = e.from_species
    left join silver.species st on st.species_name = e.to_species
)
select
    chain_id,
    coalesce(
        -- trechos "de → para"; a linha da espécie base só serve se não houver evolução
        string_agg(
            from_display || ' → ' || to_display || coalesce(' (' || how || ')', ''),
            ' | ' order by stage, to_species
        ) filter (where from_display is not null),
        max(to_display) || ' (não evolui)'
    ) as evolution_path
from edges
group by chain_id;

create or replace table gold.dim_pokemon as
select
    p.pokemon_id,
    p.pokemon_name,
    p.display_name,
    p.is_default,
    case when p.is_default then 'Padrão' else 'Alternativa' end as form_label,
    s.species_id,
    s.species_name,
    s.species_display,
    s.genus,
    s.flavor_text,
    s.generation_number,
    g.region,
    -- Geração/região em que ESTA forma estreou (Rattata: 1; Rattata de Alola: 7).
    -- Formas padrão usam a geração da espécie; alternativas, a do jogo da forma.
    case when p.is_default then s.generation_number
         else coalesce(f.form_generation, s.generation_number) end as form_generation,
    case when p.is_default then g.region else coalesce(gf.region, g.region) end as form_region,
    coalesce(f.is_mega, false) as is_mega,
    f.form_name,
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
    s.evolution_chain_id,
    ep.evolution_path,
    p.sprite_url
from silver.pokemon p
join silver.species s on s.species_id = p.species_id
left join silver.generation g on g.generation_number = s.generation_number
left join silver.pokemon_form f on f.pokemon_id = p.pokemon_id
left join silver.generation gf on gf.generation_number = f.form_generation
left join gold.evolution_path ep on ep.chain_id = s.evolution_chain_id;
