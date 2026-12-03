# Como contribuir

Obrigado pelo interesse! Este é um projeto de portfólio de Engenharia de Dados, mas sugestões, correções de dados e melhorias são bem-vindas.

## Formas de ajudar

- **Encontrou um erro?** Abra uma issue com o modelo **"Bug"**.
- **Algum dado está errado** (atributo, evolução, local de encontro, cálculo de dano)? Use o modelo **"Dado incorreto"** e, se puder, indique a fonte (jogo, PokéAPI, Bulbapedia, Showdown).
- **Tem uma ideia?** Use o modelo **"Sugestão"**.
- **Quer mandar código?** Siga os passos abaixo e abra um pull request.

## Preparar o ambiente (Windows)

O jeito mais simples é dar duplo clique em `iniciar.bat`: ele cria o ambiente e instala tudo.

Pela linha de comando:

```powershell
git clone https://github.com/eliezermmurca/pokemon-data-platform.git
cd pokemon-data-platform
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

A camada gold (`data/gold/*.parquet`) já vem no repositório, então o site funciona sem rodar o pipeline:

```powershell
python -m pokemon_platform.web                       # site + API em http://127.0.0.1:8000
python -m pokemon_platform.web.static_site --serve   # versão do GitHub Pages em http://127.0.0.1:8001
```

Para reprocessar os dados desde a PokéAPI, veja `docs/01-ingestao.md` e `docs/02-transformacao.md`.

## Antes de abrir o pull request

1. Crie uma branch a partir da `main` (ex.: `feat/filtro-por-habitat`, `fix/calculo-eruption`).
2. Rode os testes e o lint:
   ```powershell
   pytest --ignore tests/test_orchestration.py
   ruff check src tests bi
   ```
3. **Documente a mudança.** Toda etapa do projeto tem um arquivo em `docs/` explicando o que o código faz, por quê, as funções novas e as conexões (API, banco, arquivos). Atualize o documento da área que você mexeu ou crie um novo `docs/NN-nome.md`, e acrescente a linha no roadmap do `README.md`.
4. Mensagens de commit curtas, no padrão `tipo(área): descrição`. Exemplos: `feat(web): ...`, `fix(ingestao): ...`, `docs: ...`.

## Padrões do código

- Python 3.11+, formatação e lint com `ruff` (linha de até 100 caracteres).
- SQL da camada gold em `sql/gold/NN_nome.sql`, uma responsabilidade por arquivo.
- Front-end sem framework: Jinja2 + JavaScript puro (`static/app.js`). Nada de dependências novas sem conversar antes numa issue.
- Textos da interface e da documentação em português.
- Toda regra de dados nova ganha uma verificação de qualidade (`transformation/quality.py`) ou um teste.

## Código de conduta

Ao participar, você concorda em seguir o [Código de Conduta](CODE_OF_CONDUCT.md).
