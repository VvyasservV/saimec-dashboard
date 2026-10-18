"""
config.py
=========
Lectura segura de `st.secrets` y utilidades de fecha/hora.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import streamlit as st


def _secretos() -> dict:
    """Devuelve st.secrets como dict; vacío si no existe secrets.toml."""
    try:
        return st.secrets.to_dict()
    except Exception:  # No hay archivo de secretos (p. ej. modo demo local)
        return {}


def secreto(seccion: str, clave: str, defecto=None):
    return _secretos().get(seccion, {}).get(clave, defecto)


def seccion(nombre: str) -> dict:
    return _secretos().get(nombre, {})


# Zona horaria de la asociación (cámbiala en secrets: [app] zona_horaria)
def zona() -> ZoneInfo:
    return ZoneInfo(secreto("app", "zona_horaria", "America/Mexico_City"))


def ahora() -> dt.datetime:
    return dt.datetime.now(zona()).replace(tzinfo=None, microsecond=0)


def hoy() -> dt.date:
    return ahora().date()


def ahora_txt(segundos: bool = False) -> str:
    return ahora().strftime("%Y-%m-%d %H:%M:%S" if segundos else "%Y-%m-%d %H:%M")


# TTL (segundos) de la caché de lecturas. 60 s ≈ como máximo 1 lectura por
# hoja por minuto, muy por debajo del límite de 60 lecturas/min de Google.
TTL_CACHE = int(secreto("app", "ttl_cache", 60))
