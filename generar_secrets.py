"""
generar_secrets.py
==================
Convierte tu credentials.json en el archivo .streamlit/secrets.toml listo
para usar en local o para pegarlo en Streamlit Community Cloud
(App → Settings → Secrets).

Uso:
    python generar_secrets.py --credenciales credentials.json \
        --sheet-id 1AbC...XyZ [--discord https://discord.com/api/webhooks/...]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def _toml(valor: str) -> str:
    # json.dumps produce una cadena válida en TOML (escapa \n y comillas)
    return json.dumps(str(valor), ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--credenciales", default="credentials.json")
    ap.add_argument("--sheet-id", required=True)
    ap.add_argument("--discord", default="")
    ap.add_argument("--url-publica", default="")
    ap.add_argument("--salida", default=".streamlit/secrets.toml")
    args = ap.parse_args()

    info = json.loads(Path(args.credenciales).read_text(encoding="utf-8"))
    lineas = [
        "[app]", 'zona_horaria = "America/Mexico_City"', "ttl_cache = 60",
        f"url_publica = {_toml(args.url_publica)}", "",
        "[google]", f"spreadsheet_id = {_toml(args.sheet_id)}", "",
        "[notificaciones]", f"discord_webhook_url = {_toml(args.discord)}",
        'telegram_bot_token = ""', 'telegram_chat_id = ""', "",
        "[gcp_service_account]",
    ] + [f"{k} = {_toml(v)}" for k, v in info.items()]

    salida = Path(args.salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"OK: {salida} creado. No lo subas a GitHub (ya está en .gitignore).")


if __name__ == "__main__":
    main()
