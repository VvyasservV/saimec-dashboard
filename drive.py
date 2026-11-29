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
import uuid

import streamlit as st

from config import secreto, seccion

log = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
API = "https://www.googleapis.com/drive/v3/files"
API_SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
TIPO_CARPETA = "application/vnd.google-apps.folder"
NOMBRE_RAIZ = "SAIMEC Dashboard"
MAX_MB = 25

CARPETA_EVIDENCIAS = "Evidencias de trabajo"
CARPETA_FOTOS = "Fotos de eventos"
CARPETA_DOCUMENTOS = "Documentos"
CARPETA_PERFILES = "Fotos de perfil"
CARPETA_INVENTARIO = "Fotos de inventario"
CARPETA_COMPROBANTES = "Comprobantes"


class ErrorDrive(RuntimeError):
    """Error con un mensaje que se puede mostrar tal cual al usuario."""


def configurado() -> bool:
    d = seccion("drive")
    return bool(d.get("client_id") and d.get("client_secret") and d.get("refresh_token"))


@st.cache_resource(show_spinner=False)
def _sesion():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    d = seccion("drive")
    creds = Credentials(token=None, refresh_token=d["refresh_token"], client_id=d["client_id"],
                        client_secret=d["client_secret"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)
    return AuthorizedSession(creds)


def _revisar(r, accion: str) -> dict:
    if r.status_code in (200, 204):
        return r.json() if r.content else {}
    detalle = r.text[:300]
    log.error("Drive %s falló (%s): %s", accion, r.status_code, detalle)
    if "invalid_grant" in detalle:
        raise ErrorDrive("El permiso de Google Drive venció o se revocó. Un Admin debe correr "
                         "otra vez `python autorizar_drive.py` y actualizar los Secrets.")
    raise ErrorDrive(f"Google Drive rechazó la operación ({accion}, código {r.status_code}).")


def _q(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("'", "\\'")


def _buscar_carpeta(nombre: str, padre: str | None) -> str | None:
    q = f"name = '{_q(nombre)}' and mimeType = '{TIPO_CARPETA}' and trashed = false"
    if padre:
        q += f" and '{padre}' in parents"
    r = _sesion().get(API, params={"q": q, "fields": "files(id)", "pageSize": 1})
    archivos = _revisar(r, "buscar carpeta").get("files", [])
    return archivos[0]["id"] if archivos else None


def crear_carpeta(nombre: str, padre: str | None = None) -> str:
    meta = {"name": nombre, "mimeType": TIPO_CARPETA}
    if padre:
        meta["parents"] = [padre]
    r = _sesion().post(API, params={"fields": "id"}, json=meta)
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
    frontera = f"saimec{uuid.uuid4().hex}"
    meta = json.dumps({"name": nombre, "parents": [carpeta_id]}).encode("utf-8")
    cuerpo = (f"--{frontera}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode()
              + meta
              + f"\r\n--{frontera}\r\nContent-Type: {tipo_mime or 'application/octet-stream'}\r\n\r\n"
              .encode()
              + contenido + f"\r\n--{frontera}--".encode())
    r = _sesion().post(API_SUBIDA, params={"uploadType": "multipart", "fields": "id,webViewLink"},
                       data=cuerpo,
                       headers={"Content-Type": f"multipart/related; boundary={frontera}"},
                       timeout=120)
    datos = _revisar(r, "subir archivo")
    if secreto("drive", "compartir_con_enlace", True):
        compartir_con_enlace(datos["id"])
    return {"id": datos["id"], "url": datos.get("webViewLink")
            or f"https://drive.google.com/file/d/{datos['id']}/view"}


def compartir_con_enlace(archivo_id: str) -> None:
    r = _sesion().post(f"{API}/{archivo_id}/permissions",
                       json={"role": "reader", "type": "anyone"})
    try:
        _revisar(r, "compartir")
    except ErrorDrive:  # el archivo ya subió; solo no se podrá previsualizar
        log.warning("No se pudo compartir %s con enlace", archivo_id)


def mandar_a_papelera(archivo_id: str) -> None:
    """Manda el archivo a la papelera de Drive (se puede recuperar 30 días)."""
    if not archivo_id or not configurado():
        return
    r = _sesion().patch(f"{API}/{archivo_id}", json={"trashed": True})
    _revisar(r, "mandar a la papelera")


def url_carpeta(carpeta_id: str) -> str:
    return f"https://drive.google.com/drive/folders/{carpeta_id}"


def url_miniatura(archivo_id: str, ancho: int = 600) -> str:
    """Imagen directa (requiere que el archivo esté compartido con enlace)."""
    return f"https://lh3.googleusercontent.com/d/{archivo_id}=w{ancho}"
