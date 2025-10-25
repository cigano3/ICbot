# Changelog

## v0.1.0 - Initial MVP
- Core asyncio loop with plugin host and plugin API
- SQLite storage with basic migrations and audit log
- CLI (typer) and minimal FastAPI server
- Example plugins and templates
- Tests for core and plugin host
- Tooling config placeholders and docs

## v0.2.0 – Fase 2 (telemetria, licença, calibração e CLI)

### Host / Segurança / Métricas
- Backchannel entre plugins e host agora tem:
  - whitelist de eventos (`notify`, `log`, `heartbeat`, `status`)
  - rate limit por plugin (5 eventos/seg)
  - limite de payload (~16KB)
  - auditoria via `AuditQueue`
- `AuditQueue` tem flush em lote (20 itens / 200ms) com retry e métricas (`queue_depth`, `write_failures`).
- Métricas expostas via `/metrics` com ordem fixa e estável:
  - `active_plugins`
  - `uptime_seconds`
  - `queue_depth`
  - `audit_write_failures`
  - `events_total`
  - `events_rate_last_60s`
  - `last_status`
  - `last_heartbeat_at`
  - `audit_log_count`
- `last_status` agora é enriquecido:
  ```json
  {
    "<plugin_id>": {
      "source": "<nome do plugin>",
      "payload": { "hp_percent": 80, "mana_percent": 55, "position": {"x": 123, "y": 456, "z": 7} },
      "timestamp": 1234567890
    }
  }
  ```

### Licenciamento
- `core` lê `BOT_LICENSE_KEY` do ambiente e expõe `check_subscription_status()` retornando `{ active, masked_key }`.
- Endpoint `/subscription` (mesma autenticação do `/metrics`) retorna `{ active, masked_key, timestamp }`.

### Sensor de Tela (Percepção)
- `screen_sensor_plugin`: novo `load_sensor_config()` suporta formato do calibrador (`[regions.hp|mana|coords]`) e legado; warnings quando faltar seção.
- `screen_sensor_utils.compute_bar_percentage()` refeito com HSV e fallback RGB para barras vermelha/azul; thresholds configuráveis por região.
- Envio periódico de `status` (hp/mana/coords/timestamp) com debounce.

### Calibração
- `tools/calibrate_region.py`: fluxo interativo (Windows) para selecionar `hp_bar`, `mana_bar`, `coords_area` e salvar em `plugins/screen_sensor_plugin/config.toml`.

### CLI
- `sensor-status`: inicializa core, garante `screen_sensor_plugin`, aguarda ~1.5s e imprime `HP | Mana | Pos` no console.

### Testes
- Cobertura adicionada para: `/metrics` (ordem e `last_status`), `/subscription`, parsing do sensor, fila de auditoria, limites do backchannel e CLI `sensor-status` (com mocks).
