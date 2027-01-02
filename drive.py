"""
drive.py
========
Sube archivos (evidencias, fotos de eventos y documentos) a Google Drive.

Por qué no se usa la cuenta de servicio
---------------------------------------
Las cuentas de servicio NO tienen espacio propio en Drive: no pueden ser
dueñas de archivos en una carpeta normal de Gmail. Por eso la app sube a
nombre de la cuenta de Google de la asociación, con un permiso (OAuth) que se
autoriza UNA sola vez con `python autorizar_drive.py`. Ese script imprime los
datos que van en los Secrets:

    [drive]
    client_id = "....apps.googleusercontent.com"
    client_secret = "..."
    refresh_token = "..."
    # Opcional: si lo dejas vacío la app crea la carpeta "SAIMEC Dashboard"
    carpeta_raiz_id = ""
    # true = cualquiera con el enlace puede ver (necesario para mostrar fotos)
    compartir_con_enlace = true

El permiso es `drive.file`: la app solo ve y modifica los archivos y carpetas
que ella misma creó, nunca el resto del Drive de la asociación.

Estructura que se crea en Drive:
    SAIMEC Dashboard/
        Evidencias de trabajo/
        Fotos de eventos/<título del evento>/
        Documentos/<carpeta creada desde el dashboard>/
"""
from __future__ import annotations

import json
import logging
import time
import uuid

import requests
import streamlit as st

from config import secreto, seccion

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
API = "https://www.googleapis.com/drive/v3/files"
API_SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
TIPO_CARPETA = "application/vnd.google-apps.folder"
NOMBRE_RAIZ = "SAIMEC Dashboard"
MAX_MB = 50             # igual que server.maxUploadSize en .streamlit/config.toml
LIMITE_MULTIPART = 5 * 1024 * 1024   # arriba de esto Drive pide subida "resumable"
TROZO = 8 * 1024 * 1024              # múltiplo de 256 KB
INTENTOS_SIN_AVANCE = 5              # envíos seguidos en los que Drive no recibió nada nuevo

CARPETA_EVIDENCIAS = "Evidencias de trabajo"
CARPETA_FOTOS = "Fotos de eventos"
CARPETA_DOCUMENTOS = "Documentos"
CARPETA_PERFILES = "Fotos de perfil"
CARPETA_INVENTARIO = "Fotos de inventario"
CARPETA_COMPROBANTES = "Comprobantes"
CARPETA_REPORTES = "Reportes"


class ErrorDrive(RuntimeError):
    """Error con un mensaje que se puede mostrar tal cual al usuario."""


def configurado() -> bool:
    """True si hay permiso para subir. En modo demo nunca se usa el Drive real."""
    import database as db
    d = seccion("drive")
    return bool(d.get("client_id") and d.get("client_secret") and d.get("refresh_token")
                and not db.modo_demo())


