# Dashboard SAIMEC

Dashboard web de gestión interna para SAIMEC, hecho con Python y Streamlit, con Google Sheets como base de datos.

**App en línea:** https://vvyasservv-saimec-dashboard-app-mkmbqq.streamlit.app

## Funciones principales

- **Inicio:** avisos recientes, métricas, gráficas de resumen, calendario y alertas.
- **Avisos:** muro de comunicados; cada aviso puede mandarse también a Discord.
- **Proyectos:** avance, cronograma y muro de Post-its por proyecto.
- **Evidencias, Fotos de eventos y Documentos:** archivos subidos directo al Google Drive de la asociación, con carpetas.
- **Horarios:** cada miembro marca sus horas libres y un mapa de calor muestra cuándo coinciden.
- **Miembros:** directorio con contacto por correo y WhatsApp.
- **Inventario:** catálogo, préstamos y devoluciones, etiquetas con código QR e importación desde Excel.
- **Finanzas:** ingresos, egresos, presupuesto por proyecto y gráficas. Solo Admin y mesa directiva aprobada ven saldos; los demás solo reportan sus gastos.
- **Actividad:** semáforo de participación, registro de horas y bitácora exportable.
- **Usuarios:** registro propio con aprobación de un Admin, que también gestiona los roles.
- **Manual de usuario** dentro de la app y alertas automáticas a Discord.

## Requisitos

- Python 3.10 o superior
- Para usar datos reales: una cuenta de servicio de Google Cloud y un Google Sheet compartido con ella

## Instalación y ejecución local

```bash
make instalar
make correr
```

`make instalar` crea `.venv` con las versiones de `requirements.lock`, que están fijadas para Python 3.12. Sin `make`, o con otra versión de Python:

```bash
pip install -r requirements.txt
SAIMEC_DEMO=1 streamlit run app.py
```

Con `SAIMEC_DEMO=1` y sin `.streamlit/secrets.toml`, la app arranca en **modo demo** con datos de ejemplo; `make correr` ya la incluye. Sin la variable ni los secretos muestra un error de configuración. En PowerShell: `$env:SAIMEC_DEMO=1; streamlit run app.py`. El modo demo nunca manda mensajes ni sube archivos. Usuarios de prueba: `admin / admin123`, `lider / lider123`, `miembro / miembro123`.

## Configuración

La app lee su configuración de `.streamlit/secrets.toml` en local, o de *Settings → Secrets* en Streamlit Community Cloud. Plantilla: [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example).

```toml
[app]
zona_horaria = ""
ttl_cache = 60
url_publica = ""
codigo_registro = ""

[google]
spreadsheet_id = ""

[notificaciones]
discord_webhook_url = ""
discord_webhook_finanzas = ""
telegram_bot_token = ""
telegram_chat_id = ""

[drive]
client_id = ""
client_secret = ""
refresh_token = ""
carpeta_raiz_id = ""
compartir_con_enlace = true

[gcp_service_account]
# campos del JSON de la cuenta de servicio
```

Nunca subas a GitHub `secrets.toml`, el JSON de la cuenta de servicio ni la URL del webhook.

Paso a paso (Google Cloud, Google Sheet, Discord, códigos QR, registro y despliegue): [docs/02_configuracion.md](docs/02_configuracion.md).
Estructura de la base de datos: [docs/01_base_de_datos.md](docs/01_base_de_datos.md).

## Estructura

```
├── app.py                # Punto de entrada: login, menú y ruteo
├── auth.py               # Login, registro y permisos por rol
├── database.py           # Acceso a Google Sheets, caché y bitácora
├── notificaciones.py     # Alertas a Discord y Telegram
├── esquema.py            # Pestañas, columnas y catálogos
├── componentes.py        # Piezas visuales reutilizables
├── carga.py              # Siluetas de carga de cada sección
├── graficas.py           # Estilo común de las gráficas
├── config.py             # Lectura de secretos y zona horaria
├── styles.css            # Diseño visual
├── datos_demo.py         # Datos del modo demo
├── inicializar_hojas.py  # Crea las pestañas y el primer Admin
├── generar_secrets.py    # Genera secrets.toml a partir del JSON
├── vistas/               # Una página por apartado del menú
├── tests/                # Pruebas (pytest + AppTest)
├── Makefile              # Instalar, correr, probar y revisar
└── docs/                 # Documentación detallada
```

## Roles y permisos

| Acción | Admin | Líder de Proyecto | Miembro | Mesa directiva |
|---|:-:|:-:|:-:|:-:|
| Crear proyectos | Sí | Sí (a su nombre) | — | Sí |
| Editar proyectos | Todos | Los que lidera | — | Todos |
| Eliminar proyectos, asignar presupuesto | Sí | — | — | Sí |
| Pegar Post-its, registrar horas | Sí | Sí | Sí | Sí |
| Pedir y devolver material | Sí | Sí | Sí | Sí |
| Ver el material prestado y quién lo tiene | Sí | Sí | Sí | Sí |
| Gestionar inventario | Sí | — | — | Sí |
| Reportar sus propios gastos | Sí | Sí | Sí | Sí |
| Ver saldos y movimientos de todos | Sí | — | — | Sí |
| Registrar ingresos, borrar movimientos | Sí | — | — | Sí |
| Publicar avisos, crear carpetas de documentos | Sí | Sí | — | Sí |
| Subir evidencias y fotos, marcar horario | Sí | Sí | Sí | Sí |
| Agendar eventos | Sí | Sí | — | Sí |
| Ver actividad de todos | Sí | Sí | Solo la propia | Sí |
| Enviar reportes de problemas | Sí | Sí | Sí | Sí |
| Gestionar usuarios, atender reportes | Sí | — | — | — |

**Mesa directiva** no es un rol aparte: su columna se suma al rol de la persona. Quien la pide (al registrarse o en Mi perfil) queda como *Solicitada* y no ve nada de finanzas hasta que un Admin la aprueba en Usuarios.

Una cuenta nueva no puede entrar hasta que un Admin la aprueba. El teléfono de cada persona solo lo ven los Admin, salvo que ella elija mostrarlo en *Mi perfil*.

Los permisos se definen en `PERMISOS` y `PERMISOS_DIRECTIVA` dentro de `auth.py`.

## Pruebas

```bash
make probar
make revisar
```

Corren en modo demo (sin `.streamlit/secrets.toml`), sin red ni credenciales. `tests/hoja_falsa.py` imita Google Sheets en memoria para probar también el código que corre en producción.

GitHub Actions ejecuta lo mismo en cada PR y en cada push a `main`, con las versiones fijas y con la versión mínima de Streamlit.

`requirements.txt` declara los rangos que acepta la app y es lo que instala Streamlit Community Cloud. `requirements.lock` fija las versiones exactas para desarrollo y CI; se actualiza con `make fijar`.
