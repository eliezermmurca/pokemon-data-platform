-- Atributos em formato longo (uma linha por Pokémon x atributo).
-- Permite gráficos "atributo no eixo" (Pokédex e comparador) sem precisar
-- de uma medida por atributo. stat_order mantém a ordem oficial do jogo.
create or replace table gold.fct_stat_long as
select pokemon_id, stat_order, stat_label, base_stat
from silver.pokemon
unpivot (
    base_stat for stat_name in (hp, attack, defense, sp_attack, sp_defense, speed)
)
join (
    values
        ('hp', 1, 'HP'),
        ('attack', 2, 'Ataque'),
        ('defense', 3, 'Defesa'),
        ('sp_attack', 4, 'Atq. Especial'),
        ('sp_defense', 5, 'Def. Especial'),
        ('speed', 6, 'Velocidade')
) as labels(stat_name, stat_order, stat_label) using (stat_name);
