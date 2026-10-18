# Dashboard SAIMEC

Dashboard web de gestión interna para SAIMEC, hecho con Python y Streamlit, con Google Sheets como base de datos.

**App en línea:** https://vvyasservv-saimec-dashboard-app-mkmbqq.streamlit.app

## Funciones principales

- **Inicio:** métricas, gráficas de resumen, calendario y alertas.
- **Proyectos:** avance, cronograma y muro de Post-its por proyecto.
- **Miembros:** directorio con contacto por correo y WhatsApp.
- **Inventario:** catálogo, préstamos y devoluciones, y etiquetas con código QR.
- **Finanzas:** ingresos, egresos, presupuesto por proyecto y gráficas.
- **Actividad:** semáforo de participación, registro de horas y bitácora exportable.
- **Usuarios:** registro propio (siempre como Miembro) y gestión de roles por el Admin.
- **Manual de usuario** dentro de la app y alertas automáticas a Discord.

## Requisitos

- Python 3.10 o superior
- Para usar datos reales: una cuenta de servicio de Google Cloud y un Google Sheet compartido con ella

## Instalación y ejecución local

```bash
pip install -r requirements.txt
streamlit run app.py
```

Sin `.streamlit/secrets.toml` la app arranca en **modo demo** con datos de ejemplo. Usuarios de prueba: `admin / admin123`, `lider / lider123`, `miembro / miembro123`.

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
telegram_bot_token = ""
telegram_chat_id = ""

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
├── graficas.py           # Estilo común de las gráficas
├── config.py             # Lectura de secretos y zona horaria
├── styles.css            # Diseño visual
├── datos_demo.py         # Datos del modo demo
├── inicializar_hojas.py  # Crea las pestañas y el primer Admin
├── generar_secrets.py    # Genera secrets.toml a partir del JSON
├── vistas/               # Una página por apartado del menú
├── tests/                # Pruebas (pytest + AppTest)
└── docs/                 # Documentación detallada
```

## Roles y permisos

| Acción | Admin | Líder de Proyecto | Miembro |
|---|:-:|:-:|:-:|
| Crear proyectos | Sí | Sí (a su nombre) | — |
| Editar proyectos | Todos | Los que lidera | — |
| Eliminar proyectos, asignar presupuesto | Sí | — | — |
| Pegar Post-its, registrar horas | Sí | Sí | Sí |
| Pedir y devolver material | Sí | Sí | Sí |
| Ver todos los préstamos | Sí | Sí | — |
| Gestionar inventario | Sí | — | — |
| Registrar egresos | Sí | Sí | Sí |
| Registrar ingresos, borrar movimientos | Sí | — | — |
| Agendar eventos | Sí | Sí | — |
| Ver actividad de todos | Sí | Sí | Solo la propia |
| Gestionar usuarios | Sí | — | — |

Los permisos se definen en `PERMISOS` dentro de `auth.py`.

## Pruebas

Corren en modo demo (sin `.streamlit/secrets.toml`):

```bash
pip install pytest
python -m pytest tests -q
```
