"""Camada silver: dados limpos e padronizados, com Polars.

Bronze = cópia fiel do que veio da API.
Silver = mesmos fatos, porém com nomes claros, unidades convertidas,
         listas "pivotadas" em colunas e códigos traduzidos.

Por que Polars aqui (e não SQL)?
- Pivot (linhas -> colunas), mapeamentos (geração "generation-iv" -> 4) e
  regras condicionais ficam mais legíveis e testáveis em Python.
- As funções `build_*` recebem e devolvem DataFrames, sem tocar no banco,
  então podem ser testadas com dados de exemplo.
"""

import duckdb
import polars as pl

SILVER_SCHEMA = "silver"

ROMAN_TO_INT = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9}

# Nome do atributo na API -> nome da coluna na silver.
STAT_COLUMNS = {
    "hp": "hp",
    "attack": "attack",
    "defense": "defense",
    "special-attack": "sp_attack",
    "special-defense": "sp_defense",
    "speed": "speed",
}

# Relações de dano do ponto de vista do ATACANTE -> multiplicador.
# As relações "_from" são o espelho destas, por isso não são usadas.
EFFECTIVENESS = {"double_damage_to": 2.0, "half_damage_to": 0.5, "no_damage_to": 0.0}


# ---------------------------------------------------------------- utilitários


def generation_number(column: str) -> pl.Expr:
    """'generation-iv' -> 4."""
    return (
        pl.col(column)
        .str.replace("generation-", "")
        .replace_strict(ROMAN_TO_INT, default=None, return_dtype=pl.Int8)
    )


def display_name(column: str) -> pl.Expr:
    """'mr-mime-galar' -> 'Mr Mime Galar' (nome legível para telas e relatórios)."""
    return pl.col(column).str.replace_all("-", " ").str.to_titlecase()


def read_bronze(con: duckdb.DuckDBPyConnection, table: str) -> pl.DataFrame:
    """Lê uma tabela da bronze como DataFrame Polars, sem as colunas técnicas do dlt."""
    df = con.sql(f'select * from bronze."{table}"').pl()
    return df.select([c for c in df.columns if not c.startswith("_dlt")])


def write_table(con: duckdb.DuckDBPyConnection, schema: str, name: str, df: pl.DataFrame) -> None:
    """Grava um DataFrame Polars como tabela no DuckDB (recriando se existir).

    O DuckDB lê o DataFrame direto da memória via Apache Arrow (sem copiar
    para disco), por isso a troca Polars <-> DuckDB é rápida.
    """
    con.register("_df", df.to_arrow())
    con.execute(f'create or replace table {schema}."{name}" as select * from _df')
    con.unregister("_df")


# ---------------------------------------------------------------- builders


def build_pokemon_types(types: pl.DataFrame) -> pl.DataFrame:
    """Formato longo: uma linha por (Pokémon, tipo). Útil para contar por tipo."""
    return types.select("pokemon_id", "slot", "type_name").sort("pokemon_id", "slot")


def build_pokemon(pokemon: pl.DataFrame, types: pl.DataFrame, stats: pl.DataFrame) -> pl.DataFrame:
    """Uma linha por Pokémon com tipos e atributos em colunas.

    - tipos: slot 1 -> primary_type, slot 2 -> secondary_type (pivot)
    - atributos: hp, attack... viram colunas (pivot) + `total`
    - unidades: decímetros -> metros, hectogramas -> quilos
    """
    type_wide = types.with_columns(pl.col("slot").cast(pl.Utf8)).pivot(
        on="slot", index="pokemon_id", values="type_name"
    )
    for slot, col_name in {"1": "primary_type", "2": "secondary_type"}.items():
        if slot in type_wide.columns:
            type_wide = type_wide.rename({slot: col_name})
        else:  # ex.: amostra pequena sem nenhum Pokémon de dois tipos
            type_wide = type_wide.with_columns(pl.lit(None, pl.Utf8).alias(col_name))

    stats_wide = (
        stats.pivot(on="stat_name", index="pokemon_id", values="base_stat")
        .rename(STAT_COLUMNS)
        .with_columns(total=pl.sum_horizontal(list(STAT_COLUMNS.values())))
    )

    return (
        pokemon.rename({"id": "pokemon_id", "name": "pokemon_name"})
        .with_columns(
            display_name=display_name("pokemon_name"),
            height_m=pl.col("height_dm") / 10,
            weight_kg=pl.col("weight_hg") / 10,
        )
        .drop("height_dm", "weight_hg")
        .join(type_wide.select("pokemon_id", "primary_type", "secondary_type"), on="pokemon_id", how="left")
        .join(stats_wide, on="pokemon_id", how="left")
        .sort("pokemon_id")
    )


