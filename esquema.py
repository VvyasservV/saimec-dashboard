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

# Valor de la columna "activo" en una cuenta recién registrada. No cuenta como
# verdadero, así que no puede entrar hasta que un Admin la apruebe.
CUENTA_PENDIENTE = "PENDIENTE"

# Mesa directiva: es un acceso extra que se suma al rol (un Líder o un Miembro
# pueden ser de la mesa directiva). Quien lo pide queda "Solicitada" y NO ve
# finanzas hasta que un Admin lo cambia a "Aprobada".
DIRECTIVA = "Mesa directiva"
DIRECTIVA_SOLICITADA = "Solicitada"
DIRECTIVA_APROBADA = "Aprobada"

# ---------------------------------------------------------------------------
# Catálogos (valores permitidos en columnas tipo "lista")
# ---------------------------------------------------------------------------
ESTADOS_PROYECTO = ["Planeación", "En Desarrollo", "Pruebas", "Finalizado", "Cancelado"]
ESTADOS_CERRADOS = ("Finalizado", "Cancelado")   # ya no cuentan como activos

CATEGORIAS_POSTIT = ["Idea", "Urgente/Bloqueo", "Avance", "Tarea"]
TIPOS_REPORTE = ["Problema", "Bug", "Sugerencia"]
ESTADOS_REPORTE = ["Nuevo", "En revisión", "Resuelto", "Descartado"]

ESTADO_DISPONIBLE = "Disponible"
ESTADO_PRESTADO = "En uso (Prestado)"
ESTADO_AGOTADO = "Agotado/Dañado"
ESTADOS_INVENTARIO = [ESTADO_DISPONIBLE, ESTADO_PRESTADO, ESTADO_AGOTADO]

# Inventarios físicos de SAIMEC. Los ítems sin inventario (los primeros que se importaron)
# son del Edificio O.
INVENTARIO_PRINCIPAL = "Edificio O"
INVENTARIOS = [INVENTARIO_PRINCIPAL, "CIA"]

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
           "Usuarios", "Trabajo manual", "Avisos", "Horarios", "Archivos"]

DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
HORAS_DIA = list(range(7, 22))          # bloques de 1 h: 07:00 a 21:00

# Secciones de archivos que se suben a Google Drive
SECCION_EVIDENCIA = "Evidencia de trabajo"
SECCION_FOTO = "Foto de evento"
SECCION_DOCUMENTO = "Documento"
SECCIONES_ARCHIVO = [SECCION_EVIDENCIA, SECCION_FOTO, SECCION_DOCUMENTO]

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
        "activo",           # TRUE | FALSE | PENDIENTE (registrada, sin aprobar)
        "fecha_alta",       # AAAA-MM-DD
        "directiva",        # vacío | Solicitada | Aprobada (acceso a finanzas)
        "mostrar_telefono", # TRUE si la persona quiere que los miembros vean su teléfono
    ],
    "Proyectos": [
        "id",               # PRY-0001
        "nombre",
        "descripcion",
        "estado",           # Planeación | En Desarrollo | Pruebas | Finalizado | Cancelado
        "progreso",         # 0 a 100
        "lider",            # usuario del líder
        "equipo",           # usuarios separados por coma
        "fecha_inicio",     # AAAA-MM-DD
        "fecha_limite",     # AAAA-MM-DD
        "presupuesto",      # monto asignado (solo Admin lo edita)
        "actualizado",      # AAAA-MM-DD HH:MM
        "solicitudes",      # usuarios que pidieron unirse, separados por coma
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
        "inventario",       # a qué inventario pertenece: Edificio O | CIA (vacío = Edificio O)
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
        "id",               # ACT-xxxxxx; los registros viejos no lo tienen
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
    "Avisos": [
        "id",               # AVS-xxxxxx
        "fecha",            # AAAA-MM-DD HH:MM
        "autor",            # usuario
        "titulo",
        "contenido",
        "importante",       # TRUE / FALSE (se fija arriba y se resalta)
        "proyecto_id",      # vacío = para todos; PRY-xxxx = solo para ese proyecto
    ],
    "Horarios": [
        "usuario",
        "bloques",          # "Lun-08,Lun-09,Mar-16" = horas libres de 1 h
        "nota",             # comentario libre (ej. "solo en línea los viernes")
        "actualizado",      # AAAA-MM-DD HH:MM
        "color",            # color con el que se distingue a la persona (#RRGGBB)
    ],
    "Carpetas": [
        "id",               # CAR-xxxxxx
        "nombre",
        "drive_id",         # ID de la carpeta en Google Drive (vacío si no hay Drive)
        "creada_por",
        "fecha",
    ],
    "Alertas_enviadas": [
        "clave",            # agotado:INV-0003 · vence:PRY-0001:2026-12-11 · vencido:PRY-0001:...
        "fecha",            # cuándo se mandó a Discord
    ],
    "Reportes": [
        "id",               # REP-xxxxxx
        "fecha",            # AAAA-MM-DD HH:MM
        "usuario",          # quien lo envió
        "tipo",             # Problema | Bug | Sugerencia
        "apartado",         # en qué parte de la app
        "titulo",
        "descripcion",
        "captura_url",      # foto o captura de pantalla (opcional)
        "estado",           # Nuevo | En revisión | Resuelto | Descartado
        "respuesta",        # lo que contesta el Admin
        "actualizado",      # AAAA-MM-DD HH:MM
    ],
    "Archivos": [
        "id",               # ARC-xxxxxx
        "fecha",            # AAAA-MM-DD HH:MM
        "seccion",          # Evidencia de trabajo | Foto de evento | Documento
        "titulo",
        "descripcion",
        "usuario",          # quién lo subió
        "proyecto_id",      # opcional
        "evento_id",        # opcional (fotos y evidencias de un evento)
        "carpeta_id",       # opcional (documentos)
        "nombre_archivo",
        "tipo_mime",
        "drive_id",         # ID del archivo en Drive
        "url",              # enlace para abrirlo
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
    "Avisos": "id",
    "Horarios": "usuario",
    "Carpetas": "id",
    "Actividad": "id",
    "Archivos": "id",
    "Reportes": "id",
    "Alertas_enviadas": "clave",
}
