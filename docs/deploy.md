# Deploy (MVP)

1. Gerar wheel:
   ```bash
   python -m build
   ```
2. Publicar em repositório interno (opcional).
3. Rodar servidor admin (ambiente seguro):
   ```bash
   uvicorn ui.server:app --reload --port 8000
   ```

Atenção: proteja o endpoint admin antes de produção (rede/firewall/autenticação).
