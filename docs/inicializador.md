# Inicializador (`iniciar.bat`)

## O que é

Um arquivo de lote do Windows na raiz do projeto. **Duplo clique** abre um menu
que executa as tarefas do projeto sem precisar digitar comandos.

```
  1. Executar pipeline completo agora (API ate Parquet)
  2. Reprocessar so a transformacao (sem chamar a API)
  3. Iniciar agendamento semanal + interface web do Prefect
  4. Abrir interface web do Prefect
  5. Abrir pasta dos arquivos Parquet (Power BI)
  6. Rodar testes automatizados
  7. Reinstalar dependencias
  8. Abrir dashboard no Power BI
  9. Abrir aplicacao web (Pokedex, rankings, API)
  0. Sair
```

## Por que `.bat` e não `.exe`

| Critério | `.bat` | `.exe` (ex.: PyInstaller) |
|---|---|---|
| Transparência | Texto puro; qualquer pessoa lê o que ele faz | Binário fechado |
| Antivírus | Não é bloqueado | Executáveis gerados por PyInstaller costumam ser marcados como suspeitos |
| Manutenção | Editável em qualquer editor | Precisa recompilar a cada mudança |
| Tamanho | ~5 KB | Centenas de MB (empacota Python + bibliotecas) |
| Git | Versionável e legível no GitHub | Não se versiona binário grande |

Para um projeto de portfólio, o `.bat` mostra exatamente o que acontece.

## Como funciona

| Parte | O que faz |
|---|---|
| `cd /d "%~dp0"` | Entra na pasta do próprio `.bat`, então funciona de qualquer lugar (inclusive por atalho na área de trabalho). |
| `:setup` | **Primeira execução**: se não existir `.venv`, cria o ambiente e instala as dependências. Se o Python não estiver instalado, mostra o link de download. |
| Opção 1 | `python -m pokemon_platform.orchestration.flows`: pipeline completo pelo Prefect (servidor temporário). |
| Opção 2 | `python -m pokemon_platform.transformation.run`: só silver, gold, qualidade e Parquet, sem chamar a API. |
| Opção 3 | Verifica se o servidor do Prefect já responde em `http://127.0.0.1:4200/api/health`. Se não, abre a janela **"Prefect - Servidor"** e espera até 60 s ele ficar pronto. Depois abre a janela **"Prefect - Agendamento"** (deployment semanal) e o navegador na interface. |
| Opção 4 | Abre a interface no navegador, se o servidor estiver ligado. |
| Opção 5 | Abre `data\gold\` no Explorer (arquivos para o Power BI). |
| Opção 6 | Roda o `pytest`. |
| Opção 7 | Reinstala as dependências (após mudar o `pyproject.toml`). |
| Opção 8 | Abre `bi\PokemonDataPlatform.pbip` no Power BI Desktop. |
| Opção 9 | Abre a janela **"Pokemon - Site"** com `python -m pokemon_platform.web` e, após ~3 s, o navegador em `http://127.0.0.1:8000`. Feche a janela para parar o site. Detalhes em [06-aplicacao-web.md](06-aplicacao-web.md). |
| `:servidor_ativo` | Usa PowerShell para chamar o endpoint de saúde do Prefect; retorna 0 (ativo) ou 1 (inativo). |
| `:resultado` | Mostra se a execução terminou com sucesso ou erro, com base no código de saída do Python. |

**Por que a opção 3 abre janelas separadas:** o servidor e o agendamento são
processos que ficam rodando continuamente. Em janelas próprias, o menu continua
livre, os logs ficam visíveis e, para encerrar, basta fechar as janelas.

## Dica: atalho na área de trabalho

Clique com o botão direito em `iniciar.bat` → **Enviar para** → **Área de trabalho (criar atalho)**.

## Observações

- O arquivo usa apenas caracteres sem acento, porque o `cmd` do Windows não exibe
  UTF-8 corretamente por padrão.
- O `.gitattributes` força quebra de linha do Windows (CRLF) em `.bat` e `.ps1`;
  com quebra de linha Unix o `cmd` pode interpretar rótulos (`:menu`) de forma errada.