def build_species(species: pl.DataFrame) -> pl.DataFrame:
    """Espécies com número da geração e categoria (Lendário, Mítico, Bebê, Comum)."""
    return (
        species.rename({"id": "species_id", "name": "species_name"})
        .with_columns(
            species_display=display_name("species_name"),
            generation_number=generation_number("generation"),
            category=pl.when(pl.col("is_legendary"))
            .then(pl.lit("Lendário"))
            .when(pl.col("is_mythical"))
            .then(pl.lit("Mítico"))
            .when(pl.col("is_baby"))
            .then(pl.lit("Bebê"))
            .otherwise(pl.lit("Comum")),
        )
        .drop("generation")
        .sort("species_id")
    )


def build_types(type_df: pl.DataFrame, pokemon_types: pl.DataFrame) -> pl.DataFrame:
    """Mantém só os tipos usados por algum Pokémon (remove 'unknown', 'shadow', 'stellar')."""
    used = pokemon_types.get_column("type_name").unique()
    return (
        type_df.rename({"id": "type_id", "name": "type_name"})
        .filter(pl.col("type_name").is_in(used))
        .with_columns(generation_number=generation_number("generation"))
        .select("type_id", "type_name", "generation_number")
        .sort("type_id")
    )


def build_type_effectiveness(types: pl.DataFrame, relations: pl.DataFrame) -> pl.DataFrame:
    """Matriz completa atacante x defensor com o multiplicador de dano.

    A API só lista as exceções (2x, 0.5x, 0x). Montamos todas as
    combinações (18 x 18 = 324) e preenchemos o resto com 1.0 (dano normal).
    """
    names = types.select("type_id", "type_name")
    known = (
        relations.filter(pl.col("relation").is_in(list(EFFECTIVENESS)))
        .join(names, on="type_id")
        .select(
            pl.col("type_name").alias("attacking_type"),
            pl.col("target_type").alias("defending_type"),
            pl.col("relation").replace_strict(EFFECTIVENESS, return_dtype=pl.Float64).alias("multiplier"),
        )
    )
    grid = names.select(pl.col("type_name").alias("attacking_type")).join(
        names.select(pl.col("type_name").alias("defending_type")), how="cross"
    )
    return (
        grid.join(known, on=["attacking_type", "defending_type"], how="left")
        .with_columns(pl.col("multiplier").fill_null(1.0))
        .sort("attacking_type", "defending_type")
    )


def build_abilities(ability: pl.DataFrame) -> pl.DataFrame:
    return (
        ability.rename({"id": "ability_id", "name": "ability_name"})
        .with_columns(
            ability_display=display_name("ability_name"),
            generation_number=generation_number("generation"),
        )
        .drop("generation")
        .sort("ability_id")
    )


def build_pokemon_abilities(abilities: pl.DataFrame) -> pl.DataFrame:
    return abilities.select("pokemon_id", "ability_name", "is_hidden", "slot").sort("pokemon_id", "slot")


def build_generation(generation: pl.DataFrame) -> pl.DataFrame:
    return generation.rename(
        {"id": "generation_number", "name": "generation_name", "main_region": "region"}
    ).sort("generation_number")


def build_evolution(evolution: pl.DataFrame) -> pl.DataFrame:
    return evolution.sort("chain_id", "stage")


# Classe de dano e método de aprendizado em português, para telas e relatórios.
DAMAGE_CLASS_PT = {"physical": "Físico", "special": "Especial", "status": "Status"}
LEARN_METHOD_PT = {
    "level-up": "Por nível",
    "machine": "TM/TR",
    "egg": "Ovo",
    "tutor": "Tutor",
}


