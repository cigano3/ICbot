# Security Policy

## Objetivo
Garantir uso ético e seguro, conforme leis e termos dos ambientes onde for executado.

## Proibições explícitas (NÃO PERMITIDO)
- Leitura de memória de outros processos ou do cliente do jogo.
- Injeção de código em processos de terceiros.
- Bypass, evasão ou desativação de anti-cheat.
- Técnicas de ocultação (rootkits, hooks não autorizados, etc.).
- Scraping direto do cliente do jogo.
- Acesso de rede de baixo nível por plugins (raw sockets). Todo acesso externo deve passar pelo host e por política explícita.

Qualquer tentativa será rejeitada no code review e bloqueada em runtime pelo host.

## Privacidade e conformidade (LGPD/GDPR)
- Armazenar somente o necessário (SQLite local); evitar dados pessoais.
- Obter consentimento explícito caso dados pessoais sejam processados.
- Retenção mínima de logs e possibilidade de limpeza.
- Não transmitir dados a terceiros sem consentimento.

## Reporte de vulnerabilidades
Abra um issue com a etiqueta "security" ou envie e-mail para `security@example.com` com detalhes para reprodução. Evite PoCs perigosas.

## Auditoria
- O host registra (audit_log) carregar/descarregar plugins e falhas.
- Plugins declaram capacidades no cabeçalho; capacidades proibidas são recusadas.
