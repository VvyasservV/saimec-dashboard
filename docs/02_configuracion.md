# Paso 2 · Configuración de Google Cloud, Discord y despliegue

Tiempo estimado: 20–30 minutos la primera vez. Todo es gratuito.

## A. Obtener `credentials.json` (cuenta de servicio)

1. Entra a <https://console.cloud.google.com/> con la cuenta de Google de SAIMEC.
2. Arriba a la izquierda: **Seleccionar proyecto → Proyecto nuevo**. Nombre: `saimec-dashboard` → **Crear**.
3. Con ese proyecto seleccionado, ve a **APIs y servicios → Biblioteca** y habilita estas dos:
   - **Google Sheets API**
   - **Google Drive API**
4. Ve a **IAM y administración → Cuentas de servicio → + Crear cuenta de servicio**.
   - Nombre: `saimec-bot` → **Crear y continuar** → en “Rol” no elijas nada → **Listo**.
5. Abre la cuenta recién creada → pestaña **Claves → Agregar clave → Crear clave nueva → JSON → Crear**.
   Se descarga un archivo; renómbralo a `credentials.json`.
   - ⚠️ Ese archivo es una contraseña. **Nunca** lo subas a GitHub ni lo mandes por chat.
   - Si tu organización bloquea la creación de claves (“Disable service account key creation”), un administrador de Google Workspace debe desactivar esa política para este proyecto.
6. Abre `credentials.json` y copia el valor de `client_email` (algo como `saimec-bot@saimec-dashboard.iam.gserviceaccount.com`).

## B. Preparar el Google Sheet

1. Crea un Google Sheet vacío llamado `SAIMEC_DB`.
2. Botón **Compartir** → pega el `client_email` → permiso **Editor** → desmarca “Notificar” → **Compartir**.
3. Copia el **ID** del Sheet desde la URL:
   `https://docs.google.com/spreadsheets/d/`**`1AbCdEfGh...XyZ`**`/edit`
4. Crea las pestañas automáticamente (en la carpeta del proyecto):
   ```bash
   pip install -r requirements.txt
   python inicializar_hojas.py --credenciales credentials.json \
          --sheet-id 1AbCdEfGh...XyZ --admin tu.usuario --nombre "Tu Nombre"
   ```
   Te pedirá la contraseña del Admin. Al terminar verás las 8 pestañas con encabezados.

## C. Configurar los secretos de la app

1. Copia `.streamlit/secrets.toml.example` como `.streamlit/secrets.toml`.
2. Pega el ID del Sheet en `[google] spreadsheet_id`.
3. **Atajo:** `python generar_secrets.py --credenciales credentials.json --sheet-id TU_ID --discord URL_DEL_WEBHOOK` escribe el `secrets.toml` completo por ti. Si prefieres hacerlo a mano, en `[gcp_service_account]` copia **cada campo** de tu `credentials.json` (mismos nombres).
   El campo `private_key` va entre comillas y conserva los `\n` tal cual vienen en el JSON.
   - Alternativa solo para tu computadora: deja `credentials.json` junto a `app.py`, borra la sección `[gcp_service_account]` y en `[google]` pon `credenciales_archivo = "credentials.json"`.
4. Ajusta `[app] zona_horaria` si no están en `America/Mexico_City`.

Probar en tu computadora:
```bash
streamlit run app.py
```
> Sin `secrets.toml` la app arranca en **modo demo** con datos de ejemplo (`admin / admin123`, `lider / lider123`, `miembro / miembro123`). Sirve para conocer la interfaz antes de conectar Google.

## D. Webhook de Discord (alertas automáticas)

1. En Discord, en el servidor de SAIMEC: clic en el nombre del servidor → **Ajustes del servidor → Integraciones → Webhooks → Nuevo webhook**.
2. Ponle nombre (`SAIMEC Bot`), elige el canal (ej. `#alertas`) → **Copiar URL del webhook**.
3. Pégala en `secrets.toml`:
   ```toml
   [notificaciones]
   discord_webhook_url = "https://discord.com/api/webhooks/123.../abc..."
   ```
4. Se envía una alerta cuando:
   - alguien publica un Post-it **Urgente/Bloqueo**,
   - un ítem del inventario pasa a **Agotado/Dañado**,
   - se registra un **ingreso o egreso**.

   El código está en `notificaciones.py`; para agregar otra alerta basta con llamar a `notificar(titulo, descripcion, color, campos)`.

**Telegram (opcional):** habla con `@BotFather` → `/newbot` → copia el token. Agrega el bot al grupo, manda un mensaje y abre `https://api.telegram.org/bot<TOKEN>/getUpdates` para ver el `chat.id` (en grupos empieza con `-`). Llena `telegram_bot_token` y `telegram_chat_id`. Si ambos canales están configurados, la alerta llega a los dos.

## E. Fotos de perfil y comprobantes en Google Drive

1. Crea en Drive las carpetas `SAIMEC/Fotos` y `SAIMEC/Comprobantes`.
2. Sube la imagen → clic derecho → **Compartir → Acceso general: Cualquier persona con el enlace (Lector)** → **Copiar enlace**.
3. Pega el enlace en “Mi perfil” (foto) o en el formulario de gastos (comprobante). La app convierte el enlace de Drive a uno que se puede mostrar como imagen.

> ¿Por qué no se suben archivos desde la app? Las cuentas de servicio de Google no tienen espacio propio en Drive, así que subir desde la app requeriría una Unidad compartida de Google Workspace. Pegar el enlace funciona con cualquier cuenta gratuita.

## F. Publicar gratis en Streamlit Community Cloud

1. Sube la carpeta a un repositorio **privado** de GitHub. El `.gitignore` ya excluye `secrets.toml` y `credentials.json`; verifica que no se suban.
2. Entra a <https://share.streamlit.io> con tu GitHub → **Create app** → elige el repo, rama y `app.py`.
3. En **Advanced settings → Secrets** pega el contenido completo de tu `secrets.toml` → **Deploy**.
4. Copia la URL pública (ej. `https://saimec.streamlit.app`) y ponla en `[app] url_publica` dentro de los Secrets: así los **códigos QR** del inventario abren directo el préstamo del ítem.

## G. Cómo se evita el error 429 (Too Many Requests)

Google permite ~60 lecturas por minuto por usuario. La app:
- lee cada pestaña completa en **una sola llamada** y la guarda en caché compartida durante `ttl_cache` segundos (60 por defecto),
- solo escribe cuando presionas un botón (Guardar, Prestar, Devolver…) y después limpia la caché,
- si aun así Google responde 429, reintenta automáticamente tras 1, 2, 4 y 8 segundos.

Si la asociación crece mucho, sube `ttl_cache` a 120–300.

## H. Problemas comunes

| Mensaje | Solución |
|---|---|
| `PERMISSION_DENIED` / `403` | No compartiste el Sheet con el `client_email` como **Editor**, o falta habilitar Sheets/Drive API. |
| `SpreadsheetNotFound` | El `spreadsheet_id` está mal copiado. |
| “Falta una pestaña…” | Corre `inicializar_hojas.py` otra vez. |
| `Invalid private key` | En `secrets.toml` el `private_key` debe conservar los `\n` y estar entre comillas dobles. |
| La foto no aparece | El archivo de Drive no está compartido como “Cualquier persona con el enlace”. |
| No llegan alertas a Discord | Revisa la URL del webhook; el canal no debe haberse borrado. |
