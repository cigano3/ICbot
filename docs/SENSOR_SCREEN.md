# Screen Sensor Plugin

Este documento descreve como instalar, calibrar e executar o `screen_sensor_plugin` para capturar HP/Mana/posição/target via captura de tela (sem ler memória ou injetar código).

## Instalação (Windows PowerShell)
1. Python 3.11+
2. Dependências Python:
   ```powershell
   pip install -r requirements.txt
   pip install -e .
   ```
3. Dependências externas:
   - Tesseract OCR (pytesseract)
     - Windows (chocolatey): `choco install tesseract`
     - Linux (Debian/Ubuntu): `sudo apt-get install tesseract-ocr`

## Instalação (Linux)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
# Tesseract
sudo apt-get update && sudo apt-get install -y tesseract-ocr
```

## Calibração
- Use `tools/calibrate_region.py` para marcar regiões:
  ```bash
  python tools/calibrate_region.py
  ```
- O script salva `plugins/screen_sensor_plugin/config.toml` com as regiões marcadas.

## Execução
- Carregue o plugin pelo host/CLI:
  ```powershell
  python -m ui.cli load-plugin plugins\screen_sensor_plugin.py
  ```
- O plugin enviará eventos `status` com payload:
  ```json
  {
    "hp_percent": 72,
    "mana_percent": 45,
    "position": {"x": 32358, "y": 32234, "z": 6},
    "target": {"name": "MobName", "skull": "none"},
    "client_fps": 30,
    "confidence": 0.92,
    "timestamp": 1690000000
  }
  ```

## Modo de teste com imagens
- Veja `tests/test_sensor_parsing.py` para exemplos de parsing via OCR (mockado) e payload formation.
- Adicione suas imagens em `tests/fixtures/` para novos casos.

## Assinatura / Licença
- Config `license_check` no `config.toml`:
  - `enabled`: bool
  - `check_url`: endpoint do marketplace (a integrar)
  - `check_interval_seconds`: intervalo entre validações (ex.: 86400)
- Por ora, a validação é stub e sempre ativa. Integração real virá depois.

## Aviso Legal
- Use APENAS em servidores que permitem automação. Não implementamos técnicas de bypass, leitura de memória ou injeção.

## Próximos passos para adaptação
- Ajustar OCR (idioma, pré-processamento) conforme HUD/skin.
- Adicionar templates (cv2.matchTemplate) para detecção de ícones/target.
- Melhorar heurísticas (barras de porcentagem, desfoque, contraste).
