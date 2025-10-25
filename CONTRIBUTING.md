# Contribuindo

Obrigado por contribuir! Este projeto prioriza segurança, ética e qualidade.

## Estilo de código
- Black (line-length 100) e isort via Ruff.
- Tipagem obrigatória em funções públicas (mypy strict-ish).
- Evite try/except desnecessários e aninhamentos profundos.

## Commits
- Mensagens claras no imperativo.
- Sugestões: feat, fix, docs, test, chore, refactor, ci, build.

## Plugins seguros
- Declarar capacidades no frontmatter: `# capabilities: ["logging"]`.
- Não solicitar capacidades proibidas (será recusado).
- Sem acesso de rede direto; usar host.

## Verificação local
```
make install
make lint
make test
```
