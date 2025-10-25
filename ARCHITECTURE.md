# Arquitetura (MVP)

## Visão geral
- Core `asyncio` emite ticks e roteia eventos para plugins.
- Plugins rodam em subprocessos (stdin/stdout, JSON Lines).
- SQLite local (async via `aiosqlite`) com migração simples e auditoria.
- Logging com rotação; formato humano ou JSON opcional.
- Configuração via `config.toml` (global) e por plugin (quando aplicável).

## Componentes
- `bot/core.py`: ciclo de vida (`start/stop/status`) e loop de ticks.
- `bot/plugin_host.py`: spawn/gerência, timeouts, tamanho de mensagem, auditoria e checagem de capacidades proibidas.
- `bot/plugin_api.py`: runtime mínimo dos plugins, handlers `on_start/on_stop/on_event/on_tick`.
- `bot/storage.py`: wrapper SQLite com tabelas `plugins`, `config`, `audit_log`.
- `bot/config.py`: carregamento de TOML e políticas.
- `bot/logging_setup.py`: configuração de logging.

## Protocolo
- Core → Plugin: `{"type": "tick"}` ou `{"type": "event", "name": str, "payload": obj}`.
- Plugin → Core: stdout (futuro: canal reverso estruturado).

## Segurança
- Capacidades proibidas: `memory_read`, `process_injection`, `anti_cheat_bypass`, `network_raw_socket`.
- Host recusa plugins que declarem capacidades proibidas.
- Auditoria em carregar/descarregar/saída inesperada.

## Exemplo de config TOML
```toml
[core]
log_json = false
tick_interval_ms = 1000
database_path = "data/bot.sqlite3"

[security]
forbidden_capabilities = ["memory_read", "process_injection", "anti_cheat_bypass", "network_raw_socket"]

[host_limits]
max_message_bytes = 65536
  [host_limits.timeouts]
  event_ms = 1000
  startup_ms = 2000
  [host_limits.restart]
  policy = "never"
  max_restarts = 0
```
