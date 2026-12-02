"""Acesso aos dados da camada gold para a aplicação web (somente leitura).

Conexão: um DuckDB **em memória** com uma VIEW para cada Parquet de data/gold/.
Por que não abrir data/pokemon.duckdb?
- O DuckDB permite um único processo escrevendo no arquivo. Se o site abrisse o
  .duckdb, o pipeline (Prefect) não conseguiria gravar enquanto o site estivesse no ar.
- Os Parquet da gold são o "contrato" de saída da plataforma (o Power BI também
  lê deles). Ler os mesmos arquivos mantém web e BI mostrando os mesmos números.
- Como são VIEWs (e não cópias), uma nova execução do pipeline aparece no site
  sem reiniciar nada.

Concorrência: o FastAPI atende rotas síncronas em várias threads. Cada consulta
usa `con.cursor()`, que é a forma indicada pelo DuckDB de compartilhar uma
conexão entre threads.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

GOLD_TABLES = [
    "dim_pokemon",
    "dim_type",
    "dim_type_effectiveness",
    "dim_ability",
    "dim_move",
    "dim_item",
    "fct_pokemon_stats",
    "fct_stat_long",
    "fct_type_defense",
    "bridge_pokemon_type",
    "bridge_pokemon_ability",
    "bridge_pokemon_move",
    "bridge_pokemon_item",
    "fct_evolution",
    "dim_nature",
    "dim_version",
    "fct_encounter",
]

# Métricas aceitas no ranking -> coluna em fct_pokemon_stats.
RANK_METRICS = {"total": "total", "ofensivo": "offensive_score", "defensivo": "defensive_score"}

# Filtro reaproveitado em quase toda consulta: com ? = false, só formas padrão.
FORMS_FILTER = "(? or p.is_default)"

# Categoria do bloco "meta" do golpe -> etiqueta de efeito em português.
META_TAGS = {
    "net-good-stats": "Aumenta atributos",
    "damage-raise": "Aumenta atributos",
    "damage-lower": "Reduz atributos do alvo",
    "ohko": "Nocaute em 1 golpe",
    "force-switch": "Força troca",
    "field-effect": "Efeito de campo",
    "whole-field-effect": "Efeito de campo",
    "swagger": "Confunde e aumenta atributo",
}


def move_tags(m: dict[str, Any]) -> list[str]:
    """Etiquetas de efeito de um golpe, usadas no filtro "Efeitos" da aba Golpes."""
    tags = [m["ailment_pt"]] if m.get("ailment_pt") else []
    flags = [
        ("causes_flinch", "Faz recuar"),
        ("drains", "Drena HP"),
        ("heals", "Cura"),
        ("recoil", "Dano de recuo"),
        ("high_crit", "Crítico alto"),
        ("multi_hit", "Vários acertos"),
    ]
    tags += [label for key, label in flags if m.get(key)]
    if (m.get("priority") or 0) > 0:
        tags.append("Prioridade")
    if m.get("meta_category") in META_TAGS:
        tags.append(META_TAGS[m["meta_category"]])
    return tags


class Repository:
    def __init__(self, gold_dir: Path):
        missing = [t for t in GOLD_TABLES if not (gold_dir / f"{t}.parquet").exists()]
        if missing:
            raise FileNotFoundError(
                f"Parquet da gold não encontrados em {gold_dir}: {missing}. "
                "Rode a transformação primeiro (python -m pokemon_platform.transformation.run)."
            )
        self.con = duckdb.connect()  # em memória
        for table in GOLD_TABLES:
            path = (gold_dir / f"{table}.parquet").as_posix()
            self.con.execute(f"create view {table} as select * from read_parquet('{path}')")

    # ------------------------------------------------------------ utilitários

    def _rows(self, sql: str, params: list | tuple = ()) -> list[dict[str, Any]]:
        cur = self.con.cursor()
        try:
            result = cur.execute(sql, list(params))
            cols = [d[0] for d in result.description]
            # DECIMAL vira float: o JSON (API e gráficos) não serializa Decimal.
            return [
                {c: float(v) if isinstance(v, Decimal) else v for c, v in zip(cols, row)}
                for row in result.fetchall()
            ]
        finally:
            cur.close()

    def _one(self, sql: str, params: list | tuple = ()) -> dict[str, Any] | None:
        rows = self._rows(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------ catálogos

    def types(self) -> list[dict[str, Any]]:
        return self._rows("select type_name, type_color from dim_type order by type_id")

    def generations(self) -> list[int]:
        rows = self._rows(
            "select distinct generation_number as g from dim_pokemon "
            "where generation_number is not null order by g"
        )
        return [r["g"] for r in rows]

    def pokemon_options(self) -> list[dict[str, Any]]:
        """Lista curta (id, nome, sprite) para a busca do Comparador."""
        return self._rows(
            "select pokemon_id, display_name, sprite_url from dim_pokemon "
            "order by is_default desc, species_id, pokemon_id"
        )

    # ------------------------------------------------------------ visão geral

    def overview(self, include_forms: bool = False) -> dict[str, Any]:
        f = [include_forms]
        kpis = self._one(
            f"""
            select count(*) as pokemon,
                   avg(case when p.category in ('Lendário', 'Mítico') then 1 else 0 end)
                       as pct_lendarios,
                   avg(s.total) as media_total,
                   max(s.total) as maior_total,
                   avg(case when p.is_single_type then 0 else 1 end) as pct_tipo_duplo,
                   count(*) filter (where not p.is_single_type) as qtd_tipo_duplo,
                   count(*) filter (where p.is_single_type) as qtd_tipo_unico
            from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
            where {FORMS_FILTER}
            """,
            f,
        )
        by_generation = self._rows(
            f"""select p.generation_number as geracao, count(*) as qtd
                from dim_pokemon p where {FORMS_FILTER} group by 1 order by 1""",
            f,
        )
        by_type = self._rows(
            f"""select t.type_name, t.type_color, count(*) as qtd
                from bridge_pokemon_type b
                join dim_pokemon p using (pokemon_id)
                join dim_type t using (type_id)
                where {FORMS_FILTER} group by 1, 2 order by qtd desc""",
            f,
        )
        by_category = self._rows(
            f"""select p.category as categoria, count(*) as qtd
                from dim_pokemon p where {FORMS_FILTER} group by 1 order by qtd desc""",
            f,
        )
        stats_by_type = self._rows(
            f"""select t.type_name, t.type_color, count(*) as qtd,
                       round(avg(s.hp), 1) as hp, round(avg(s.attack), 1) as ataque,
                       round(avg(s.defense), 1) as defesa, round(avg(s.sp_attack), 1) as atq_esp,
                       round(avg(s.sp_defense), 1) as def_esp, round(avg(s.speed), 1) as velocidade,
                       round(avg(s.total), 1) as total
                from bridge_pokemon_type b
                join dim_pokemon p using (pokemon_id)
                join fct_pokemon_stats s using (pokemon_id)
                join dim_type t using (type_id)
                where {FORMS_FILTER} group by 1, 2 order by total desc""",
            f,
        )
        return {
            "kpis": kpis,
            "por_geracao": by_generation,
            "por_tipo": by_type,
            "por_categoria": by_category,
            "atributos_por_tipo": stats_by_type,
            "combinacoes": self.type_combos(include_forms),
        }

    def type_combos(self, include_forms: bool = False) -> list[dict[str, Any]]:
        """Combinações de tipos (par não ordenado: fogo/voador = voador/fogo).

        Tipo único aparece com tipo2 vazio. Usado na matriz e na tabela da visão geral."""
        return self._rows(
            f"""select least(p.primary_type, coalesce(p.secondary_type, p.primary_type)) as tipo1,
                       case when p.secondary_type is null then null
                            else greatest(p.primary_type, p.secondary_type) end as tipo2,
                       count(*) as qtd, round(avg(s.total), 1) as media_total,
                       max(s.total) as maior_total,
                       arg_max(p.display_name, s.total) as destaque
                from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
                where {FORMS_FILTER}
                group by 1, 2 order by qtd desc, tipo1, tipo2""",
            [include_forms],
        )

    # ------------------------------------------------------------ Pokédex

    def pokedex_dataset(self) -> dict[str, Any]:
        """TODOS os Pokémon (com formas) em formato compacto para a Pokédex.

        A página filtra no navegador, o que deixa os filtros instantâneos e
        combináveis (vários tipos, gerações, atributos, fraquezas...) sem uma
        requisição por tecla digitada. São ~1.350 linhas: cabe folgado em memória.
        `dm` traz o multiplicador de dano recebido na ordem de `tipos`."""
        tipos = [t["type_name"] for t in self.types()]
        pokemon = self._rows(
            """select p.pokemon_id as id, p.species_id as sp, p.display_name as n,
                      p.sprite_url as s, p.primary_type as t1, p.secondary_type as t2,
                      p.generation_number as g, p.form_generation as fg, p.form_region as fr,
                      p.category as c, p.is_default as d, p.is_mega as m,
                      [s.hp, s.attack, s.defense, s.sp_attack, s.sp_defense, s.speed, s.total]
                          as st,
                      coalesce((select list(b.ability_id order by b.slot)
                                  from bridge_pokemon_ability b
                                 where b.pokemon_id = p.pokemon_id
                                   and b.ability_id is not null), []) as ab,
                      (select list(d.multiplier order by t.type_id)
                         from fct_type_defense d join dim_type t on t.type_name = d.attacking_type
                        where d.pokemon_id = p.pokemon_id) as dm
               from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
               order by p.species_id, p.is_default desc, p.pokemon_id"""
        )
        habilidades = self._rows(
            """select distinct a.ability_id as id, a.ability_display as n
               from dim_ability a join bridge_pokemon_ability b using (ability_id) order by n"""
        )
        return {"tipos": tipos, "habilidades": habilidades, "pokemon": pokemon}

    def search_pokemon(
        self,
        busca: str | None = None,
        tipos: list[str] | None = None,
        modo: str = "qualquer",
        geracoes: list[int] | None = None,
        categoria: str | None = None,
        include_forms: bool = False,
        limite: int = 60,
        pagina: int = 1,
    ) -> dict[str, Any]:
        """Busca paginada no servidor (para a API). `modo`: "qualquer" = tem algum dos
        tipos; "todos" = tem todos os tipos informados (combinação)."""
        where = [FORMS_FILTER]
        params: list[Any] = [include_forms]
        if busca:
            where.append("(lower(p.display_name) like ? or cast(p.species_id as varchar) = ?)")
            params += [f"%{busca.lower()}%", busca.strip()]
        if tipos:
            has = "(p.primary_type = ? or p.secondary_type = ?)"
            joiner = " and " if modo == "todos" else " or "
            where.append("(" + joiner.join([has] * len(tipos)) + ")")
            for t in tipos:
                params += [t, t]
        if geracoes:
            where.append(f"p.form_generation in ({', '.join('?' * len(geracoes))})")
            params += geracoes
        if categoria:
            where.append("p.category = ?")
            params.append(categoria)
        cond = " and ".join(where)
        total = self._one(f"select count(*) as n from dim_pokemon p where {cond}", params)["n"]
        rows = self._rows(
            f"""select p.pokemon_id, p.species_id, p.display_name, p.form_label, p.sprite_url,
                       p.primary_type, p.secondary_type, p.generation_number, p.form_generation,
                       p.category, s.total
                from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
                where {cond}
                order by p.species_id, p.is_default desc, p.pokemon_id
                limit ? offset ?""",
            [*params, limite, (max(pagina, 1) - 1) * limite],
        )
        return {"total": total, "pagina": pagina, "limite": limite, "itens": rows}

    def pokemon_detail(self, pokemon_id: int) -> dict[str, Any] | None:
        info = self._one(
            """select p.*, s.hp, s.attack, s.defense, s.sp_attack, s.sp_defense, s.speed,
                      s.total, s.offensive_score, s.defensive_score,
                      s.weaknesses, s.resistances, s.immunities
               from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
               where p.pokemon_id = ?""",
            [pokemon_id],
        )
        if info is None:
            return None
        pid = [pokemon_id]
        return {
            "info": info,
            "atributos": self._rows(
                "select stat_label, base_stat from fct_stat_long where pokemon_id = ? "
                "order by stat_order",
                pid,
            ),
            "habilidades": self._rows(
                """select b.ability_id, a.ability_display, b.hidden_label, a.short_effect
                   from bridge_pokemon_ability b left join dim_ability a using (ability_id)
                   where b.pokemon_id = ? order by b.slot""",
                pid,
            ),
            "defesa": self._rows(
                """select d.attacking_type as type_name, t.type_color, d.multiplier
                   from fct_type_defense d join dim_type t on t.type_name = d.attacking_type
                   where d.pokemon_id = ? order by d.multiplier desc, t.type_id""",
                pid,
            ),
            "formas": self._rows(
                """select pokemon_id, display_name, form_label, sprite_url, primary_type,
                          secondary_type, form_generation
                   from dim_pokemon where species_id = ?
                   order by is_default desc, pokemon_id""",
                [info["species_id"]],
            ),
            "golpes": self._rows(
                """select m.move_id, m.move_name, m.move_display, m.type_name, m.damage_class_pt,
                          m.power, m.accuracy, m.pp, m.priority, m.min_hits, m.max_hits,
                          b.learn_method_pt, b.level_learned_at, m.short_effect
                   from bridge_pokemon_move b join dim_move m using (move_id)
                   where b.pokemon_id = ?
                   order by b.learn_method_pt, b.level_learned_at nulls last, m.move_display""",
                pid,
            ),
            "itens": self._rows(
                """select i.item_id, i.item_display, i.sprite_url, i.short_effect
                   from bridge_pokemon_item b join dim_item i using (item_id)
                   where b.pokemon_id = ? order by i.item_display""",
                pid,
            ),
            "evolucao": self.evolution_nodes(info["evolution_chain_id"]),
            "encontros": self.encounters(pokemon_id),
        }

    # ------------------------------------------------------------ rankings

    def ranking(
        self,
        metrica: str = "total",
        include_forms: bool = False,
        geracao: int | None = None,
        tipo: str | None = None,
        n: int = 10,
    ) -> list[dict[str, Any]]:
        if metrica not in RANK_METRICS:
            raise ValueError(f"Métrica inválida: {metrica}. Use {sorted(RANK_METRICS)}")
        col = RANK_METRICS[metrica]  # vem do dicionário acima, nunca do usuário
        where = [FORMS_FILTER]
        params: list[Any] = [include_forms]
        if geracao:
            where.append("p.form_generation = ?")
            params.append(geracao)
        if tipo:
            where.append("(p.primary_type = ? or p.secondary_type = ?)")
            params += [tipo, tipo]
        return self._rows(
            f"""select * from (
                    select rank() over (order by s.{col} desc) as posicao,
                           p.pokemon_id, p.display_name, p.sprite_url, p.primary_type,
                           p.secondary_type, s.{col} as pontos
                    from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
                    where {" and ".join(where)}
                ) where posicao <= ? order by posicao, display_name""",
            [*params, n],
        )

    # ------------------------------------------------------------ golpes

    def moves(
        self,
        busca: str | None = None,
        tipo: str | None = None,
        classe: str | None = None,
        limite: int = 1000,
    ) -> list[dict[str, Any]]:
        """Golpes com etiquetas de efeito e quantos Pokémon aprendem (padrão e com formas)."""
        where = ["true"]
        params: list[Any] = []
        if busca:
            where.append("(lower(m.move_display) like ? or lower(m.short_effect) like ?)")
            params += [f"%{busca.lower()}%"] * 2
        if tipo:
            where.append("m.type_name = ?")
            params.append(tipo)
        if classe:
            where.append("m.damage_class_pt = ?")
            params.append(classe)
        rows = self._rows(
            f"""with learners as (
                    select b.move_id,
                           count(distinct b.pokemon_id) filter (where p.is_default) as aprendem,
                           count(distinct b.pokemon_id) as aprendem_formas
                    from bridge_pokemon_move b join dim_pokemon p using (pokemon_id)
                    group by 1)
                select m.*, coalesce(l.aprendem, 0) as aprendem,
                       coalesce(l.aprendem_formas, 0) as aprendem_formas
                from dim_move m left join learners l using (move_id)
                where {" and ".join(where)}
                order by m.power desc nulls last, m.move_display limit ?""",
            [*params, limite],
        )
        for r in rows:
            r["efeitos"] = move_tags(r)
        return rows

    def move_detail(self, move_id: int) -> dict[str, Any] | None:
        info = self._one("select * from dim_move where move_id = ?", [move_id])
        if info is None:
            return None
        info["efeitos"] = move_tags(info)
        learners = self._rows(
            """select p.pokemon_id, p.species_id, p.display_name, p.sprite_url, p.primary_type,
                      p.secondary_type, p.is_default, p.form_generation, b.learn_method_pt,
                      b.level_learned_at, s.total,
                      case when b.learn_method = 'level-up' or m.damage_class = 'status'
                           then null
                           else greatest(s.attack, s.sp_attack) end as atq_relevante
               from bridge_pokemon_move b
               join dim_pokemon p using (pokemon_id)
               join fct_pokemon_stats s using (pokemon_id)
               join dim_move m using (move_id)
               where b.move_id = ?
               order by p.species_id, p.is_default desc, p.pokemon_id""",
            [move_id],
        )
        return {"info": info, "aprendem": learners}

    # ------------------------------------------------------------ habilidades

    def abilities(self) -> list[dict[str, Any]]:
        return self._rows(
            """select a.ability_id, a.ability_display, a.generation_number, a.short_effect,
                      count(distinct b.pokemon_id) filter (where p.is_default) as pokemon,
                      count(distinct b.pokemon_id) as pokemon_formas,
                      count(distinct b.pokemon_id) filter (where b.is_hidden and p.is_default)
                          as como_oculta
               from dim_ability a
               join bridge_pokemon_ability b using (ability_id)
               join dim_pokemon p using (pokemon_id)
               group by all order by a.ability_display"""
        )

    def ability_detail(self, ability_id: int) -> dict[str, Any] | None:
        info = self._one("select * from dim_ability where ability_id = ?", [ability_id])
        if info is None:
            return None
        pokemon = self._rows(
            """select p.pokemon_id, p.species_id, p.display_name, p.sprite_url, p.primary_type,
                      p.secondary_type, p.is_default, b.hidden_label, s.total
               from bridge_pokemon_ability b
               join dim_pokemon p using (pokemon_id)
               join fct_pokemon_stats s using (pokemon_id)
               where b.ability_id = ?
               order by p.species_id, p.is_default desc, p.pokemon_id""",
            [ability_id],
        )
        return {"info": info, "pokemon": pokemon}

    # ------------------------------------------------------------ itens

    def items(self) -> list[dict[str, Any]]:
        return self._rows(
            """select item_id, item_display, category_display, pocket_pt, fling_power,
                      short_effect, sprite_url, attributes, held_by_count
               from dim_item order by item_display"""
        )

    def item_detail(self, item_id: int) -> dict[str, Any] | None:
        info = self._one("select * from dim_item where item_id = ?", [item_id])
        if info is None:
            return None
        holders = self._rows(
            """select p.pokemon_id, p.display_name, p.sprite_url, p.primary_type, p.secondary_type
               from bridge_pokemon_item b join dim_pokemon p using (pokemon_id)
               where b.item_id = ? order by p.species_id, p.pokemon_id""",
            [item_id],
        )
        return {"info": info, "seguram": holders}

    # ------------------------------------------------------------ tipos

    def type_matrix(self) -> dict[str, Any]:
        """Tabela de efetividade completa: ataque (linha) x defesa (coluna)."""
        tipos = self.types()
        rows = self._rows(
            "select attacking_type, defending_type, multiplier from dim_type_effectiveness"
        )
        matrix = {t["type_name"]: {} for t in tipos}
        for r in rows:
            if r["attacking_type"] in matrix:
                matrix[r["attacking_type"]][r["defending_type"]] = r["multiplier"]
        return {"tipos": tipos, "matriz": matrix}

    # ------------------------------------------------------------ comparador

    def compare(self, ids: list[int]) -> list[dict[str, Any]]:
        """Ficha resumida de até 9 Pokémon (ids inexistentes são ignorados)."""
        keep = ("info", "atributos", "defesa")
        out = []
        for pid in ids[:9]:
            d = self.pokemon_detail(pid)
            if d is not None:
                out.append({k: d[k] for k in keep})
        return out

    # ------------------------------------------------------------ evoluções

    def evolution_nodes(self, chain_id: int | None = None) -> list[dict[str, Any]]:
        """Nós das árvores de evolução em formato "plano": cada espécie com quem a precede
        (`de`) e a condição para chegar nela. O navegador monta a árvore (static/app.js).

        Cada nó traz a forma padrão da espécie e as formas alternativas (`formas`), para
        mostrar os galhos até cada forma (ex.: Raichu -> Raichu de Alola)."""
        where, params = ("where e.chain_id = ?", [chain_id]) if chain_id is not None else ("", [])
        nodes = self._rows(
            f"""select e.chain_id as cadeia, e.stage as estagio, e.from_species as de,
                       e.to_species as especie, e.trigger as gatilho, e.condition_pt as condicao,
                       p.pokemon_id as id, p.species_id as sp, p.display_name as n,
                       p.sprite_url as s, p.primary_type as t1, p.secondary_type as t2,
                       s.total
                from fct_evolution e
                join dim_pokemon p on p.species_name = e.to_species and p.is_default
                join fct_pokemon_stats s using (pokemon_id)
                {where}
                order by e.chain_id, e.stage, p.species_id""",
            params,
        )
        if not nodes:
            return []
        species = sorted({n["sp"] for n in nodes})
        forms = self._rows(
            f"""select species_id as sp, pokemon_id as id, display_name as n, sprite_url as s,
                       primary_type as t1, secondary_type as t2, form_generation as fg
                from dim_pokemon
                where not is_default and species_id in ({", ".join("?" * len(species))})
                order by pokemon_id""",
            species,
        )
        by_species: dict[int, list] = {}
        for f in forms:
            by_species.setdefault(f["sp"], []).append(f)
        for n in nodes:
            n["formas"] = by_species.get(n["sp"], [])
        return nodes

    def evolution_chains(self) -> list[dict[str, Any]]:
        """Resumo de cada cadeia para o relatório: espécies, estágios e maior número de galhos."""
        return self._rows(
            """with kids as (
                   select chain_id, from_species, count(*) as n
                   from fct_evolution where from_species is not null group by all)
               select e.chain_id as cadeia, count(*) as especies, max(e.stage) as estagios,
                      coalesce(max(k.n), 0) as galhos,
                      list(distinct e.trigger) filter (where e.trigger is not null) as gatilhos
               from fct_evolution e left join kids k
                 on k.chain_id = e.chain_id and k.from_species = e.to_species
               group by e.chain_id order by e.chain_id"""
        )

    # ------------------------------------------------------------ encontros, jogos e naturezas

    def encounters(self, pokemon_id: int) -> list[dict[str, Any]]:
        return self._rows(
            """select version, version_display, generation_number, location_area,
                      location_display, method_pt, min_level, max_level, chance, conditions
               from fct_encounter where pokemon_id = ?
               order by version_group_order, version, location_display, method_pt""",
            [pokemon_id],
        )

    def versions(self) -> list[dict[str, Any]]:
        return self._rows("select * from dim_version")

    def natures(self) -> list[dict[str, Any]]:
        return self._rows("select * from dim_nature")

    # ------------------------------------------------------------ montador de times

    def team_catalog(self) -> dict[str, Any]:
        """O que o montador de times precisa para abrir: Pokémon (com formas),
        naturezas e itens que podem ser segurados. Habilidades e golpes de cada Pokémon
        vêm sob demanda de /api/pokemon/{id} quando ele entra no time."""
        pokemon = self._rows(
            """select p.pokemon_id as id, p.species_id as sp, p.display_name as n,
                      p.sprite_url as s, p.primary_type as t1, p.secondary_type as t2,
                      p.is_default as d
               from dim_pokemon p order by p.species_id, p.is_default desc, p.pokemon_id"""
        )
        items = self._rows(
            """select item_id as id, item_display as n, sprite_url as s, short_effect as e,
                      category_display as c
               from dim_item where is_holdable order by item_display"""
        )
        return {"pokemon": pokemon, "naturezas": self.natures(), "itens": items}
