# Como criar um plugin

1. Copie `templates/plugin_template.py` para `plugins/meu_plugin.py`.
2. Declare capacidades permitidas no cabeçalho:
   ```
   # capabilities: ["logging", "safe_simulation"]
   ```
3. Implemente `on_start`, `on_tick`, `on_event`, `on_stop`.
4. Carregue o plugin via CLI:
   ```bash
   python -m ui.cli load-plugin plugins/meu_plugin.py
   ```
5. Se o host recusar, revise as capacidades e a política de segurança.

Restrições: sem leitura de memória, injeção, bypass anti-cheat, sockets raw.
