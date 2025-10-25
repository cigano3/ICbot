## IC Bot Tibia — MVP (Python 3.11)

Este repositório fornece um esqueleto de um bot modular e seguro, com núcleo em `asyncio` e plugins executados em subprocessos, comunicando-se via JSON Lines (stdin/stdout). O objetivo é ser testável, extensível e obedecer regras estritas de segurança/ética.

Importante: este projeto destina-se apenas a servidores/ambientes onde a automação é explicitamente permitida. O desenvolvedor não se responsabiliza por uso indevido.

### Características
- Core `asyncio` com `start()`, `stop()`, `status()`
- Host de plugins em subprocessos isolados; protocolo JSON via stdin/stdout
- SQLite local (async, `aiosqlite`) com migração simples e trilha de auditoria
- Logging com rotação de arquivos; formato estruturado
- Configuração global via `config.toml` e por plugin
- CLI com `typer` e servidor opcional `FastAPI`

### Requisitos
- Python 3.11+

### Como rodar em desenvolvimento
1. Criar venv e instalar dependências:
   ```bash
   python -m venv .venv
   .venv/Scripts/activate  # Windows
   pip install -r requirements.txt
   pip install -e .
   ```
2. Iniciar core em modo dev:
   ```bash
   python -m bot.core
   ```
3. CLI (alternativa):
   ```bash
   python -m ui.cli start
   # Em outro terminal
   python -m ui.cli list-plugins
   ```

### Como adicionar um plugin
1. Copie `templates/plugin_template.py` para `plugins/meu_plugin.py`.
2. Preencha os handlers `on_start`, `on_tick`, `on_event`, `on_stop`.
3. Declare capacidades no cabeçalho (frontmatter) e evite capacidades proibidas.
4. Carregue o plugin:
   ```bash
   python -m ui.cli load-plugin plugins/meu_plugin.py
   ```

Veja `docs/how_to_create_plugin.md` para detalhes.

### Aviso Legal
Uso permitido somente em servidores que autorizam automação. Proibido implementar ou carregar plugins que façam leitura de memória de outros processos, injeção de código, bypass de anti-cheat, ou qualquer atividade proibida. Consulte `SECURITY_POLICY.md`.


