"""
esquema.py
==========
Única fuente de verdad sobre la estructura de la base de datos en Google Sheets.

Cada clave de ESQUEMA es el nombre EXACTO de una pestaña (hoja) del archivo de
Google Sheets y su valor es la lista EXACTA de encabezados de la fila 1.
Tanto la app como el script `inicializar_hojas.py` leen de aquí, así que si
agregas una columna, agrégala en este archivo y vuelve a correr el script.
"""

# ---------------------------------------------------------------------------
# Roles (RBAC)
# ---------------------------------------------------------------------------
ROL_ADMIN = "Admin"
ROL_LIDER = "Líder de Proyecto"
ROL_MIEMBRO = "Miembro"
ROLES = [ROL_ADMIN, ROL_LIDER, ROL_MIEMBRO]

# ---------------------------------------------------------------------------
# Catálogos (valores permitidos en columnas tipo "lista")
# ---------------------------------------------------------------------------
ESTADOS_PROYECTO = ["Planeación", "En Desarrollo", "Pruebas", "Finalizado"]

CATEGORIAS_POSTIT = ["Idea", "Urgente/Bloqueo", "Avance", "Tarea"]

ESTADO_DISPONIBLE = "Disponible"
ESTADO_PRESTADO = "En uso (Prestado)"
ESTADO_AGOTADO = "Agotado/Dañado"
ESTADOS_INVENTARIO = [ESTADO_DISPONIBLE, ESTADO_PRESTADO, ESTADO_AGOTADO]

CATEGORIAS_INVENTARIO = [
    "Herramienta", "Componente electrónico", "Material", "Equipo de cómputo",
    "Consumible", "Otro",
]

TIPOS_MOVIMIENTO = ["Ingreso", "Egreso"]
CATEGORIAS_FINANZAS = [
    "Materiales", "Componentes", "Viáticos", "Inscripciones", "Patrocinio",
    "Cuotas", "Donación", "Herramientas", "Eventos", "Otro",
]

TIPOS_EVENTO = ["Asamblea", "Reunión", "Competencia", "Entrega", "Taller", "Otro"]

MODULOS = ["Proyectos", "Post-its", "Inventario", "Finanzas", "Calendario",
           "Usuarios", "Trabajo manual"]

# ---------------------------------------------------------------------------
# Pestañas y columnas exactas
# ---------------------------------------------------------------------------
ESQUEMA = {
    "Usuarios": [
        "usuario",          # login único, en minúsculas (ej. "ana.lopez")
        "nombre",           # nombre completo
        "password_hash",    # hash bcrypt, NUNCA la contraseña en texto plano
        "rol",              # Admin | Líder de Proyecto | Miembro
        "email",
        "telefono",         # con lada, solo dígitos (para WhatsApp)
        "carrera",          # carrera / especialidad
        "rol_saimec",       # puesto en la asociación (ej. "Tesorera", "Vocal")
        "foto_url",         # URL de Google Drive de la foto de perfil
        "activo",           # TRUE / FALSE
        "fecha_alta",       # AAAA-MM-DD
    ],
    "Proyectos": [
        "id",               # PRY-0001
        "nombre",
        "descripcion",
        "estado",           # Planeación | En Desarrollo | Pruebas | Finalizado
        "progreso",         # 0 a 100
        "lider",            # usuario del líder
        "equipo",           # usuarios separados por coma
        "fecha_inicio",     # AAAA-MM-DD
        "fecha_limite",     # AAAA-MM-DD
        "presupuesto",      # monto asignado (solo Admin lo edita)
        "actualizado",      # AAAA-MM-DD HH:MM
    ],
    "Post_its": [
        "id",               # PST-xxxxxx
        "proyecto_id",
        "autor",            # usuario
        "categoria",        # Idea | Urgente/Bloqueo | Avance | Tarea
        "contenido",
        "fecha",            # AAAA-MM-DD HH:MM
    ],
    "Inventario": [
        "id",               # INV-0001 (ID corto, va dentro del QR)
        "nombre",
        "categoria",
        "descripcion",
        "ubicacion",        # estante / caja / laboratorio
        "cantidad",
        "estado",           # Disponible | En uso (Prestado) | Agotado/Dañado
        "prestado_a",       # usuario que lo tiene (vacío si está disponible)
        "fecha_prestamo",   # AAAA-MM-DD HH:MM
        "foto_url",
    ],
    "Prestamos": [
        "id",               # PRE-xxxxxx
        "item_id",
        "usuario",
        "fecha_prestamo",
        "fecha_devolucion",
        "estado",           # Activo | Devuelto
    ],
    "Gastos": [
        "id",               # MOV-xxxxxx
        "fecha",            # AAAA-MM-DD
        "tipo",             # Ingreso | Egreso
        "concepto",
        "monto",            # número positivo
        "categoria",
        "proyecto_id",      # vacío = gasto general de SAIMEC
        "comprobante_url",  # URL del ticket en Google Drive
        "registrado_por",
        "registrado_en",    # AAAA-MM-DD HH:MM
    ],
    "Actividad": [
        "fecha_hora",       # AAAA-MM-DD HH:MM:SS
        "usuario",
        "modulo",
        "descripcion",
        "horas",            # solo en registros manuales
        "tipo",             # Auto | Manual
    ],
    "Calendario": [
        "id",               # EVT-xxxxxx
        "fecha",            # AAAA-MM-DD
        "hora",             # HH:MM (opcional)
        "titulo",
        "tipo",             # Asamblea | Reunión | Competencia | Entrega | Taller | Otro
        "lugar",
        "descripcion",
        "creado_por",
    ],
}

# Columna que identifica de forma única cada fila (para actualizar/borrar)
LLAVES = {
    "Usuarios": "usuario",
    "Proyectos": "id",
    "Post_its": "id",
    "Inventario": "id",
    "Prestamos": "id",
    "Gastos": "id",
    "Calendario": "id",
}
