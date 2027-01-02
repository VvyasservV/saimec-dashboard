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
   - **Importante:** ese archivo es una contraseña. **Nunca** lo subas a GitHub ni lo mandes por chat.
   - Si tu organización bloquea la creación de claves (“Disable service account key creation”), un administrador de Google Workspace debe desactivar esa política para este proyecto.
6. Abre `credentials.json` y copia el valor de `client_email` (algo como `tu-bot@tu-proyecto.iam.gserviceaccount.com`).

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
3. **Atajo:** `python generar_secrets.py --credenciales credentials.json --sheet-id TU_ID --discord URL_DEL_WEBHOOK --url-publica URL_DE_LA_APP --salida ~/saimec-secrets.toml` escribe el archivo completo por ti (guárdalo fuera del repositorio y cópialo a `.streamlit/secrets.toml` para probar en local). Si prefieres hacerlo a mano, en `[gcp_service_account]` copia **cada campo** de tu `credentials.json` (mismos nombres).
   El campo `private_key` va entre comillas y conserva los `\n` tal cual vienen en el JSON.
   - Alternativa solo para tu computadora: deja `credentials.json` junto a `app.py`, borra la sección `[gcp_service_account]` y en `[google]` pon `credenciales_archivo = "credentials.json"`.
4. Ajusta `[app] zona_horaria` si no están en `America/Mexico_City`.

Probar en tu computadora:
```bash
streamlit run app.py
```
> Sin `secrets.toml` y con la variable `SAIMEC_DEMO=1` (`SAIMEC_DEMO=1 streamlit run app.py`) la app arranca en **modo demo** con datos de ejemplo (`admin / admin123`, `lider / lider123`, `miembro / miembro123`). Sirve para conocer la interfaz antes de conectar Google.

## D. Webhook de Discord (alertas automáticas)

1. Recomendado: crea un canal de texto solo para los avisos (ej. `#dashboard-avisos`). Quita a `@everyone` el permiso de enviar mensajes.
2. En ese canal: **Editar canal (engrane) → Integraciones → Webhooks → Nuevo webhook**. Ponle nombre (`SAIMEC Dashboard`) → **Copiar URL del webhook**.
   - No hace falta ser dueño del servidor: basta el permiso **Gestionar webhooks** en ese canal. Si no lo tienes, pide a un admin del servidor que te lo dé o que cree el webhook y te mande la URL por privado.
   - La URL es secreta: quien la tenga puede escribir en el canal. No la compartas en chats públicos ni la subas a GitHub.
3. Pégala en `secrets.toml`:
   ```toml
   [notificaciones]
   discord_webhook_url = "https://discord.com/api/webhooks/123.../abc..."
   ```
4. Se envía una alerta cuando:
   - alguien publica un Post-it **Urgente/Bloqueo**,
   - un ítem del inventario pasa a **Agotado/Dañado**,
   - alguien crea una cuenta y hay que aprobarla,
   - se registra un **ingreso o egreso** (sin monto ni concepto),
   - aparece una alerta nueva en Inicio: material agotado o dañado, o un proyecto que vence en 7 días o menos o ya venció. Cada una se manda una sola vez (se guardan en la pestaña `Alertas_enviadas`). La revisión se hace cuando alguien usa la app, como mucho cada 10 minutos; si hay más de 5 nuevas a la vez llega un solo mensaje con el resumen.

   Para recibir también el monto y el concepto, crea un canal **privado** para la mesa directiva y pon su webhook en `discord_webhook_finanzas`. Con él, los movimientos llegan solo a ese canal.

   El código está en `notificaciones.py`; para agregar otra alerta basta con llamar a `notificar(titulo, descripcion, color, campos)`.

**Telegram (opcional):** habla con `@BotFather` → `/newbot` → copia el token. Agrega el bot al grupo, manda un mensaje y abre `https://api.telegram.org/bot<TOKEN>/getUpdates` para ver el `chat.id` (en grupos empieza con `-`). Llena `telegram_bot_token` y `telegram_chat_id`. Si ambos canales están configurados, la alerta llega a los dos.

## E. Subir archivos a Google Drive (evidencias, fotos de eventos y documentos)

Las cuentas de servicio no tienen espacio propio en Drive, así que la app sube los archivos a nombre de una cuenta de Google normal (la tuya por ahora; después, la de la asociación). Se autoriza una sola vez:

1. En [Google Cloud Console](https://console.cloud.google.com/), proyecto `saimec-dashboard`:
   - **APIs y servicios → Biblioteca:** habilita **Google Drive API**.
   - **Pantalla de consentimiento de OAuth:** tipo **Externo**, agrega tu correo como usuario de prueba y después presiona **Publicar app**. Si se queda en modo prueba, el permiso caduca a los 7 días.
   - **Credenciales → Crear credenciales → ID de cliente de OAuth → App de escritorio.** Descarga el JSON y guárdalo como `oauth_cliente.json` en la carpeta del proyecto (está en `.gitignore`).
2. En tu computadora:
   ```bash
   pip install google-auth-oauthlib
   python autorizar_drive.py
   ```
   Se abre el navegador: entra con la cuenta dueña del Drive y acepta. Google puede avisar que la app no está verificada: elige **Configuración avanzada → Ir a saimec-dashboard**.
3. Copia lo que imprime el script en los Secrets de Streamlit (sección `[drive]`).

La app usa el permiso `drive.file`: solo ve los archivos y carpetas que ella misma crea (carpeta **SAIMEC Dashboard**), nunca el resto de tu Drive. Los archivos se comparten como "Cualquier persona con el enlace" para poder mostrar las fotos; cambia `compartir_con_enlace = false` si no lo quieres.

**Cambiar al correo de la asociación:** repite el paso 2 iniciando sesión con ese correo y reemplaza el `refresh_token` en los Secrets. Los archivos ya subidos se quedan en el Drive anterior.

Sin la sección `[drive]` la app sigue funcionando: en lugar del botón para subir, pide pegar el enlace de Drive del archivo.

Fotos de perfil y comprobantes de gastos se siguen pegando como enlace: sube la imagen a Drive, **Compartir → Cualquier persona con el enlace (Lector)** y pega el enlace.

## F. Publicar gratis en Streamlit Community Cloud

1. Sube la carpeta a un repositorio **privado** de GitHub. El `.gitignore` ya excluye `secrets.toml` y `credentials.json`; verifica que no se suban.
2. Entra a <https://share.streamlit.io> con tu GitHub → **Create app** → elige el repo, rama y `app.py`.
   - Si dice *This repository does not exist*, Streamlit aún no tiene acceso a tus repos privados: tu foto → **Settings → Linked accounts** → autoriza GitHub con acceso a repos privados y recarga.
3. En **Advanced settings → Secrets** pega el **contenido** completo de tu `secrets.toml` (no la ruta del archivo) → **Deploy**.
   Si la app dice *Falta configurar la app*, los secretos no se guardaron o les falta algo: **⋮ → Settings → Secrets**, pega y guarda.
4. Copia la URL pública (ej. `https://saimec.streamlit.app`) y ponla en `[app] url_publica` dentro de los Secrets: así los **códigos QR** del inventario abren directo el préstamo del ítem. Descarga las etiquetas QR después de este paso.
5. Una app de un repo privado nace privada. Para que entren los demás: **⋮ → Settings → Sharing → This app is public**. El login de la app sigue protegiendo los datos.
6. Cada `git push` a `main` vuelve a desplegar la app sola. Cambiar Secrets reinicia la app en ~1 minuto.

## F2. Registro de usuarios

- En el login hay una pestaña **Crear cuenta**. Toda cuenta nueva se crea con rol **Miembro** y sin acceso: un Admin la aprueba o la rechaza en **Usuarios → Cuentas por aprobar**, donde también puede cambiarle el rol.
- Para que solo se registren integrantes de SAIMEC, agrega un código en los Secrets y compártelo solo con ellos:
  ```toml
  [app]
  codigo_registro = "UN-CODIGO-SECRETO"
  ```
  Si se deja vacío, cualquiera que tenga el link puede mandar una solicitud, aunque no entra hasta que un Admin la apruebe.

## F3. Códigos QR del inventario

1. Con `url_publica` configurada, el Admin entra a **Inventario → Códigos QR**, elige un ítem y presiona **Descargar etiqueta PNG**.
2. Imprime la etiqueta y pégala en el material o su caja.
3. Al escanearla con el celular se abre la app en **Inventario** con el ID ya escrito en *Préstamo rápido* (si no hay sesión, primero pide iniciar sesión); solo se presiona **Prestar**.
4. Para devolver: **Inventario → Mis préstamos → Devolver material**.

Sin `url_publica` el QR contiene solo el ID (ej. `INV-0003`), que se puede escribir a mano en *Préstamo rápido*.

## G. Cómo se evita el error 429 (Too Many Requests)

Google permite ~60 lecturas por minuto por usuario. La app:
- lee cada pestaña completa en **una sola llamada** y la guarda en caché compartida durante `ttl_cache` segundos (60 por defecto),
- solo escribe cuando presionas un botón (Guardar, Prestar, Devolver…) y después limpia la caché,
- si aun así Google responde 429, reintenta hasta 4 veces más, en un máximo de 20 segundos, y luego avisa que se intente en un minuto.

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
| La app dice “Falta configurar la app” | Los Secrets están vacíos o mal pegados, o falta `spreadsheet_id`: pega el contenido del `secrets.toml` y guarda. |
| La app muestra “Algo falló” con un código | Busca ese código en **Manage app → Logs**: ahí está el detalle del error. |
| “You do not have access to this app” | La app es privada: hazla pública en **Settings → Sharing** o invita a la persona. |
| El QR solo trae el ID | Falta `url_publica` en `[app]`; agrégala y vuelve a descargar las etiquetas. |