@st.cache_resource(show_spinner=False)
def _sesion():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    d = seccion("drive")
    creds = Credentials(token=None, refresh_token=d["refresh_token"], client_id=d["client_id"],
                        client_secret=d["client_secret"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)
    return AuthorizedSession(creds)


PERMISO_VENCIDO = ("El permiso de Google Drive venció o se revocó. Un Admin debe correr otra vez "
                   "`python autorizar_drive.py` y actualizar los Secrets.")


def _pedir(metodo: str, url: str, **kwargs):
    """Toda petición a Drive pasa por aquí: sin red o sin permiso lanza `ErrorDrive`."""
    from google.auth.exceptions import RefreshError, TransportError

    sin_red = ErrorDrive("No pudimos conectar con Google Drive. Intenta en un minuto.")
    try:
        return getattr(_sesion(), metodo)(url, **{"timeout": 30, **kwargs})
    except RefreshError as e:
        log.error("Drive no renovó el permiso: %s", type(e).__name__)
        raise (sin_red if getattr(e, "retryable", False) else ErrorDrive(PERMISO_VENCIDO)) from e
    except (TransportError, requests.RequestException) as e:
        log.warning("Sin conexión con Drive: %s", type(e).__name__)
        raise sin_red from e


def _revisar(r, accion: str) -> dict:
    if r.status_code in (200, 204):
        return r.json() if r.content else {}
    detalle = r.text[:300]
    log.error("Drive %s falló (%s): %s", accion, r.status_code, detalle)
    if "invalid_grant" in detalle:
        raise ErrorDrive(PERMISO_VENCIDO)
    raise ErrorDrive(f"Google Drive rechazó la operación ({accion}, código {r.status_code}).")


def _q(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("'", "\\'")


def _buscar_carpeta(nombre: str, padre: str | None) -> str | None:
    q = f"name = '{_q(nombre)}' and mimeType = '{TIPO_CARPETA}' and trashed = false"
    if padre:
        q += f" and '{padre}' in parents"
    r = _pedir("get", API, params={"q": q, "fields": "files(id)", "pageSize": 1})
    archivos = _revisar(r, "buscar carpeta").get("files", [])
    return archivos[0]["id"] if archivos else None


def crear_carpeta(nombre: str, padre: str | None = None) -> str:
    meta = {"name": nombre, "mimeType": TIPO_CARPETA}
    if padre:
        meta["parents"] = [padre]
    r = _pedir("post", API, params={"fields": "id"}, json=meta)
    return _revisar(r, "crear carpeta")["id"]


@st.cache_resource(show_spinner=False)
def _carpeta(nombre: str, padre: str | None) -> str:
    """Busca la carpeta (solo las que creó la app) y si no existe la crea. Se cachea."""
    return _buscar_carpeta(nombre, padre) or crear_carpeta(nombre, padre)


def carpeta_raiz() -> str:
    return str(secreto("drive", "carpeta_raiz_id", "") or "").strip() or _carpeta(NOMBRE_RAIZ, None)


def carpeta_seccion(nombre: str, sub: str | None = None) -> str:
    """Carpeta de una sección (y opcionalmente una subcarpeta dentro, ej. el evento)."""
    cid = _carpeta(nombre, carpeta_raiz())
    return _carpeta(sub, cid) if sub else cid


def subir(contenido: bytes, nombre: str, tipo_mime: str, carpeta_id: str) -> dict:
    """Sube un archivo y devuelve {'id', 'url'}."""
    if len(contenido) > MAX_MB * 1024 * 1024:
        raise ErrorDrive(f"El archivo pesa más de {MAX_MB} MB.")
    if len(contenido) > LIMITE_MULTIPART:
        datos = _subir_por_partes(contenido, nombre, tipo_mime, carpeta_id)
    else:
        datos = _subir_multipart(contenido, nombre, tipo_mime, carpeta_id)
    if secreto("drive", "compartir_con_enlace", True):
        compartir_con_enlace(datos["id"])
    return {"id": datos["id"], "url": datos.get("webViewLink")
            or f"https://drive.google.com/file/d/{datos['id']}/view"}


def _subir_multipart(contenido: bytes, nombre: str, tipo_mime: str, carpeta_id: str) -> dict:
    """Archivos chicos (hasta 5 MB): una sola petición."""
    frontera = f"saimec{uuid.uuid4().hex}"
    meta = json.dumps({"name": nombre, "parents": [carpeta_id]}).encode("utf-8")
    cuerpo = (f"--{frontera}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
              + meta
              + f"\r\n--{frontera}\r\nContent-Type: {tipo_mime or 'application/octet-stream'}\r\n\r\n"
              .encode()
              + contenido + f"\r\n--{frontera}--".encode())
    r = _pedir("post", API_SUBIDA, params={"uploadType": "multipart", "fields": "id,webViewLink"},
               data=cuerpo, headers={"Content-Type": f"multipart/related; boundary={frontera}"},
               timeout=120)
    return _revisar(r, "subir archivo")


def _subir_por_partes(contenido: bytes, nombre: str, tipo_mime: str, carpeta_id: str) -> dict:
    """Archivos grandes: subida "resumable" en trozos de 8 MB (fotos y videos pesados)."""
    tipo = tipo_mime or "application/octet-stream"
    r = _pedir("post", API_SUBIDA, params={"uploadType": "resumable", "fields": "id,webViewLink"},
               json={"name": nombre, "parents": [carpeta_id]},
               headers={"X-Upload-Content-Type": tipo,
                        "X-Upload-Content-Length": str(len(contenido))}, timeout=60)
    _revisar(r, "iniciar subida")
    destino = r.headers["Location"]
    total, inicio, sin_avance = len(contenido), 0, 0
    while inicio < total:
        fin = min(inicio + TROZO, total)
        r = _pedir("put", destino, data=contenido[inicio:fin], timeout=300,
                   headers={"Content-Type": tipo,
                            "Content-Range": f"bytes {inicio}-{fin - 1}/{total}"})
        if r.status_code == 308:                       # "Range" dice hasta dónde recibió
            rango = r.headers.get("Range", "")
            recibido = int(rango.rsplit("-", 1)[-1]) + 1 if rango else 0
            if recibido > inicio:
                inicio, sin_avance = recibido, 0
                continue
            sin_avance += 1
            if sin_avance == INTENTOS_SIN_AVANCE:
                raise ErrorDrive("La subida a Drive no avanza. Revisa tu conexión e intenta de nuevo.")
            time.sleep(2 ** (sin_avance - 1))
            continue
        return _revisar(r, "subir archivo")
    raise ErrorDrive("La subida a Drive no terminó; inténtalo de nuevo.")


def compartir_con_enlace(archivo_id: str) -> None:
    try:
        _revisar(_pedir("post", f"{API}/{archivo_id}/permissions",
                        json={"role": "reader", "type": "anyone"}), "compartir")
    except ErrorDrive:  # el archivo ya subió; solo no se podrá previsualizar
        log.warning("No se pudo compartir %s con enlace", archivo_id)


def mandar_a_papelera(archivo_id: str) -> None:
    """Manda el archivo a la papelera de Drive (se puede recuperar 30 días)."""
    if not archivo_id or not configurado():
        return
    r = _pedir("patch", f"{API}/{archivo_id}", json={"trashed": True})
    if r.status_code != 404:                # 404: ya no está en Drive, no hay nada que mandar
        _revisar(r, "mandar a la papelera")


def url_carpeta(carpeta_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{carpeta_id}"


def url_miniatura(archivo_id: str, ancho: int = 600) -> str:
    """Imagen directa (requiere que el archivo esté compartido con enlace)."""
    return f"https://lh3.googleusercontent.com/d/{archivo_id}=w{ancho}"
