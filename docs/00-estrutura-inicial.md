# Etapa 0: estrutura inicial do repositório

## O que foi feito

- Pasta `C:\Users\eliez\Projetos\pokemon-data-platform` com Git na branch `main`.
- Ambiente virtual `.venv` (Python 3.15) e dependências declaradas no `pyproject.toml`.
- Estrutura de pastas separando código (`src/`), consultas (`sql/`), dados (`data/`),
  BI (`bi/`), documentação (`docs/`) e testes (`tests/`).

## Por quê

| Decisão | Motivo |
|---|---|
| Pasta fora do OneDrive | A sincronização do OneDrive costuma travar ou corromper `.git` e `.venv`. |
| Layout `src/` | Obriga a instalar o pacote (`pip install -e .`), evitando imports que só funcionam "por acaso" na pasta raiz. |
| `pyproject.toml` | Padrão atual do Python para declarar dependências e configurar ferramentas (pytest, ruff) em um só arquivo. |
| `data/` fora do Git | Dados são reproduzíveis pelo pipeline; versionar arquivos binários grandes incha o repositório. |
| `.gitkeep` | O Git não versiona pastas vazias; o arquivo mantém a estrutura visível no GitHub. |

## Como reproduzir

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```
