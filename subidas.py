"""
subidas.py
==========
Subir fotos y archivos desde el celular, la laptop o cualquier dispositivo.

- Con Google Drive configurado ([drive] en Secrets): el archivo se sube a la carpeta de
  la sección y se guarda su enlace.
- Sin Drive: las IMÁGENES se reducen y se guardan dentro de la celda del Sheet (data URI,
  menos de 45 000 caracteres; Sheets permite 50 000). Los documentos necesitan Drive o un
  enlace pegado.
"""
from __future__ import annotations

import base64
import io

import streamlit as st

import drive

TIPOS_IMAGEN = ["png", "jpg", "jpeg", "webp", "gif", "heic", "heif"]
MAX_CARACTERES = 45_000


class ErrorSubida(RuntimeError):
    pass


def es_imagen(nombre: str, mime: str = "") -> bool:
    return (mime or "").startswith("image/") or nombre.lower().rsplit(".", 1)[-1] in TIPOS_IMAGEN


def imagen_a_data_uri(contenido: bytes, max_lado: int = 640) -> str:
    """Reduce la imagen (y la pasa a JPEG) hasta que quepa en una celda del Sheet."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 400_000_000           # fotos de cámaras de muy alta resolución
    try:
        import pillow_heif                         # fotos HEIC/HEIF de iPhone
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    try:
        img = Image.open(io.BytesIO(contenido))
        img.draft("RGB", (max_lado * 2, max_lado * 2))   # JPEG enormes: los lee ya reducidos
        img = ImageOps.exif_transpose(img)          # fotos del celular: respeta la rotación
    except Exception as e:  # noqa: BLE001
        raise ErrorSubida("No pude leer la imagen. Prueba con JPG o PNG.") from e
    if img.mode not in ("RGB", "L"):
        fondo = Image.new("RGB", img.size, "white")
        fondo.paste(img, mask=img.convert("RGBA").getchannel("A"))
        img = fondo
    lado = max_lado
    while lado >= 120:
        copia = img.copy()
        copia.thumbnail((lado, lado))
        for calidad in (82, 70, 58, 46):
            buf = io.BytesIO()
            copia.save(buf, "JPEG", quality=calidad, optimize=True)
            uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            if len(uri) <= MAX_CARACTERES:
                return uri
        lado = int(lado * 0.75)
    raise ErrorSubida("La imagen es demasiado grande para guardarla sin Google Drive.")


def guardar(archivo, carpeta: str, sub: str | None = None) -> dict:
    """Guarda un archivo de st.file_uploader. Devuelve {url, drive_id, nombre, mime}."""
    nombre, mime = archivo.name, archivo.type or ""
    contenido = archivo.getvalue()
    if drive.configurado():
        try:
            res = drive.subir(contenido, nombre, mime, drive.carpeta_seccion(carpeta, sub))
        except drive.ErrorDrive as e:
            raise ErrorSubida(str(e)) from e
        return {"url": res["url"], "drive_id": res["id"], "nombre": nombre, "mime": mime}
    if not es_imagen(nombre, mime):
        raise ErrorSubida(f"«{nombre}» no es una imagen. Para subir documentos hace falta "
                          "configurar Google Drive; mientras tanto pega su enlace.")
    return {"url": imagen_a_data_uri(contenido), "drive_id": "", "nombre": nombre,
            "mime": "image/jpeg"}


def campo_foto(etiqueta: str, actual: str, clave: str, ayuda: str = "") -> tuple:
    """Widgets para una foto: subir desde el dispositivo (en el celular permite usar la
    cámara) o pegar un enlace. Va dentro de un formulario; después de enviarlo, pasa lo
    que devuelve a `foto_final`."""
    archivo = st.file_uploader(etiqueta, type=TIPOS_IMAGEN, key=f"{clave}_archivo",
                               help=ayuda or f"Hasta {drive.MAX_MB} MB. Desde el celular puedes "
                                               "tomar la foto en ese momento.")
    enlace = st.text_input("o pega un enlace", "" if str(actual).startswith("data:") else actual,
                           key=f"{clave}_enlace", placeholder="https://drive.google.com/file/d/…/view")
    return archivo, enlace


def foto_final(campo: tuple, actual: str, carpeta: str) -> str:
    """URL que se guarda: la foto subida, si no el enlace pegado, si no la que ya había."""
    archivo, enlace = campo
    if archivo is not None:
        return guardar(archivo, carpeta)["url"]
    enlace = (enlace or "").strip()
    if enlace:
        return enlace
    return actual if str(actual).startswith("data:") else ""
