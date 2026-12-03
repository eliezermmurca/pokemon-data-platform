# Política de segurança

## Escopo

Este é um projeto de estudo. As partes públicas são:

- o **site estático** no GitHub Pages (https://eliezermmurca.github.io/pokemon-data-platform/): só HTML, CSS, JavaScript e JSON, sem servidor, login ou banco de dados;
- o **código** deste repositório, incluindo a aplicação FastAPI, feita para rodar localmente (`127.0.0.1`).

O projeto não guarda dados pessoais. Os times montados na aba **Times** ficam só no navegador de quem os cria (`localStorage`).

## Versões com suporte

Só a versão mais recente da branch `main` recebe correções.

| Versão | Suporte |
|---|---|
| `main` (mais recente) | ✅ |
| commits anteriores | ❌ |

## Como relatar uma vulnerabilidade

**Não abra uma issue pública.** Use o relato privado do GitHub:

1. Acesse a aba **Security** do repositório.
2. Clique em **Report a vulnerability**.
3. Descreva o problema, como reproduzir e o impacto que você imagina.

Exemplos do que vale relatar: injeção de script (XSS) nas páginas, por exemplo pelo link compartilhado de times (`#t=`), dependência com falha conhecida, ou segredo publicado por engano.

## O que esperar

- Resposta inicial em até **7 dias**.
- Se o problema for confirmado, a correção é publicada na `main` e o site é atualizado pelo GitHub Actions.
- Quem relatar recebe crédito na correção, se quiser.
