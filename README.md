# ⚙️ Dashboard SAIMEC

Dashboard web de gestión interna para SAIMEC hecho con **Python + Streamlit**, usando **Google Sheets** como base de datos (gspread + cuenta de servicio).

## Entregables
1. **Base de datos:** [docs/01_base_de_datos.md](docs/01_base_de_datos.md) — las 8 pestañas y sus columnas exactas.
2. **Configuración:** [docs/02_configuracion.md](docs/02_configuracion.md) — Google Cloud, `credentials.json`, webhook de Discord y despliegue gratuito.
3. **Código:** esta carpeta.

## Inicio rápido (modo demo, sin Google)
```bash
pip install -r requirements.txt
streamlit run app.py
```
Entra con `admin / admin123`, `lider / lider123` o `miembro / miembro123`. Para conectar tu Google Sheet real sigue el Paso 2.

## Estructura
```
saimec/
├── app.py                  # Punto de entrada: login, menú por rol y ruteo
├── database.py             # Google Sheets: caché, reintentos anti-429, CRUD y bitácora
├── auth.py                 # Login con bcrypt, bloqueo por intentos y permisos (RBAC)
├── notificaciones.py       # Webhook de Discord (+ Telegram opcional)
├── esquema.py              # Pestañas, columnas y catálogos (fuente de verdad)
├── componentes.py          # Tarjetas, Post-its, avatares y badges en HTML
├── config.py               # Lectura de secrets y zona horaria
├── styles.css              # Estilos: Post-its, tarjetas de miembros, calendario, semáforo
├── datos_demo.py           # Datos de ejemplo para el modo demo
├── inicializar_hojas.py    # Crea las pestañas y el primer Admin en tu Sheet
├── generar_secrets.py      # Convierte credentials.json en .streamlit/secrets.toml
├── requirements.txt
├── .streamlit/
│   ├── config.toml         # Tema de colores
│   └── secrets.toml.example
└── vistas/
    ├── inicio.py           # Métricas, alertas y calendario
    ├── proyectos.py        # Proyectos + muro de Post-its
    ├── miembros.py         # Directorio visual
    ├── inventario.py       # Inventario, préstamos rápidos y QR
    ├── finanzas.py         # Ingresos/egresos y gráficas
    ├── actividad.py        # Semáforo, trabajo manual y bitácora
    └── usuarios.py         # Mi perfil + gestión de usuarios (Admin)
```

## Permisos por rol
| Acción | Admin | Líder de Proyecto | Miembro |
|---|:-:|:-:|:-:|
| Crear proyectos | ✅ | ✅ (a su nombre) | — |
| Editar avance / estado / equipo | ✅ todos | ✅ los que lidera | — |
| Eliminar proyectos, asignar presupuesto | ✅ | — | — |
| Pegar Post-its, registrar trabajo manual | ✅ | ✅ | ✅ |
| Pedir / devolver material | ✅ | ✅ | ✅ |
| Agregar, editar o borrar inventario | ✅ | — | — |
| Registrar egresos | ✅ | ✅ | ✅ |
| Registrar ingresos, borrar movimientos | ✅ | — | — |
| Agendar eventos en el calendario | ✅ | ✅ | — |
| Ver semáforo y bitácora de todos | ✅ | ✅ | solo lo propio |
| Gestionar usuarios | ✅ | — | — |

Los permisos están en el diccionario `PERMISOS` de `auth.py`; cambiar quién puede hacer qué es editar una línea.

## Cómo agregar algo nuevo
- **Una columna:** agrégala en `esquema.py` y corre `inicializar_hojas.py`.
- **Una alerta:** llama a `notificaciones.notificar(...)` desde la función de `database.py` que corresponda.
- **Una página:** crea `vistas/mi_pagina.py` con una función `mostrar()` y regístrala en `PAGINAS` dentro de `app.py`.
