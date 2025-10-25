# Plugins

- Sempre executar como subprocesso via `bot.plugin_host`.
- Comunicação via JSON Lines em stdin/stdout.
- Declare capacidades no cabeçalho do arquivo:

```
# capabilities: ["logging", "safe_simulation"]
```

- Capacidades proibidas são recusadas pelo host.
- Sem acesso de rede direto; usar o host quando necessário.
