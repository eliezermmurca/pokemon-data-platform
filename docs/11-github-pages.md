# Etapa 6: site estático no GitHub Pages

O site fica publicado em **https://eliezermmurca.github.io/pokemon-data-platform/**, sem servidor nenhum.

## Por que uma versão estática

O GitHub Pages só entrega arquivos prontos (HTML, CSS, JS, JSON): não roda Python. A aplicação web original (FastAPI + DuckDB, [06-aplicacao-web.md](06-aplicacao-web.md)) monta cada página no servidor, consultando os Parquet da camada gold.

A solução foi **"congelar" o site**: um script pede todas as páginas ao próprio app FastAPI e grava o resultado em arquivos. Quase tudo já rodava no navegador desde a etapa 5.1 (filtros, times, calculadora, dummy, modo escuro), então funciona igual.

```
data/gold/*.parquet ──> FastAPI (TestClient, sem abrir porta) ──> site/*.html + site/api/*.json ──> GitHub Pages
                         static_site.py                            GitHub Actions (.github/workflows/pages.yml)
```

Servidor e versão estática usam **os mesmos templates e o mesmo JavaScript**. Não existe um segundo site para manter: o modo estático só muda alguns detalhes, descritos abaixo.

## Arquivos

| Arquivo | Função |
|---|---|
| `src/pokemon_platform/web/static_site.py` | **Novo.** Gera o site (`build`) e serve uma prévia local que imita o Pages (`serve`). |
| `.github/workflows/pages.yml` | **Novo.** GitHub Actions: gera o site e publica no Pages a cada push na `main`. |
| `src/pokemon_platform/web/templates/404.html` | **Novo.** Página para endereços inexistentes. |
| `src/pokemon_platform/web/static/app.js` | Função `api(path)`: escolhe entre `/api/...` (servidor) e `<base>/api/....json` (estático). |
| `templates/base.html` | Variáveis `STATIC_SITE` e `BASE`, redirecionamento de filtros, link "GitHub" no lugar de "API" e rodapé com a data da versão. |
| `templates/times.html`, `naturezas.html`, `comparar.html` | Passam a usar `api()`. O Comparador lê `?ids=` da URL e, no modo estático, monta a comparação com as fichas `.json`. |
| `pages.py` | Valores padrão das variáveis do modo estático (`static_mode`, `base_path`, `repo_url`, `built_at`). |
| `.gitignore` | `data/gold/*.parquet` volta ao Git (1,3 MB, é a fonte do site); `site/` fica fora. |

## Como o gerador funciona (`build`)

1. **Liga o modo estático nos templates.** Grava `static_mode=True`, a subpasta (`base_path`), o link do repositório e a data nas variáveis globais do Jinja. No fim, mesmo com erro, desliga de novo (`finally`).
2. **Pede cada página ao app** com o `TestClient` do FastAPI, que chama as rotas direto, sem abrir porta, e grava o HTML:
   - páginas fixas: `/pokedex` → `pokedex.html`, e o mesmo para golpes, habilidades, itens, tipos, naturezas, evoluções, comparador, times e rankings;
   - detalhes: as listas da própria API (`/api/pokedex`, `/api/golpes`, `/api/habilidades`, `/api/itens`, `/api/evolucoes`) dizem quais ids existem. Por exemplo, `/pokemon/6` → `pokemon/6.html`. O Pages serve `/pokemon/6` a partir de `pokemon/6.html`.
3. **Filtros que o servidor aplicava** (`?formas=1`, `?geracao=3`, `?tipo=fire`) viram uma página por combinação:
   - visão geral: `v/formas-1.html`;
   - rankings: 2 × 10 × 19 = 380 combinações, por exemplo `rankings-v/formas-1_geracao-3_tipo-fire.html`.

   O formulário continua igual. Um script no `base.html` lê os filtros da URL, monta a mesma chave que `variant_key()` monta em Python (filtros não vazios, `chave-valor`, em ordem alfabética) e leva para a página certa com `location.replace`.
4. **Dados da API viram `.json`.** As fichas `api/pokemon/<id>.json` são usadas por Times, Naturezas e Comparador. As listas (`api/pokedex.json`, `api/golpes.json`, `api/tipos/efetividade.json`...) também ficam publicadas como uma "API estática" de consulta.
5. **Subpasta.** Um site de projeto fica em `https://<usuário>.github.io/<repositório>/`, e os links do site começam com `/` (`/pokemon/6`). `prefix_links()` acrescenta a subpasta (`/pokemon-data-platform/pokemon/6`) no HTML e nos `.js`:
   - `LINK_RE` pega `/` seguido de uma seção do site (`pokemon`, `golpe`, `static`, `api`...) logo depois de aspas, crase ou parêntese. Ele não mexe em URLs externas nem em textos como `/pokemon-data`.
   - `HOME_RE` pega o link da visão geral (`href="/"`).
