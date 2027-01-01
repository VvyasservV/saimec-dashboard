"""
database.py
===========
Capa de acceso a datos de SAIMEC sobre Google Sheets.

Estrategia anti-429 (Too Many Requests)
---------------------------------------
1. La conexión (cliente gspread + hojas + encabezados) se crea UNA vez por
   proceso con `st.cache_resource`.
2. Cada pestaña se lee completa con UNA sola llamada (`get_all_values`) y el
   resultado se guarda con `st.cache_data(ttl=TTL_CACHE)`. Todas las vistas y
   todos los usuarios comparten esa caché.
3. Las escrituras solo ocurren al presionar botones ("Guardar", "Prestar"...),
   usan el mínimo de llamadas (append_row / batch_update) y al terminar
   invalidan SOLO la caché de la pestaña modificada, así la siguiente
   lectura trae datos frescos de esa hoja sin volver a pedir las demás.
4. Toda llamada a la API pasa por `_con_reintentos`, que espera 1, 2, 4 y 8 s
   (backoff exponencial) si Google responde 429 o 5xx.

Modo demo
---------
Si no hay credenciales en `secrets.toml`, la app usa `MemoriaBackend`, una
base de datos en memoria con datos de ejemplo. Sirve para probar la interfaz
sin Google; los cambios se pierden al reiniciar.
"""
from __future__ import annotations

import datetime as dt
import functools
import logging
import os
import time
import uuid

import pandas as pd
import streamlit as st

import notificaciones as notif
from config import TTL_CACHE, ahora_txt, hoy, secreto, seccion
from esquema import (ESQUEMA, ESTADO_AGOTADO, ESTADO_DISPONIBLE,
                     ESTADO_PRESTADO, INVENTARIO_PRINCIPAL, LLAVES)

log = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",    # la hoja se abre por ID: no hace falta Drive
]

# Columnas que se convierten a número al leer
COLUMNAS_NUMERICAS = {"progreso", "presupuesto", "cantidad", "monto", "horas"}