def build_moves(move: pl.DataFrame, types: pl.DataFrame) -> pl.DataFrame:
    """Golpes jogáveis (remove golpes 'shadow' e de tipos inexistentes nos jogos atuais)."""
    return (
        move.rename({"id": "move_id", "name": "move_name"})
        .filter(pl.col("type_name").is_in(types.get_column("type_name").to_list()))
        .with_columns(
            move_display=display_name("move_name"),
            damage_class_pt=pl.col("damage_class").replace_strict(
                DAMAGE_CLASS_PT, default=None, return_dtype=pl.Utf8
            ),
            generation_number=generation_number("generation"),
        )
        .drop("generation")
        .sort("move_id")
    )


def build_pokemon_moves(pokemon_moves: pl.DataFrame, moves: pl.DataFrame) -> pl.DataFrame:
    """Golpes que cada Pokémon aprende, só para golpes existentes em `moves`."""
    return (
        pokemon_moves.join(moves.select("move_id"), on="move_id", how="semi")
        .with_columns(
            learn_method_pt=pl.col("learn_method").replace_strict(
                LEARN_METHOD_PT, default="Outro", return_dtype=pl.Utf8
            )
        )
        .select(
            "pokemon_id", "move_id", "move_name", "learn_method", "learn_method_pt",
            "level_learned_at", "version_group",
        )
        .sort("pokemon_id", "move_id")
    )


# Efeito de status causado pelo golpe (bloco "meta" da API) -> português.
AILMENT_PT = {
    "paralysis": "Paralisia",
    "poison": "Envenenamento",
    "burn": "Queimadura",
    "sleep": "Sono",
    "freeze": "Congelamento",
    "confusion": "Confusão",
    "infatuation": "Paixão",
    "trap": "Aprisionamento",
    "nightmare": "Pesadelo",
    "torment": "Tormento",
    "disable": "Desabilitar",
    "yawn": "Bocejo (sono)",
    "heal-block": "Bloqueio de cura",
    "no-type-immunity": "Anula imunidade",
    "leech-seed": "Drenar (semente)",
    "embargo": "Embargo",
    "perish-song": "Canção da morte",
    "ingrain": "Enraizar",
    "silence": "Silêncio",
    "tar-shot": "Piche",
}

# "Família" do golpe pelo NOME (a PokéAPI não traz marcações como "soco" ou
# "chute"). Ordem importa: vale a primeira família cujo termo aparece no nome.
MOVE_FAMILIES = [
    ("Soco", ["punch"]),
    ("Chute", ["kick", "stomp"]),
    ("Mordida", ["bite", "fang", "crunch", "jaw"]),
    ("Garra / Corte", ["claw", "slash", "cut", "scratch", "blade", "sword"]),
    ("Cabeçada", ["head", "horn", "skull"]),
    ("Raio", ["beam", "ray"]),
    ("Pulso / Aura", ["pulse", "aura", "sphere"]),
    ("Som", ["song", "sing", "roar", "howl", "screech", "voice", "noise", "chant", "growl", "echo"]),
    ("Dança", ["dance"]),
    ("Pó / Esporo", ["powder", "spore"]),
    ("Bomba / Explosão", ["bomb", "explosion", "destruct", "blast", "burst"]),
    ("Chicote / Tentáculo", ["whip", "wrap", "bind", "vine"]),
    ("Proteção", ["protect", "detect", "shield", "guard", "wall", "screen"]),
]


def move_family(name: str) -> str | None:
    tokens = name.split("-")
    for family, terms in MOVE_FAMILIES:
        if any(term in token for token in tokens for term in terms):
            return family
    return None


