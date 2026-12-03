## O que muda

<!-- Descreva a mudança em poucas linhas. Se resolve uma issue, escreva "Fecha #123". -->

## Por quê

<!-- Qual problema resolve ou o que passa a ser possível. -->

## Área

- [ ] Ingestão (dlt / PokéAPI)
- [ ] Transformação (silver / gold / qualidade)
- [ ] Orquestração (Prefect)
- [ ] Power BI
- [ ] Aplicação web / site estático
- [ ] Documentação

## Checklist

- [ ] `pytest --ignore tests/test_orchestration.py` passa
- [ ] `ruff check src tests bi` sem erros
- [ ] Documentação atualizada em `docs/` (o que o código faz, por quê, funções novas e conexões)
- [ ] Linha no roadmap do `README.md`, se for uma etapa nova
- [ ] Se mudou dados da gold: `data/gold/*.parquet` regenerados e incluídos

## Como testar

<!-- Passos para conferir a mudança (página, comando, exemplo). Prints são bem-vindos. -->
