"""
autorizar_drive.py
==================
Autoriza UNA vez a la app para subir archivos al Google Drive de la
asociación y te imprime lo que debes pegar en los Secrets.

Antes de correrlo (una sola vez, en Google Cloud Console, proyecto saimec-dashboard):
  1. APIs y servicios > Biblioteca: habilita "Google Drive API".
  2. Pantalla de consentimiento de OAuth: tipo "Externo", agrega el correo de la
     asociación como usuario de prueba y luego presiona "Publicar app"
     (si se queda en modo prueba, el permiso caduca a los 7 días).
  3. Credenciales > Crear credenciales > ID de cliente de OAuth >
     tipo "App de escritorio". Descarga el JSON como `oauth_cliente.json`
     en esta carpeta (ya está en .gitignore).

Uso:
    pip install google-auth-oauthlib
    python autorizar_drive.py
Se abre el navegador: inicia sesión con el CORREO DE LA ASOCIACIÓN y acepta.
"""
from __future__ import annotations

import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def main() -> None:
    ruta = sys.argv[1] if len(sys.argv) > 1 else "oauth_cliente.json"
    flow = InstalledAppFlow.from_client_secrets_file(ruta, SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    with open(ruta, encoding="utf-8") as f:
        cliente = json.load(f)
    cliente = cliente.get("installed") or cliente.get("web") or {}
    print("\nListo. Copia esto en los Secrets de Streamlit (Manage app > Settings > Secrets):\n")
    print("[drive]")
    print(f'client_id = "{cliente.get("client_id", "")}"')
    print(f'client_secret = "{cliente.get("client_secret", "")}"')
    print(f'refresh_token = "{creds.refresh_token}"')
    print('carpeta_raiz_id = ""')
    print("compartir_con_enlace = true")
    print("\nNo compartas estos valores ni los subas al repositorio.")


if __name__ == "__main__":
    main()
