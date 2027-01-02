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
4. Cada operación pasa por `_con_reintentos`: hasta 5 intentos y 20 s en total si
   Google responde 429 o 5xx o no hay red. Si no se puede, lanza `ErrorDatos`,
   con un mensaje que se puede mostrar tal cual.

Dos personas a la vez
---------------------
Sheets no tiene transacciones ni IDs automáticos, así que la app los suple:
- `turno_para_guardar` deja pasar una escritura a la vez. Dentro del turno se lee sin
  caché, se valida y se escribe. Sirve mientras la app corra en un solo proceso; no
  cubre a quien edita el Sheet a mano.
- `aplicar` manda varios cambios en una petición: Google los guarda todos o ninguno.
- Si Google guardó pero la respuesta se perdió, antes de repetir un alta se busca.

Modo demo
---------
Si no hay credenciales en `secrets.toml`, la app usa `MemoriaBackend`, una
base de datos en memoria con datos de ejemplo. Sirve para probar la interfaz
sin Google; los cambios se pierden al reiniciar.
"""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import functools
import logging
import os
import random
import threading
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

ESPERAS = (1, 2, 4, 8)      # segundos entre un intento y el siguiente
PRESUPUESTO = 20            # no se empieza otro intento después de estos segundos
TIEMPO_PETICION = 15        # máximo por petición a Google
ESPERA_TURNO = 30           # máximo esperando a que otra persona termine de guardar


class ErrorDatos(RuntimeError):
    """Error con un mensaje que se puede mostrar tal cual a la persona."""


YA_NO_EXISTE = "Ese registro ya no existe: alguien lo borró. Presiona «Actualizar datos»."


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


def _codigo(e: Exception) -> int:
    from gspread.exceptions import APIError
    return getattr(e.response, "status_code", 0) if isinstance(e, APIError) else 0


def _es_pasajero(e: Exception) -> bool:
    """Google está saturado o no hay red: vale la pena intentar de nuevo."""
    from google.auth.exceptions import TransportError
    from requests.exceptions import ConnectionError, Timeout
    return (_codigo(e) in (429, 500, 502, 503, 504)
            or isinstance(e, (TransportError, ConnectionError, Timeout)))


def _explicar(e: Exception) -> ErrorDatos | None:
    """El mensaje para la persona, o None si el error no viene de Google."""
    from google.auth.exceptions import GoogleAuthError
    from gspread.exceptions import GSpreadException, SpreadsheetNotFound

    if _es_pasajero(e):
        return ErrorDatos("No pudimos conectar con Google. Intenta en un minuto.")
    if isinstance(e, PermissionError) or _codigo(e) == 403:
        return ErrorDatos("La app no tiene permiso para usar el Google Sheet. Un Admin debe "
                          "compartirlo de nuevo con la cuenta de servicio, como editor.")
    if isinstance(e, GoogleAuthError):
        return ErrorDatos("Google no reconoce la cuenta de servicio de la app. Un Admin debe "
                          "revisar los Secrets (ver docs/02_configuracion.md).")
    if isinstance(e, SpreadsheetNotFound) or _codigo(e) == 404:
        return ErrorDatos("No encontramos el Google Sheet. Un Admin debe revisar el "
                          "spreadsheet_id en los Secrets.")
    if isinstance(e, GSpreadException):
        return ErrorDatos("Google no aceptó la operación. Presiona «Actualizar datos» e "
                          "intenta de nuevo.")
    return None


def _con_reintentos(fn):
    """Reintenta ante fallos pasajeros y, si no se puede, lanza `ErrorDatos`. Va solo en las
    operaciones completas: si se anida, los reintentos se multiplican."""
    @functools.wraps(fn)
    def envoltura(*args, **kwargs):
        limite = time.monotonic() + PRESUPUESTO
        for espera in (*ESPERAS, None):
            try:
                return fn(*args, **kwargs)
            except ErrorDatos:
                raise
            except Exception as e:
                # Al azar para que dos personas no vuelvan a chocar en el mismo instante
                pausa = (espera or 0) * random.uniform(0.5, 1)
                if espera and _es_pasajero(e) and time.monotonic() + pausa < limite:
                    log.warning("Google no respondió bien (%s); reintento en %.1f s",
                                _codigo(e) or type(e).__name__, pausa)
                    time.sleep(pausa)
                    continue
                explicado = _explicar(e)
                if explicado is None:
                    raise
                log.warning("Falló la operación con Google: %s %s", type(e).__name__, _codigo(e))
                raise explicado from e
    return envoltura


_turno = threading.RLock()


@contextlib.contextmanager
def turno_para_guardar():
    """Una escritura a la vez en toda la app. Quien ya tiene el turno puede volver a pedirlo."""
    if not _turno.acquire(timeout=ESPERA_TURNO):
        raise ErrorDatos("Alguien más está guardando y Google va lento. Intenta en un minuto.")
    try:
        yield
    finally:
        _turno.release()


# ===========================================================================
# Backend 1: Google Sheets real
# ===========================================================================
class SheetsBackend:
    modo = "google"

    def __init__(self, info_credenciales: dict, spreadsheet_id: str):
        self._libro = self._abrir(info_credenciales, spreadsheet_id)
        self._hojas: dict = {}
        self._encabezados: dict[str, list[str]] = {}
        self._completas: set[str] = set()   # pestañas ya revisadas contra el esquema
        self._candado_hojas = threading.Lock()

    @staticmethod
    @_con_reintentos
    def _abrir(info_credenciales: dict, spreadsheet_id: str):
        import gspread
        from google.oauth2.service_account import Credentials

        creds = Credentials.from_service_account_info(info_credenciales, scopes=SCOPES)
        cliente = gspread.authorize(creds)
        cliente.set_timeout(TIEMPO_PETICION)
        return cliente.open_by_key(spreadsheet_id)

    def _hoja(self, nombre: str):
        """Abre la pestaña; si no existe (apartados nuevos) la crea con sus encabezados."""
        from gspread.exceptions import WorksheetNotFound

        with self._candado_hojas:          # dos lecturas a la vez no crean la pestaña dos veces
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
        return self._leer(nombre)

    def _leer(self, nombre: str) -> list[dict]:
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

    # ---- Escrituras -------------------------------------------------------
    def _guardar(self, escribir, ya_quedo=None):
        """Corre `escribir` en su turno y con reintentos. Un 5xx o un corte no dicen si Google
        alcanzó a guardar: en ese caso se pregunta a `ya_quedo` antes de repetir."""
        dudoso = False

        @_con_reintentos
        def intento():
            nonlocal dudoso
            if dudoso and ya_quedo and ya_quedo():
                return True
            try:
                return escribir()
            except Exception as e:
                dudoso = dudoso or (_es_pasajero(e) and _codigo(e) != 429)
                raise

        with turno_para_guardar():
            try:
                return intento()
            except ErrorDatos as e:
                if not dudoso:
                    raise
                raise ErrorDatos("Google no confirmó si se guardó. Revisa si tu cambio ya "
                                 "aparece antes de repetirlo.") from e

    def _esta(self, nombre: str, fila: dict) -> bool:
        """¿Ya existe esta fila? Por su llave o, si la pestaña no tiene, comparando todo."""
        if llave := LLAVES.get(nombre):
            return bool(self._filas_con(nombre, llave, {fila.get(llave)}))
        buscada = {c: str(_a_celda(fila.get(c, ""))) for c in self.encabezados(nombre)}
        return any({c: str(v) for c, v in f.items()} == buscada for f in self._leer(nombre))

    def _filas_con(self, nombre: str, columna: str, valores: set) -> dict[str, int]:
        """{valor: número de fila} de los `valores` que existen. Si uno se repite, la primera."""
        col = self.encabezados(nombre).index(columna) + 1
        buscados = {str(v).strip() for v in valores}
        filas: dict[str, int] = {}
        for i, v in enumerate(self._hoja(nombre).col_values(col)[1:], start=2):
            if str(v).strip() in buscados:
                filas.setdefault(str(v).strip(), i)
        return filas

    def agregar(self, nombre: str, fila: dict) -> None:
        def escribir():
            enc = self.encabezados(nombre)
            self._hoja(nombre).append_row([_a_celda(fila.get(c, "")) for c in enc],
                                          value_input_option="RAW", table_range="A1")
        self._guardar(escribir, lambda: self._esta(nombre, fila))

    def agregar_varios(self, nombre: str, filas: list[dict]) -> None:
        """Una sola llamada a la API para muchas filas (importaciones)."""
        if not filas:
            return

        def escribir():
            enc = self.encabezados(nombre)
            self._hoja(nombre).append_rows([[_a_celda(f.get(c, "")) for c in enc] for f in filas],
                                           value_input_option="RAW", table_range="A1")
        self._guardar(escribir, lambda: self._esta(nombre, filas[-1]))

    def actualizar(self, nombre: str, columna: str, valor, cambios: dict) -> bool:
        from gspread.utils import rowcol_to_a1

        def escribir() -> bool:
            fila = self._filas_con(nombre, columna, {valor}).get(str(valor).strip())
            if fila is None:
                return False
            enc = self.encabezados(nombre)
            datos = [{"range": rowcol_to_a1(fila, enc.index(c) + 1), "values": [[_a_celda(v)]]}
                     for c, v in cambios.items() if c in enc]
            if datos:
                self._hoja(nombre).batch_update(datos, value_input_option="RAW")
            return True
        return self._guardar(escribir)

    def eliminar(self, nombre: str, columna: str, valor) -> bool:
        def buscar() -> int | None:
            return self._filas_con(nombre, columna, {valor}).get(str(valor).strip())

        def escribir() -> bool:
            fila = buscar()
            if fila is None:
                return False
            self._hoja(nombre).delete_rows(fila)
            return True
        return self._guardar(escribir, lambda: buscar() is None)

    def eliminar_varios(self, nombre: str, columna: str, valores: set[str]) -> int:
        """Borra todas las filas cuyo valor en `columna` esté en `valores`, en una petición."""
        def escribir() -> int:
            peticiones = self._borrar(nombre, columna, valores)
            if peticiones:
                self._libro.batch_update({"requests": peticiones})
            return len(peticiones)
        return self._guardar(escribir)

    def aplicar(self, cambios: list[tuple]) -> None:
        """Varios cambios, en una o más pestañas, en UNA petición: se guardan todos o ninguno.

            ("agregar", pestaña, [fila, ...])
            ("actualizar", pestaña, {llave: {columna: valor}})
            ("borrar", pestaña, {llave, ...})
            ("vaciar", pestaña)                 deja solo los encabezados
        """
        armar = {"agregar": self._agregar, "actualizar": self._actualizar,
                 "borrar": lambda nombre, llaves: self._borrar(nombre, LLAVES[nombre], llaves),
                 "vaciar": self._vaciar}

        def escribir():
            peticiones = [p for tipo, *datos in cambios for p in armar[tipo](*datos)]
            if peticiones:
                self._libro.batch_update({"requests": peticiones})
        altas = [(nombre, filas[0][-1]) for tipo, nombre, *filas in cambios if tipo == "agregar"]
        self._guardar(escribir, (lambda: self._esta(*altas[0])) if altas else None)

    @staticmethod
    def _celda(valor) -> dict:
        valor = _a_celda(valor)
        if valor == "":
            return {}
        tipo = "stringValue" if isinstance(valor, str) else "numberValue"
        return {"userEnteredValue": {tipo: valor}}

    def _agregar(self, nombre: str, filas: list[dict]) -> list[dict]:
        enc = self.encabezados(nombre)
        return [{"appendCells": {"sheetId": self._hoja(nombre).id, "fields": "userEnteredValue",
                                 "rows": [{"values": [self._celda(f.get(c, "")) for c in enc]}
                                          for f in filas]}}]

    def _actualizar(self, nombre: str, cambios: dict[str, dict]) -> list[dict]:
        enc, hoja = self.encabezados(nombre), self._hoja(nombre).id
        filas = self._filas_con(nombre, LLAVES[nombre], set(cambios))
        if len(filas) < len(cambios):
            raise ErrorDatos(YA_NO_EXISTE)
        return [{"updateCells": {"start": {"sheetId": hoja, "rowIndex": filas[str(llave).strip()] - 1,
                                           "columnIndex": enc.index(c)},
                                 "rows": [{"values": [self._celda(v)]}], "fields": "userEnteredValue"}}
                for llave, valores in cambios.items() for c, v in valores.items() if c in enc]

    def _borrar(self, nombre: str, columna: str, valores: set[str]) -> list[dict]:
        """De abajo hacia arriba, para que borrar una fila no mueva el número de las demás."""
        col = self.encabezados(nombre).index(columna) + 1
        hoja, buscados = self._hoja(nombre), {str(v).strip() for v in valores}
        filas = [i for i, v in enumerate(hoja.col_values(col)) if i and str(v).strip() in buscados]
        return [{"deleteDimension": {"range": {"sheetId": hoja.id, "dimension": "ROWS",
                                               "startIndex": i, "endIndex": i + 1}}}
                for i in reversed(filas)]

    def _vaciar(self, nombre: str) -> list[dict]:
        """Limpia las celdas en lugar de borrar filas: Sheets no deja borrar todas las filas
        debajo de una fila congelada."""
        hoja = self._hoja(nombre)
        if hoja.row_count < 2:
            return []
        return [{"updateCells": {"range": {"sheetId": hoja.id, "startRowIndex": 1},
                                 "fields": "userEnteredValue"}}]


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

    def aplicar(self, cambios: list[tuple]) -> None:
        antes = copy.deepcopy(self._datos)
        try:
            for tipo, nombre, *datos in cambios:
                if tipo == "agregar":
                    self.agregar_varios(nombre, datos[0])
                elif tipo == "actualizar":
                    for llave, valores in datos[0].items():
                        if not self.actualizar(nombre, LLAVES[nombre], llave, valores):
                            raise ErrorDatos(YA_NO_EXISTE)
                elif tipo == "borrar":
                    self.eliminar_varios(nombre, LLAVES[nombre], datos[0])
                else:
                    self._datos[nombre] = []
        except Exception:
            self._datos = antes
            raise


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


_CARGA = uuid.uuid4().hex      # cambia cada vez que se carga este archivo


def obtener_backend():
    return _conectar(_CARGA)


@st.cache_resource(show_spinner=False, max_entries=1)      # app.py muestra la pantalla de carga
def _conectar(carga: str):  # noqa: ARG001 (llave de caché)
    """Una conexión por proceso. Al publicar una versión nueva Streamlit no siempre reinicia:
    con `carga` en la llave, el código nuevo no hereda la conexión del anterior."""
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
    filas = obtener_backend().leer(nombre)
    _leidas()[nombre] = (version, time.monotonic())
    return filas


@st.cache_resource(show_spinner=False)
def _leidas() -> dict[str, tuple[int, float]]:
    """Cuándo se leyó cada pestaña y en qué versión: la caché no lo dice."""
    return {}


def en_memoria(nombre: str) -> bool:
    """Si `leer_df` puede contestar sin ir a Google."""
    version, cuando = _leidas().get(nombre, (-1, 0.0))
    return version == _versiones().get(nombre, 0) and time.monotonic() - cuando < TTL_CACHE


def invalidar_cache(nombre: str | None = None) -> None:
    """Invalida la caché de una pestaña (o de todas si nombre es None)."""
    if nombre is None:
        _leer_cacheado.clear()
        _leidas().clear()
        return
    versiones = _versiones()
    versiones[nombre] = versiones.get(nombre, 0) + 1


def leer_df(nombre: str) -> pd.DataFrame:
    """Lee una pestaña como DataFrame con TODAS las columnas del esquema."""
    return _a_tabla(nombre, _leer_cacheado(nombre, _versiones().get(nombre, 0)))


def _a_tabla(nombre: str, filas: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(filas)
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


def leer_fresco_df(nombre: str) -> pd.DataFrame:
    """Igual que `leer_df` pero SIN caché: para validar, dentro del turno, antes de guardar."""
    return _a_tabla(nombre, obtener_backend().leer(nombre))


def _fila_fresca(nombre: str, llave: str) -> dict:
    df = leer_fresco_df(nombre)
    fila = df[df[LLAVES[nombre]] == str(llave).strip()]
    if fila.empty:
        raise ErrorDatos(YA_NO_EXISTE)
    return fila.iloc[0].to_dict()


# ===========================================================================
# Escrituras genéricas
# ===========================================================================
@contextlib.contextmanager
def _escribiendo(*nombres: str):
    """Turno para guardar en estas pestañas. Su caché se renueva aunque algo falle: pudo
    haberse guardado."""
    with turno_para_guardar():
        try:
            yield obtener_backend()
        finally:
            for nombre in nombres:
                invalidar_cache(nombre)


def agregar_filas(nombre: str, filas: list[dict]) -> None:
    with _escribiendo(nombre) as backend:
        backend.agregar_varios(nombre, filas)


def borrar_filas(nombre: str, columna: str, valores: set[str]) -> int:
    with _escribiendo(nombre) as backend:
        return backend.eliminar_varios(nombre, columna, {str(v) for v in valores})


def _agregar(nombre: str, fila: dict) -> None:
    with _escribiendo(nombre) as backend:
        backend.agregar(nombre, fila)


def _actualizar(nombre: str, llave, cambios: dict) -> bool:
    """Lanza `ErrorDatos` si la fila ya no existe, para no anunciar un cambio que no se guardó."""
    with _escribiendo(nombre) as backend:
        if not backend.actualizar(nombre, LLAVES[nombre], llave, cambios):
            raise ErrorDatos(YA_NO_EXISTE)
    return True


def _eliminar(nombre: str, llave) -> bool:
    with _escribiendo(nombre) as backend:
        return backend.eliminar(nombre, LLAVES[nombre], llave)


def _aplicar(cambios: list[tuple]) -> None:
    with _escribiendo(*{nombre for _tipo, nombre, *_datos in cambios}) as backend:
        backend.aplicar(cambios)


def _siguiente(nombre: str, prefijo: str) -> int:
    """Número del siguiente ID consecutivo. Solo es seguro dentro de `turno_para_guardar`."""
    numeros = leer_fresco_df(nombre)["id"].str.extract(rf"{prefijo}-(\d+)")[0].dropna().astype(int)
    return int(numeros.max()) + 1 if not numeros.empty else 1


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
    with turno_para_guardar():
        if datos["usuario"] in set(leer_fresco_df("Usuarios")["usuario"].str.lower()):
            raise ErrorDatos("Ese usuario ya existe. Elige otro.")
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
    with turno_para_guardar():
        pid = f"PRY-{_siguiente('Proyectos', 'PRY'):04d}"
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
    with turno_para_guardar():
        p = _fila_fresca("Proyectos", pid)
        pendientes = _lista(p["solicitudes"])
        if usuario in pendientes or usuario in _lista(p["equipo"]) or usuario == p["lider"]:
            return False
        _actualizar("Proyectos", pid, {"solicitudes": ",".join(pendientes + [usuario])})
    registrar_actividad(usuario, "Proyectos", f"Pidió unirse a {pid} · {p['nombre']}")
    return True


def cancelar_solicitud(pid: str, usuario: str) -> None:
    with turno_para_guardar():
        p = _fila_fresca("Proyectos", pid)
        _actualizar("Proyectos", pid, {"solicitudes": ",".join(
            x for x in _lista(p["solicitudes"]) if x != usuario)})


def resolver_solicitud(pid: str, usuario: str, aprobar: bool, por: str) -> bool:
    """False si la solicitud ya no estaba: la cancelaron o alguien más la resolvió."""
    with turno_para_guardar():
        p = _fila_fresca("Proyectos", pid)
        pendientes = _lista(p["solicitudes"])
        if usuario not in pendientes:
            return False
        cambios = {"solicitudes": ",".join(x for x in pendientes if x != usuario)}
        if aprobar and usuario not in _lista(p["equipo"]):
            cambios["equipo"] = ",".join(_lista(p["equipo"]) + [usuario])
        _actualizar("Proyectos", pid, cambios)
    accion = "Aceptó" if aprobar else "Rechazó"
    registrar_actividad(por, "Proyectos", f"{accion} a {usuario} en {pid} · {p['nombre']}")
    return True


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
    with turno_para_guardar():
        iid = f"INV-{_siguiente('Inventario', 'INV'):04d}"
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
    with turno_para_guardar():
        siguiente = _siguiente("Inventario", "INV")
        ids = [f"INV-{siguiente + i:04d}" for i in range(len(filas))]
        agregar_filas("Inventario", [{**f, "id": i} for f, i in zip(filas, ids)])
    registrar_actividad(por, "Inventario", f"Importó {len(filas)} ítems desde Excel "
                                           f"({ids[0]} a {ids[-1]})" if ids else "Importó 0 ítems")
    return ids


def eliminar_item(item_id: str, por: str) -> bool:
    ok = _eliminar("Inventario", item_id)
    registrar_actividad(por, "Inventario", f"Eliminó {item_id}")
    return ok


def prestar_item(item_id: str, usuario: str) -> tuple[bool, str]:
    """Check-out: valida contra la hoja SIN caché y en su turno, para evitar préstamos dobles."""
    with turno_para_guardar():
        inv = leer_fresco_df("Inventario")
        fila = inv[inv["id"].str.upper() == item_id.strip().upper()]
        if fila.empty:
            return False, f"No existe el ítem {item_id}."
        item = fila.iloc[0]
        if item["estado"] != ESTADO_DISPONIBLE:
            quien = f" (lo tiene {item['prestado_a']})" if item["prestado_a"] else ""
            return False, f"{item['nombre']} no está disponible: {item['estado']}{quien}."
        momento = ahora_txt()
        _aplicar([
            ("actualizar", "Inventario", {item["id"]: {
                "estado": ESTADO_PRESTADO, "prestado_a": usuario, "fecha_prestamo": momento}}),
            ("agregar", "Prestamos", [{
                "id": nuevo_id("PRE"), "item_id": item["id"], "usuario": usuario,
                "fecha_prestamo": momento, "fecha_devolucion": "", "estado": "Activo"}])])
    registrar_actividad(usuario, "Inventario", f"Tomó prestado {item['id']} · {item['nombre']}")
    return True, f"Listo: {item['nombre']} quedó a tu nombre."


def devolver_item(item_id: str, usuario: str, por: str | None = None) -> tuple[bool, str]:
    """Check-in con un clic. `por` permite que un Admin devuelva a nombre de otro. Si la pieza
    ya no la tiene `usuario` (su página estaba vieja), no cambia nada."""
    por = por or usuario
    with turno_para_guardar():
        item = _fila_fresca("Inventario", item_id)
        if item["estado"] != ESTADO_PRESTADO:
            return False, f"{item['nombre']} ya estaba devuelto."
        if item["prestado_a"] != usuario:
            return False, f"{item['nombre']} ahora lo tiene {item['prestado_a'] or 'otra persona'}."
        prestamos = leer_fresco_df("Prestamos")
        activos = prestamos[(prestamos["item_id"] == item_id) & (prestamos["estado"] == "Activo")]
        cierre = {"estado": "Devuelto", "fecha_devolucion": ahora_txt()}
        _aplicar([
            ("actualizar", "Inventario", {item_id: {
                "estado": ESTADO_DISPONIBLE, "prestado_a": "", "fecha_prestamo": ""}}),
            ("actualizar", "Prestamos", dict.fromkeys(activos["id"], cierre))])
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
    with _escribiendo("Horarios") as backend:
        if not backend.actualizar("Horarios", "usuario", usuario, datos):
            backend.agregar("Horarios", datos)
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
        with turno_para_guardar():
            existentes = set(leer_fresco_df(hoja)[LLAVES[hoja]])   # no duplica si se carga 2 veces
            filas = [f for f in filas if str(f[LLAVES[hoja]]) not in existentes]
            if filas:
                agregar_filas(hoja, filas)
        hechos[hoja] = len(filas)
    registrar_actividad(por, "Usuarios", "Cargó datos de prueba en avisos, horarios, carpetas "
                                         "y archivos")
    return hechos


def borrar_todo(por: str) -> int:
    """Deja el Sheet listo para los datos reales: vacía todas las pestañas menos Inventario
    (es el inventario real importado del Excel) y en Usuarios solo deja la cuenta de quien
    lo hace. Como los préstamos se borran, todo el material vuelve a quedar disponible.
    Los archivos ya subidos a Drive no se tocan. Va en una sola petición: si falla, no se
    borra nada."""
    with turno_para_guardar():
        cambios, total = [], 0
        for hoja in ESQUEMA:
            df = leer_fresco_df(hoja)
            if hoja == "Inventario":
                libre = {"estado": ESTADO_DISPONIBLE, "prestado_a": "", "fecha_prestamo": ""}
                prestados = df.loc[df["estado"] == ESTADO_PRESTADO, "id"]
                cambios.append(("actualizar", hoja, dict.fromkeys(prestados, libre)))
            elif hoja == "Usuarios":
                otros = set(df["usuario"]) - {por}
                cambios.append(("borrar", hoja, otros))
                total += len(otros)
            else:
                cambios.append(("vaciar", hoja))
                total += len(df)
        _aplicar(cambios)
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
            total += borrar_filas(hoja, llave, valores)
    registrar_actividad(por, "Usuarios", f"Borró {total} dato(s) de prueba")
    return total
