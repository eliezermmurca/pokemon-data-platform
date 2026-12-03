# Acessibilidade

Este projeto quer que o site seja usável pelo maior número de pessoas possível. O site ainda **não passou por uma auditoria formal** (WCAG 2.1); abaixo está o que já existe, o que se sabe que falta e como avisar sobre barreiras.

## O que já existe

- **Modo escuro** (botão 🌙/☀️ no menu). Sem escolha salva, o site segue a preferência do sistema operacional.
- **Layout que se adapta à largura da tela** (grades e tabelas com rolagem). Ainda não foi testado a fundo em celular.
- **Texto real em vez de imagens**: nomes, números e tabelas são HTML, então podem ser ampliados, traduzidos e lidos por leitores de tela.
- **Tipos com nome escrito**: as etiquetas coloridas também mostram o nome do tipo, então a informação não depende só da cor.
- **Página em português** com `lang="pt-BR"`, para leitores de tela usarem a pronúncia certa.
- **Links compartilháveis**: filtros e comparações ficam na URL.

## Limitações conhecidas

- **Gráficos (Chart.js)** são desenhados em `<canvas>` e não têm alternativa em texto. Parte dos números aparece em tabelas na mesma página, mas não todos.
- **Contraste** de algumas cores de tipo (ex.: Elétrico, Gelo) com texto branco pode ficar abaixo do recomendado.
- **Navegação por teclado** não foi testada em todas as páginas, em especial no montador de times e na calculadora de dano.
- **Ícones e emojis** (🎯, ★, ▲/▼) nem sempre têm descrição para leitores de tela.
- **Imagens dos Pokémon** usam texto alternativo vazio na maioria das listas, porque o nome já aparece ao lado.

## Ambientes testados

Navegadores atuais baseados em Chromium (Chrome, Edge) no Windows. Outros navegadores devem funcionar, mas não foram verificados.

## Como relatar uma barreira

Abra uma [issue](https://github.com/eliezermmurca/pokemon-data-platform/issues/new/choose) com o modelo **Bug**, escolha a área e conte:

- qual página;
- o que você tentou fazer;
- que tecnologia assistiva ou configuração você usa (leitor de tela, zoom, só teclado...).

Relatos de acessibilidade têm prioridade.