# ===========================================================================
# Utilidades
# ===========================================================================
def _a_celda(valor):
    """Convierte un valor de Python a algo que Sheets guarde tal cual (RAW)."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "TRUE" if valor else "FALSE"
    if isinstance(valor, (int, float)):
        return valor
    if isinstance(valor, dt.datetime):
        return valor.strftime("%Y-%m-%d %H:%M")
    if isinstance(valor, dt.date):
        return valor.isoformat()
    return str(valor)


def a_fecha(valor) -> pd.Timestamp | None:
    """Interpreta 'AAAA-MM-DD', 'AAAA-MM-DD HH:MM' o un número de serie de Sheets."""
    if valor is None or str(valor).strip() in ("", "nan", "None"):
        return None
    try:  # "46000" o "46000.5" = serial de fecha escrito a mano en Sheets
        valor = float(valor)
    except (TypeError, ValueError):
        pass
    if isinstance(valor, (int, float)):  # serial de fecha de Sheets/Excel
        return pd.Timestamp("1899-12-30") + pd.to_timedelta(float(valor), unit="D")
    ts = pd.to_datetime(str(valor), errors="coerce", dayfirst=False)
    return None if pd.isna(ts) else ts


def es_verdadero(valor) -> bool:
    return str(valor).strip().upper() in {"TRUE", "VERDADERO", "SI", "SÍ", "1", "X"}


def nuevo_id(prefijo: str) -> str:
    return f"{prefijo}-{uuid.uuid4().hex[:6].upper()}"


def _con_reintentos(fn):
    """Reintenta llamadas a Google con backoff exponencial ante 429 / 5xx."""
    @functools.wraps(fn)
    def envoltura(*args, **kwargs):
        from gspread.exceptions import APIError
        esperas = [1, 2, 4, 8]
        for intento in range(len(esperas) + 1):
            try:
                return fn(*args, **kwargs)
            except APIError as e:
                codigo = getattr(e.response, "status_code", 0)
                if codigo in (429, 500, 502, 503) and intento < len(esperas):
                    log.warning("Google API %s, reintentando en %ss", codigo, esperas[intento])
                    time.sleep(esperas[intento])
                    continue
                raise
    return envoltura


# ===========================================================================
# Backend 1: Google Sheets real
# ===========================================================================
class SheetsBackend:
    modo = "google"

    def __init__(self, info_credenciales: dict, spreadsheet_id: str):
        import gspread
        from google.oauth2.service_account import Credentials

        creds = Credentials.from_service_account_info(info_credenciales, scopes=SCOPES)
        self._gc = gspread.authorize(creds)
        self._libro = self._gc.open_by_key(spreadsheet_id)
        self._hojas: dict = {}
        self._encabezados: dict[str, list[str]] = {}
        self._completas: set[str] = set()   # pestañas ya revisadas contra el esquema

    @_con_reintentos
    def _hoja(self, nombre: str):
        """Abre la pestaña; si no existe (apartados nuevos) la crea con sus encabezados."""
        from gspread.exceptions import WorksheetNotFound

        if nombre not in self._hojas:
            try:
                self._hojas[nombre] = self._libro.worksheet(nombre)
            except WorksheetNotFound:
                columnas = ESQUEMA[nombre]
                ws = self._libro.add_worksheet(title=nombre, rows=500, cols=len(columnas))
                ws.update([columnas], "A1")
                ws.freeze(rows=1)
                self._encabezados[nombre] = list(columnas)
                self._completas.add(nombre)
                log.info("Pestaña %s creada", nombre)
                self._hojas[nombre] = ws
        return self._hojas[nombre]

    @_con_reintentos
    def encabezados(self, nombre: str) -> list[str]:
        """Encabezados reales de la fila 1. La primera vez agrega al final las
        columnas del esquema que falten, sin mover las existentes."""
        if nombre not in self._completas:
            ws = self._hoja(nombre)
            actuales = [str(c).strip() for c in ws.row_values(1)]
            faltan = [c for c in ESQUEMA.get(nombre, []) if c not in actuales]
            if faltan:
                from gspread.utils import rowcol_to_a1
                if ws.col_count < len(actuales) + len(faltan):
                    ws.add_cols(len(actuales) + len(faltan) - ws.col_count)
                ws.update([faltan], rowcol_to_a1(1, len(actuales) + 1))
                log.info("Columnas agregadas a %s: %s", nombre, faltan)
                actuales += faltan
            self._encabezados[nombre] = actuales
            self._completas.add(nombre)
        return self._encabezados[nombre]

    @_con_reintentos
    def leer(self, nombre: str) -> list[dict]:
        # UNFORMATTED: números como números, sin depender del formato regional
        valores = self._hoja(nombre).get_all_values(value_render_option="UNFORMATTED_VALUE")
        if not valores:
            return []
        enc = [str(c).strip() for c in valores[0]]
        filas = []
        for fila in valores[1:]:
            if not any(str(c).strip() for c in fila):
                continue  # ignora filas vacías
            fila = list(fila) + [""] * (len(enc) - len(fila))
            filas.append(dict(zip(enc, fila)))
        return filas

    @_con_reintentos
    def agregar(self, nombre: str, fila: dict) -> None:
        enc = self.encabezados(nombre)
        self._hoja(nombre).append_row([_a_celda(fila.get(c, "")) for c in enc],
                                      value_input_option="RAW", table_range="A1")

    @_con_reintentos
    def agregar_varios(self, nombre: str, filas: list[dict]) -> None:
        """Una sola llamada a la API para muchas filas (importaciones)."""
        enc = self.encabezados(nombre)
        self._hoja(nombre).append_rows([[_a_celda(f.get(c, "")) for c in enc] for f in filas],
                                       value_input_option="RAW", table_range="A1")

    @_con_reintentos
    def _numero_fila(self, nombre: str, columna: str, valor) -> int | None:
        enc = self.encabezados(nombre)
        col = enc.index(columna) + 1
        for i, v in enumerate(self._hoja(nombre).col_values(col)[1:], start=2):
            if str(v).strip() == str(valor).strip():
                return i
        return None

    @_con_reintentos
    def actualizar(self, nombre: str, columna: str, valor, cambios: dict) -> bool:
        from gspread.utils import rowcol_to_a1

        fila = self._numero_fila(nombre, columna, valor)
        if fila is None:
            return False
        enc = self.encabezados(nombre)
        datos = [{"range": rowcol_to_a1(fila, enc.index(c) + 1), "values": [[_a_celda(v)]]}
                 for c, v in cambios.items() if c in enc]
        if datos:
            self._hoja(nombre).batch_update(datos, value_input_option="RAW")
        return True

    @_con_reintentos
    def eliminar(self, nombre: str, columna: str, valor) -> bool:
        fila = self._numero_fila(nombre, columna, valor)
        if fila is None:
            return False
        self._hoja(nombre).delete_rows(fila)
        return True

    @_con_reintentos
    def eliminar_varios(self, nombre: str, columna: str, valores: set[str]) -> int:
        """Borra todas las filas cuyo valor en `columna` esté en `valores`.
        Lee la columna una vez y borra de abajo hacia arriba para no mover los índices."""
        enc = self.encabezados(nombre)
        col = enc.index(columna) + 1
        hoja = self._hoja(nombre)
        filas = [i for i, v in enumerate(hoja.col_values(col)[1:], start=2)
                 if str(v).strip() in valores]
        for i in reversed(filas):
            hoja.delete_rows(i)
        return len(filas)

    @_con_reintentos
    def vaciar(self, nombre: str) -> int:
        """Borra todas las filas de datos de la pestaña y deja solo los encabezados."""
        from gspread.utils import rowcol_to_a1

        hoja = self._hoja(nombre)
        n = len(self.leer(nombre))
        if hoja.row_count > 1:
            # Se limpian las celdas en lugar de borrar filas: Sheets no deja borrar
            # todas las filas debajo de una fila congelada.
            hoja.batch_clear([f"A2:{rowcol_to_a1(hoja.row_count, max(hoja.col_count, 1))}"])
        return n


# ===========================================================================
# Backend 2: memoria (modo demo, sin Google)
# ===========================================================================
class MemoriaBackend:
    modo = "demo"

    def __init__(self):
        from datos_demo import generar_datos_demo
        self._datos: dict[str, list[dict]] = generar_datos_demo()

    def encabezados(self, nombre: str) -> list[str]:
        return ESQUEMA[nombre]

    def leer(self, nombre: str) -> list[dict]:
        return [dict(f) for f in self._datos.get(nombre, [])]

    def agregar(self, nombre: str, fila: dict) -> None:
        self._datos.setdefault(nombre, []).append(
            {c: _a_celda(fila.get(c, "")) for c in ESQUEMA[nombre]})

    def agregar_varios(self, nombre: str, filas: list[dict]) -> None:
        for f in filas:
            self.agregar(nombre, f)

    def actualizar(self, nombre: str, columna: str, valor, cambios: dict) -> bool:
        for f in self._datos.get(nombre, []):
            if str(f.get(columna)) == str(valor):
                f.update({c: _a_celda(v) for c, v in cambios.items() if c in ESQUEMA[nombre]})
                return True
        return False

    def eliminar(self, nombre: str, columna: str, valor) -> bool:
        filas = self._datos.get(nombre, [])
        for i, f in enumerate(filas):
            if str(f.get(columna)) == str(valor):
                del filas[i]
                return True
        return False

    def eliminar_varios(self, nombre: str, columna: str, valores: set[str]) -> int:
        filas = self._datos.get(nombre, [])
        quedan = [f for f in filas if str(f.get(columna)).strip() not in valores]
        self._datos[nombre] = quedan
        return len(filas) - len(quedan)

    def vaciar(self, nombre: str) -> int:
        n = len(self._datos.get(nombre, []))
        self._datos[nombre] = []
        return n


# ===========================================================================
# Conexión (una por proceso)
# ===========================================================================
class ErrorConfiguracion(Exception):
    """Faltan datos en los Secrets para conectarse a Google Sheets."""


def _credenciales() -> dict | None:
    """Busca la cuenta de servicio en secrets.toml o en un archivo credentials.json."""
    info = seccion("gcp_service_account")
    if info:
        return dict(info)
    ruta = secreto("google", "credenciales_archivo", "credentials.json")
    if ruta and os.path.exists(ruta):
        import json
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    return None


@st.cache_resource(show_spinner="Conectando con Google Sheets…")
def obtener_backend():
    info = _credenciales()
    sheet_id = secreto("google", "spreadsheet_id", "")
    if info and sheet_id:
        return SheetsBackend(info, sheet_id)
    if not es_verdadero(os.environ.get("SAIMEC_DEMO", "")):
        raise ErrorConfiguracion("Faltan [gcp_service_account] o [google] spreadsheet_id")
    return MemoriaBackend()


def modo_demo() -> bool:
    return obtener_backend().modo == "demo"


# ===========================================================================
# Lecturas con caché
# ===========================================================================
@st.cache_resource
def _versiones() -> dict[str, int]:
    """Contador de versión por pestaña, compartido por todas las sesiones.
    Al escribir en una pestaña solo se sube SU versión, así que solo esa
    pestaña se vuelve a leer de Google; las demás siguen en caché."""
    return {}


@st.cache_data(ttl=TTL_CACHE, show_spinner=False, max_entries=200)
def _leer_cacheado(nombre: str, version: int) -> list[dict]:  # noqa: ARG001 (version = llave de caché)
    return obtener_backend().leer(nombre)


def invalidar_cache(nombre: str | None = None) -> None:
    """Invalida la caché de una pestaña (o de todas si nombre es None)."""
    if nombre is None:
        _leer_cacheado.clear()
        return
    versiones = _versiones()
    versiones[nombre] = versiones.get(nombre, 0) + 1


def leer_df(nombre: str) -> pd.DataFrame:
    """Lee una pestaña como DataFrame con TODAS las columnas del esquema."""
    df = pd.DataFrame(_leer_cacheado(nombre, _versiones().get(nombre, 0)))
    for col in ESQUEMA[nombre]:
        if col not in df.columns:
            df[col] = ""
    df = df[ESQUEMA[nombre]].copy()
    for col in COLUMNAS_NUMERICAS & set(df.columns):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    for col in df.columns.difference(list(COLUMNAS_NUMERICAS)):
        df[col] = df[col].astype(str).str.strip()
    if nombre == "Inventario":
        df.loc[df["inventario"] == "", "inventario"] = INVENTARIO_PRINCIPAL
    return df


def _leer_fresco(nombre: str) -> pd.DataFrame:
    """Lectura SIN caché; solo para validar antes de escrituras críticas (préstamos)."""
    return pd.DataFrame(obtener_backend().leer(nombre), columns=ESQUEMA[nombre]).fillna("")


# ===========================================================================
# Escrituras genéricas
# ===========================================================================
def leer_fresco_df(nombre: str) -> pd.DataFrame:
    return _leer_fresco(nombre)


def agregar_filas(nombre: str, filas: list[dict]) -> None:
    obtener_backend().agregar_varios(nombre, filas)
    invalidar_cache(nombre)


def borrar_filas(nombre: str, columna: str, valores: set[str]) -> int:
    n = obtener_backend().eliminar_varios(nombre, columna, {str(v) for v in valores})
    invalidar_cache(nombre)
    return n


def _agregar(nombre: str, fila: dict) -> None:
    obtener_backend().agregar(nombre, fila)
    invalidar_cache(nombre)


def _actualizar(nombre: str, llave, cambios: dict) -> bool:
    ok = obtener_backend().actualizar(nombre, LLAVES[nombre], llave, cambios)
    invalidar_cache(nombre)
    return ok


def _eliminar(nombre: str, llave) -> bool:
    ok = obtener_backend().eliminar(nombre, LLAVES[nombre], llave)
    invalidar_cache(nombre)
    return ok


# ===========================================================================
# Bitácora (Actividad) – se llama automáticamente desde cada acción
# ===========================================================================
def _anotar_actividad(usuario: str, modulo: str, descripcion: str, horas, tipo: str) -> None:
    _agregar("Actividad", {
        "fecha_hora": ahora_txt(segundos=True), "usuario": usuario,
        "modulo": modulo, "descripcion": descripcion, "horas": horas, "tipo": tipo,
    })


def registrar_actividad(usuario: str, modulo: str, descripcion: str,
                        horas: float | str = "", tipo: str = "Auto") -> None:
    try:
        _anotar_actividad(usuario, modulo, descripcion, horas, tipo)
    except Exception as e:  # la bitácora nunca debe tumbar la acción principal
        log.error("No se pudo registrar actividad: %s", e)


def registrar_trabajo(usuario: str, descripcion: str, horas: float) -> None:
    """Horas que la persona registra a mano. Si no se guardan, el error llega a quien llama."""
    _anotar_actividad(usuario, "Trabajo manual", descripcion, horas, "Manual")


# ===========================================================================
# Usuarios
# ===========================================================================
def obtener_usuario(usuario: str) -> dict | None:
    df = leer_df("Usuarios")
    fila = df[df["usuario"].str.lower() == usuario.strip().lower()]
    return None if fila.empty else fila.iloc[0].to_dict()


def crear_usuario(datos: dict, por: str, descripcion: str = "") -> None:
    datos = {**datos, "usuario": datos["usuario"].strip().lower(),
             "fecha_alta": hoy().isoformat(), "activo": datos.get("activo", True)}
    _agregar("Usuarios", datos)
    registrar_actividad(por, "Usuarios",
                        descripcion or f"Creó al usuario {datos['usuario']} ({datos['rol']})")


def actualizar_usuario(usuario: str, cambios: dict, por: str) -> bool:
    ok = _actualizar("Usuarios", usuario, cambios)
    campos = ", ".join(k for k in cambios if k != "password_hash") or "contraseña"
    registrar_actividad(por, "Usuarios", f"Actualizó a {usuario}: {campos}")
    return ok


def resolver_cuenta(usuario: str, aprobar: bool, por: str) -> bool:
    """Aprobar activa la cuenta; rechazar la deja desactivada, sin borrar la fila."""
    ok = _actualizar("Usuarios", usuario, {"activo": aprobar})
    registrar_actividad(por, "Usuarios",
                        f"{'Aprobó' if aprobar else 'Rechazó'} la cuenta de {usuario}")
    return ok


def eliminar_usuario(usuario: str, por: str) -> bool:
    ok = _eliminar("Usuarios", usuario)
    registrar_actividad(por, "Usuarios", f"Eliminó al usuario {usuario}")
    return ok


# ===========================================================================
# Proyectos
# ===========================================================================
def crear_proyecto(datos: dict, por: str) -> str:
    df = leer_df("Proyectos")
    numeros = df["id"].str.extract(r"PRY-(\d+)")[0].dropna().astype(int)
    pid = f"PRY-{(numeros.max() + 1 if not numeros.empty else 1):04d}"
    _agregar("Proyectos", {**datos, "id": pid, "actualizado": ahora_txt()})
    registrar_actividad(por, "Proyectos", f"Creó el proyecto {pid} · {datos['nombre']}")
    return pid


def actualizar_proyecto(pid: str, cambios: dict, por: str) -> bool:
    ok = _actualizar("Proyectos", pid, {**cambios, "actualizado": ahora_txt()})
    detalle = ", ".join(f"{k}={v}" for k, v in cambios.items() if k in ("progreso", "estado"))
    registrar_actividad(por, "Proyectos", f"Actualizó {pid} {detalle}".strip())
    return ok


def _lista(texto) -> list[str]:
    return [x.strip() for x in str(texto or "").split(",") if x.strip()]


def solicitar_unirse(pid: str, usuario: str) -> bool:
    """El miembro pide entrar al equipo; el líder (o el Admin) lo aprueba."""
    p = leer_df("Proyectos").set_index("id").loc[pid]
    pendientes = _lista(p["solicitudes"])
    if usuario in pendientes or usuario in _lista(p["equipo"]) or usuario == p["lider"]:
        return False
    _actualizar("Proyectos", pid, {"solicitudes": ",".join(pendientes + [usuario])})
    registrar_actividad(usuario, "Proyectos", f"Pidió unirse a {pid} · {p['nombre']}")
    return True


def cancelar_solicitud(pid: str, usuario: str) -> None:
    p = leer_df("Proyectos").set_index("id").loc[pid]
    _actualizar("Proyectos", pid, {"solicitudes": ",".join(
        x for x in _lista(p["solicitudes"]) if x != usuario)})


def resolver_solicitud(pid: str, usuario: str, aprobar: bool, por: str) -> None:
    p = leer_df("Proyectos").set_index("id").loc[pid]
    cambios = {"solicitudes": ",".join(x for x in _lista(p["solicitudes"]) if x != usuario)}
    if aprobar and usuario not in _lista(p["equipo"]):
        cambios["equipo"] = ",".join(_lista(p["equipo"]) + [usuario])
    _actualizar("Proyectos", pid, cambios)
    accion = "Aceptó" if aprobar else "Rechazó"
    registrar_actividad(por, "Proyectos", f"{accion} a {usuario} en {pid} · {p['nombre']}")


def eliminar_proyecto(pid: str, por: str) -> bool:
    ok = _eliminar("Proyectos", pid)
    registrar_actividad(por, "Proyectos", f"Eliminó el proyecto {pid}")
    return ok


# ===========================================================================
# Post-its
# ===========================================================================
def crear_postit(proyecto_id: str, proyecto_nombre: str, autor: str,
                 categoria: str, contenido: str) -> None:
    _agregar("Post_its", {"id": nuevo_id("PST"), "proyecto_id": proyecto_id,
                          "autor": autor, "categoria": categoria,
                          "contenido": contenido, "fecha": ahora_txt()})
    registrar_actividad(autor, "Post-its", f"Post-it '{categoria}' en {proyecto_id}")
    if categoria == "Urgente/Bloqueo":
        notif.alerta_postit_urgente(proyecto_nombre, autor, contenido)


def eliminar_postit(postit_id: str, por: str) -> bool:
    ok = _eliminar("Post_its", postit_id)
    registrar_actividad(por, "Post-its", f"Eliminó el post-it {postit_id}")
    return ok


# ===========================================================================
# Inventario y préstamos
# ===========================================================================
def crear_item(datos: dict, por: str) -> str:
    df = leer_df("Inventario")
    numeros = df["id"].str.extract(r"INV-(\d+)")[0].dropna().astype(int)
    iid = f"INV-{(numeros.max() + 1 if not numeros.empty else 1):04d}"
    _agregar("Inventario", {**datos, "id": iid})
    registrar_actividad(por, "Inventario", f"Agregó {iid} · {datos['nombre']}")
    if datos.get("estado") == ESTADO_AGOTADO:
        notif.alerta_inventario_agotado(iid, datos["nombre"], por)
    return iid


def actualizar_item(item_id: str, cambios: dict, por: str, nombre: str = "") -> bool:
    ok = _actualizar("Inventario", item_id, cambios)
    registrar_actividad(por, "Inventario", f"Editó {item_id}: {', '.join(cambios)}")
    if cambios.get("estado") == ESTADO_AGOTADO:
        if notif.alerta_inventario_agotado(item_id, nombre or item_id, por):
            import alertas
            alertas.marcar_enviada(f"agotado:{item_id}")
    return ok


def importar_items(filas: list[dict], por: str) -> list[str]:
    """Agrega muchos ítems de golpe (una escritura) con IDs consecutivos."""
    df = _leer_fresco("Inventario")
    numeros = df["id"].astype(str).str.extract(r"INV-(\d+)")[0].dropna().astype(int)
    siguiente = (numeros.max() + 1) if not numeros.empty else 1
    ids = [f"INV-{siguiente + i:04d}" for i in range(len(filas))]
    obtener_backend().agregar_varios("Inventario", [{**f, "id": i} for f, i in zip(filas, ids)])
    invalidar_cache("Inventario")
    registrar_actividad(por, "Inventario", f"Importó {len(filas)} ítems desde Excel "
                                           f"({ids[0]} a {ids[-1]})" if ids else "Importó 0 ítems")
    return ids


def eliminar_item(item_id: str, por: str) -> bool:
    ok = _eliminar("Inventario", item_id)
    registrar_actividad(por, "Inventario", f"Eliminó {item_id}")
    return ok


def prestar_item(item_id: str, usuario: str) -> tuple[bool, str]:
    """Check-out: valida contra la hoja SIN caché para evitar préstamos dobles."""
    inv = _leer_fresco("Inventario")
    fila = inv[inv["id"].astype(str).str.upper() == item_id.strip().upper()]
    if fila.empty:
        return False, f"No existe el ítem {item_id}."
    item = fila.iloc[0]
    if item["estado"] != ESTADO_DISPONIBLE:
        quien = f" (lo tiene {item['prestado_a']})" if item["prestado_a"] else ""
        return False, f"{item['nombre']} no está disponible: {item['estado']}{quien}."
    momento = ahora_txt()
    _actualizar("Inventario", item["id"], {"estado": ESTADO_PRESTADO,
                                           "prestado_a": usuario, "fecha_prestamo": momento})
    _agregar("Prestamos", {"id": nuevo_id("PRE"), "item_id": item["id"], "usuario": usuario,
                           "fecha_prestamo": momento, "fecha_devolucion": "", "estado": "Activo"})
    registrar_actividad(usuario, "Inventario", f"Tomó prestado {item['id']} · {item['nombre']}")
    return True, f"Listo: {item['nombre']} quedó a tu nombre."


def devolver_item(item_id: str, usuario: str, por: str | None = None) -> tuple[bool, str]:
    """Check-in con un clic. `por` permite que un Admin devuelva a nombre de otro."""
    por = por or usuario
    _actualizar("Inventario", item_id, {"estado": ESTADO_DISPONIBLE,
                                        "prestado_a": "", "fecha_prestamo": ""})
    prestamos = _leer_fresco("Prestamos")
    activos = prestamos[(prestamos["item_id"] == item_id) & (prestamos["estado"] == "Activo")]
    for pid in activos["id"]:
        _actualizar("Prestamos", pid, {"estado": "Devuelto", "fecha_devolucion": ahora_txt()})
    extra = f" (registrado por {por})" if por != usuario else ""
    registrar_actividad(por, "Inventario", f"Devolución de {item_id} de {usuario}{extra}")
    return True, "Material devuelto. ¡Gracias!"


def prestamos_activos(usuario: str | None = None) -> pd.DataFrame:
    inv = leer_df("Inventario")
    df = inv[inv["estado"] == ESTADO_PRESTADO]
    if usuario:
        df = df[df["prestado_a"] == usuario]
    return df


# ===========================================================================
# Finanzas
# ===========================================================================
def registrar_movimiento(datos: dict, por: str, proyecto_nombre: str = "") -> str:
    mid = nuevo_id("MOV")
    _agregar("Gastos", {**datos, "id": mid, "registrado_por": por,
                        "registrado_en": ahora_txt()})
    # Sin monto ni concepto: la bitácora la ven personas que no tienen acceso a finanzas
    registrar_actividad(por, "Finanzas", f"Registró un movimiento ({mid})")
    notif.alerta_nuevo_gasto(datos["tipo"], datos["concepto"], float(datos["monto"]),
                             proyecto_nombre, por, mid)
    return mid


def eliminar_movimiento(mid: str, por: str) -> bool:
    ok = _eliminar("Gastos", mid)
    registrar_actividad(por, "Finanzas", f"Eliminó el movimiento {mid}")
    return ok


# ===========================================================================
# Calendario
# ===========================================================================
def crear_evento(datos: dict, por: str) -> str:
    eid = nuevo_id("EVT")
    _agregar("Calendario", {**datos, "id": eid, "creado_por": por})
    registrar_actividad(por, "Calendario", f"Agendó '{datos['titulo']}' el {datos['fecha']}")
    notif.alerta_evento(datos["titulo"], datos["fecha"], datos.get("hora", ""),
                        datos.get("lugar", ""), datos.get("tipo", ""), por,
                        datos.get("descripcion", ""))
    return eid


def eliminar_evento(eid: str, por: str) -> bool:
    ok = _eliminar("Calendario", eid)
    registrar_actividad(por, "Calendario", f"Eliminó el evento {eid}")
    return ok


# ===========================================================================
# Mesa directiva (acceso a finanzas con aprobación del Admin)
# ===========================================================================
def solicitud_directiva_creada(usuario: str, nombre: str) -> None:
    registrar_actividad(usuario, "Usuarios", "Solicitó acceso de mesa directiva")
    notif.alerta_solicitud_directiva(nombre, usuario)


def solicitar_directiva(usuario: str, nombre: str) -> bool:
    ok = _actualizar("Usuarios", usuario, {"directiva": "Solicitada"})
    solicitud_directiva_creada(usuario, nombre)
    return ok


def resolver_directiva(usuario: str, aprobar: bool, por: str) -> bool:
    """Aprobar deja 'Aprobada'; rechazar o quitar el acceso lo deja vacío."""
    ok = _actualizar("Usuarios", usuario, {"directiva": "Aprobada" if aprobar else ""})
    registrar_actividad(por, "Usuarios", f"{'Aprobó' if aprobar else 'Quitó/rechazó'} "
                                         f"mesa directiva de {usuario}")
    return ok


# ===========================================================================
# Muro de avisos
# ===========================================================================
def publicar_aviso(titulo: str, contenido: str, importante: bool, autor: str,
                   autor_nombre: str = "", avisar_discord: bool = True,
                   proyecto_id: str = "") -> bool | None:
    """Devuelve si llegó a Discord (None si no se pidió mandarlo). Un aviso de proyecto
    solo lo ve su equipo y nunca se manda al canal general de Discord."""
    aid = nuevo_id("AVS")
    _agregar("Avisos", {"id": aid, "fecha": ahora_txt(), "autor": autor, "titulo": titulo,
                        "contenido": contenido, "importante": importante,
                        "proyecto_id": proyecto_id})
    destino = f" para el proyecto {proyecto_id}" if proyecto_id else ""
    registrar_actividad(autor, "Avisos", f"Publicó el aviso '{titulo}'{destino}")
    if not avisar_discord or proyecto_id:
        return None
    return notif.alerta_aviso(titulo, contenido, autor_nombre or autor, importante)


def eliminar_aviso(aid: str, por: str) -> bool:
    ok = _eliminar("Avisos", aid)
    registrar_actividad(por, "Avisos", f"Eliminó el aviso {aid}")
    return ok


# ===========================================================================
# Reportes de problemas, bugs y sugerencias
# ===========================================================================
def enviar_reporte(usuario: str, tipo: str, apartado: str, titulo: str, descripcion: str,
                   captura_url: str = "") -> str:
    rid = nuevo_id("REP")
    momento = ahora_txt()
    _agregar("Reportes", {"id": rid, "fecha": momento, "usuario": usuario, "tipo": tipo,
                          "apartado": apartado, "titulo": titulo, "descripcion": descripcion,
                          "captura_url": captura_url, "estado": "Nuevo", "respuesta": "",
                          "actualizado": momento})
    registrar_actividad(usuario, "Reportes", f"Envió un reporte ({tipo}): '{titulo}'")
    return rid


def atender_reporte(rid: str, estado: str, respuesta: str, por: str) -> bool:
    ok = _actualizar("Reportes", rid, {"estado": estado, "respuesta": respuesta,
                                       "actualizado": ahora_txt()})
    registrar_actividad(por, "Reportes", f"Marcó el reporte {rid} como {estado}")
    return ok


def eliminar_reporte(rid: str, por: str) -> bool:
    ok = _eliminar("Reportes", rid)
    registrar_actividad(por, "Reportes", f"Eliminó el reporte {rid}")
    return ok


# ===========================================================================
# Horarios de disponibilidad
# ===========================================================================
def guardar_horario(usuario: str, bloques: list[str], nota: str, color: str = "") -> None:
    datos = {"usuario": usuario, "bloques": ",".join(sorted(set(bloques))),
             "nota": nota, "actualizado": ahora_txt()}
    if color:
        datos["color"] = color
    if not _actualizar("Horarios", usuario, datos):
        _agregar("Horarios", datos)
    registrar_actividad(usuario, "Horarios", f"Actualizó su horario ({len(set(bloques))} h libres)")


# ===========================================================================
# Archivos en Google Drive (evidencias, fotos de eventos y documentos)
# ===========================================================================
def crear_carpeta(nombre: str, drive_id: str, por: str) -> str:
    cid = nuevo_id("CAR")
    _agregar("Carpetas", {"id": cid, "nombre": nombre, "drive_id": drive_id,
                          "creada_por": por, "fecha": ahora_txt()})
    registrar_actividad(por, "Archivos", f"Creó la carpeta '{nombre}'")
    return cid


def registrar_archivo(datos: dict, por: str, bitacora: bool = True) -> str:
    """`bitacora=False` cuando la acción ya quedó en Actividad (p. ej. un trabajo registrado
    con su evidencia), para no duplicar la línea."""
    aid = nuevo_id("ARC")
    _agregar("Archivos", {**datos, "id": aid, "usuario": por, "fecha": ahora_txt()})
    if bitacora:
        registrar_actividad(por, "Archivos", f"Subió {datos['seccion'].lower()}: {datos['titulo']}")
    return aid


def eliminar_archivo(aid: str, por: str) -> bool:
    ok = _eliminar("Archivos", aid)
    registrar_actividad(por, "Archivos", f"Eliminó el archivo {aid}")
    return ok


# ===========================================================================
# Datos de prueba (los carga y borra el Admin desde Usuarios)
# ===========================================================================
def cargar_datos_prueba(por: str) -> dict[str, int]:
    import datos_prueba

    hechos = {}
    for hoja, filas in datos_prueba.generar(leer_df("Usuarios"), leer_df("Proyectos"),
                                            leer_df("Calendario"), leer_df("Horarios"), por).items():
        existentes = set(leer_df(hoja)[LLAVES[hoja]].astype(str))   # no duplica si se carga 2 veces
        filas = [f for f in filas if str(f[LLAVES[hoja]]) not in existentes]
        if filas:
            obtener_backend().agregar_varios(hoja, filas)
            invalidar_cache(hoja)
        hechos[hoja] = len(filas)
    registrar_actividad(por, "Usuarios", "Cargó datos de prueba en avisos, horarios, carpetas "
                                         "y archivos")
    return hechos


def borrar_todo(por: str) -> int:
    """Deja el Sheet listo para los datos reales: vacía todas las pestañas menos Inventario
    (es el inventario real importado del Excel) y en Usuarios solo deja la cuenta de quien
    lo hace. Como los préstamos se borran, todo el material vuelve a quedar disponible.
    Los archivos ya subidos a Drive no se tocan."""
    backend = obtener_backend()
    total = 0
    for hoja in ESQUEMA:
        if hoja == "Inventario":
            inv = leer_df("Inventario")
            for iid in inv.loc[inv["estado"] == ESTADO_PRESTADO, "id"]:
                backend.actualizar("Inventario", "id", iid, {
                    "estado": ESTADO_DISPONIBLE, "prestado_a": "", "fecha_prestamo": ""})
            continue
        if hoja == "Usuarios":
            otros = set(leer_df("Usuarios")["usuario"].astype(str)) - {por}
            if otros:
                total += backend.eliminar_varios("Usuarios", "usuario", otros)
        else:
            total += backend.vaciar(hoja)
    invalidar_cache()
    registrar_actividad(por, "Usuarios", f"Borró todos los datos para empezar de cero ({total} filas)")
    return total


def borrar_datos_prueba(por: str) -> int:
    import datos_prueba

    total = 0
    for hoja in datos_prueba.HOJAS:
        df = leer_df(hoja)
        if df.empty:
            continue
        llave = LLAVES[hoja]
        valores = set(df.loc[df.apply(lambda r: datos_prueba.es_prueba(hoja, r), axis=1),
                             llave].astype(str))
        if valores:
            total += obtener_backend().eliminar_varios(hoja, llave, valores)
            invalidar_cache(hoja)
    registrar_actividad(por, "Usuarios", f"Borró {total} dato(s) de prueba")
    return total