def build_move_meta(moves: pl.DataFrame) -> pl.DataFrame:
    """Colunas derivadas do bloco meta: efeito em português, família e marcações."""
    return moves.with_columns(
        ailment_pt=pl.col("ailment").replace_strict(AILMENT_PT, default=None, return_dtype=pl.Utf8),
        family=pl.col("move_name").map_elements(move_family, return_dtype=pl.Utf8),
        causes_flinch=pl.col("flinch_chance").fill_null(0) > 0,
        drains=pl.col("drain").fill_null(0) > 0,
        heals=pl.col("healing").fill_null(0) > 0,
        recoil=pl.col("drain").fill_null(0) < 0,
        high_crit=pl.col("crit_rate").fill_null(0) > 0,
        multi_hit=pl.col("max_hits").fill_null(0) > 1,
    )


def build_pokemon_forms(forms: pl.DataFrame, version_groups: pl.DataFrame) -> pl.DataFrame:
    """Uma linha por Pokémon (pokemon_id) com a geração em que a forma estreou.

    Um Pokémon pode ter várias formas cosméticas (ex.: Unown A-Z); usamos a forma
    padrão dele. A geração vem do jogo (version_group) da forma."""
    vg = version_groups.select(
        pl.col("name").alias("version_group"),
        generation_number("generation").alias("form_generation"),
    )
    return (
        forms.sort("is_default", "id", descending=[True, False])
        .unique("pokemon_id", keep="first")
        .join(vg, on="version_group", how="left")
        .select(
            "pokemon_id", pl.col("id").alias("form_id"), "form_name", "is_mega",
            "is_battle_only", "version_group", "form_generation",
        )
        .sort("pokemon_id")
    )


POCKET_PT = {
    "misc": "Diversos", "medicine": "Remédios", "pokeballs": "Pokébolas",
    "machines": "Máquinas (TM/TR)", "berries": "Frutas", "mail": "Cartas",
    "battle": "Batalha", "key": "Itens-chave",
}


def build_items(items: pl.DataFrame, categories: pl.DataFrame) -> pl.DataFrame:
    cats = categories.select(
        pl.col("name").alias("category"),
        pl.col("pocket").replace_strict(POCKET_PT, default="Outros", return_dtype=pl.Utf8)
        .alias("pocket_pt"),
    )
    return (
        items.rename({"id": "item_id", "name": "item_name"})
        .join(cats, on="category", how="left")
        .with_columns(
            item_display=display_name("item_name"),
            category_display=display_name("category"),
            pocket_pt=pl.col("pocket_pt").fill_null("Outros"),
        )
        .sort("item_id")
    )


# ---------------------------------------------------------------- orquestração


def run_silver(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Lê a bronze, aplica os builders e grava o schema silver. Devolve linhas por tabela."""
    con.execute(f"create schema if not exists {SILVER_SCHEMA}")

    pokemon_types = build_pokemon_types(read_bronze(con, "pokemon__types"))
    types = build_types(read_bronze(con, "type"), pokemon_types)
    moves = build_move_meta(build_moves(read_bronze(con, "move"), types))

    tables = {
        "pokemon": build_pokemon(
            read_bronze(con, "pokemon"), pokemon_types, read_bronze(con, "pokemon__stats")
        ),
        "pokemon_type": pokemon_types,
        "species": build_species(read_bronze(con, "pokemon_species")),
        "type": types,
        "type_effectiveness": build_type_effectiveness(
            types, read_bronze(con, "type__damage_relations")
        ),
        "ability": build_abilities(read_bronze(con, "ability")),
        "pokemon_ability": build_pokemon_abilities(read_bronze(con, "pokemon__abilities")),
        "generation": build_generation(read_bronze(con, "generation")),
        "evolution": build_evolution(read_bronze(con, "evolution")),
        "move": moves,
        "pokemon_move": build_pokemon_moves(read_bronze(con, "pokemon__moves"), moves),
        "pokemon_form": build_pokemon_forms(
            read_bronze(con, "pokemon_form"), read_bronze(con, "version_group")
        ),
        "item": build_items(read_bronze(con, "item"), read_bronze(con, "item_category")),
        "item_attribute": read_bronze(con, "item__attributes"),
        "pokemon_held_item": read_bronze(con, "item__held_by").unique().sort("item_id", "pokemon_id"),
    }
    for name, df in tables.items():
        write_table(con, SILVER_SCHEMA, name, df)
    return {name: df.height for name, df in tables.items()}