6. **Extras:** copia `static/` (CSS e JS), grava `404.html` e `.nojekyll`. O `.nojekyll` diz ao Pages para servir os arquivos como estão, sem processar com Jekyll.

Resultado com os dados reais: **cerca de 7.100 arquivos e 198 MB, gerados em 3 minutos.** O limite do Pages é 1 GB.

## A função `api()` (app.js)

```js
function api(path) {
  return window.STATIC_SITE ? `${window.BASE}/api/${path}.json` : `/api/${path}`;
}
```

As páginas chamam sempre `fetch(api("pokemon/6"))`. No servidor isso vira `/api/pokemon/6`; no Pages, `/pokemon-data-platform/api/pokemon/6.json`.

## O que muda na versão estática

| Recurso | Servidor (FastAPI) | GitHub Pages |
|---|---|---|
| Páginas, filtros, times, calculadora, modo escuro | ✔ | ✔ (iguais) |
| Rankings e visão geral com filtros | consulta na hora | página pré-gerada por combinação |
| Comparador | `/api/comparar` | monta com as fichas `.json` |
| API interativa (`/docs`, Swagger, filtros e paginação) | ✔ | ✘ (só os `.json` prontos) |
| Dados | Parquet da gold, na hora | fotografia da gold no último push |

## Publicação (GitHub Actions)

`.github/workflows/pages.yml` roda a cada push na `main` que mexa em `src/pokemon_platform/web/`, `config.py`, `data/gold/` ou no próprio workflow. Também dá para rodar pela aba **Actions → GitHub Pages → Run workflow**.

1. **build:**
   - instala só o necessário (`fastapi jinja2 duckdb httpx`), sem dlt, Prefect e Polars;
   - roda `python -m pokemon_platform.web.static_site --out site --base /<repositório>`;
   - envia a pasta `site` como artefato do Pages.
2. **deploy:** `actions/deploy-pages` publica o artefato.

**Configuração única no GitHub:** em *Settings → Pages → Build and deployment → Source*, escolher **GitHub Actions**.

### Atualizar os dados do site

O site usa os Parquet de `data/gold/` que estão no Git. Depois de rodar o pipeline (`iniciar.bat` opção 1, ou o agendamento do Prefect), basta enviar a gold nova:

```powershell
git add data/gold
git commit -m "dados: atualiza camada gold"
git push
```

O push dispara o workflow e o site é atualizado em poucos minutos.

## Prévia local

```powershell
python -m pokemon_platform.web.static_site --serve
# gera em site/ e abre em http://127.0.0.1:8001/pokemon-data-platform/
```

`serve()` usa um servidor HTTP simples do Python com um handler (`PrettyHandler`) que imita o Pages: respeita a subpasta, serve `x.html` para `/x` e devolve o `404.html`.

## Validação

- Prévia local conferida no navegador:
  - visão geral com e sem formas;
  - rankings filtrados (geração 3 + Fogo + formas);
  - Pokédex aberta por link com filtros;
  - comparador com `?ids=445,6,10034`;
  - times com a calculadora;
  - simulador de naturezas;
  - página 404.

  Nenhum erro apareceu no console.
- Varredura de todos os HTML e JS gerados: nenhum link interno sem a subpasta.
- Teste automatizado `test_site_estatico`:
  - gera o site com a gold de exemplo e confere arquivos e links;
  - confere que o modo estático não "vaza" para o servidor depois do build.

## Perfil da comunidade e aviso legal

Para completar o checklist *Insights → Community Standards* do GitHub, o repositório ganhou:

| Arquivo | Para que serve |
|---|---|
| `LICENSE` | MIT para o código, seguida de um aviso: os dados não são do autor e as marcas são da Nintendo |
| `CONTRIBUTING.md` | Como montar o ambiente, rodar testes/ruff e a regra de documentar cada etapa |
| `CODE_OF_CONDUCT.md` | Código de conduta curto, baseado no Contributor Covenant 2.1 |
| `SECURITY.md` | Relato privado de vulnerabilidades pela aba Security |
| `ACCESSIBILITY.md` | O que já existe, limitações conhecidas e como relatar barreiras |
| `.github/ISSUE_TEMPLATE/` | Formulários de Bug, Dado incorreto e Sugestão (`config.yml` desativa issues em branco) |
| `.github/pull_request_template.md` | Checklist de PR: testes, ruff, docs e gold regenerada |

O mesmo aviso aparece no README ("Créditos e aviso legal") e no rodapé de todas as páginas (`base.html`):
os dados e imagens vêm da PokéAPI e do PokeAPI/sprites, não são fornecidos pelo autor, e Pokémon e seus
nomes são marcas da Nintendo, Game Freak e The Pokémon Company. Como o rodapé está no `base.html`,
qualquer página nova herda o aviso automaticamente.
