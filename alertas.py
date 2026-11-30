"""
alertas.py
==========
Las alertas de Inicio (material agotado o dañado, proyectos por vencer y vencidos)
se calculan aquí. Cada alerta NUEVA se manda una sola vez a Discord: la pestaña
"Alertas_enviadas" guarda cuáles ya se mandaron. Cuando una alerta deja de existir
(se repuso el material, se cerró el proyecto o cambió la fecha) se borra de esa
pestaña, así que si vuelve a pasar se avisa otra vez.

Streamlit no corre en segundo plano: la revisión se hace cuando alguien usa la app,
como mucho una vez cada REVISAR_CADA_MIN minutos.
"""
from __future__ import annotations

import logging
import threading
import time

import pandas as pd

import database as db
import notificaciones as notif
from componentes import nombre_de
from config import ahora_txt, hoy
from esquema import ESTADO_AGOTADO, ESTADOS_CERRADOS

log = logging.getLogger(__name__)

DIAS_AVISO = 7               # "por vencer" cuando faltan 7 días o menos
REVISAR_CADA_MIN = 10
MAX_INDIVIDUALES = 5         # si hay más alertas nuevas que esto, se manda un resumen
_candado = threading.Lock()
_ultima = 0.0


def calcular(inv: pd.DataFrame, proy: pd.DataFrame) -> list[dict]:
    """Lista de alertas activas: {clave, color, titulo, detalle, ...}."""
    alertas = []
    for it in inv[inv["estado"] == ESTADO_AGOTADO].to_dict("records"):
        alertas.append({"clave": f"agotado:{it['id']}", "tipo": "agotado", "color": "rojo",
                        "titulo": f"{it['nombre']} está agotado o dañado", "detalle": it["id"],
                        "item": it})
    activos = proy[~proy["estado"].isin(ESTADOS_CERRADOS)]
    for p in activos.to_dict("records"):
        limite = db.a_fecha(p["fecha_limite"])
        if limite is None or pd.isna(limite):
            continue
        dias = (limite.date() - hoy()).days
        avance = int(float(p.get("progreso") or 0))
        if dias < 0:
            alertas.append({"clave": f"vencido:{p['id']}:{p['fecha_limite']}", "tipo": "vencido",
                            "color": "rojo", "titulo": f"{p['nombre']} venció hace {-dias} días",
                            "detalle": f"Avance {avance}%", "proyecto": p, "dias": -dias,
                            "avance": avance})
        elif dias <= DIAS_AVISO:
            alertas.append({"clave": f"vence:{p['id']}:{p['fecha_limite']}", "tipo": "vence",
                            "color": "amarillo", "titulo": f"{p['nombre']} vence en {dias} días",
                            "detalle": f"Avance {avance}%", "proyecto": p, "dias": dias,
                            "avance": avance})
    return alertas


def _enviar(a: dict, usuarios: pd.DataFrame) -> bool:
    if a["tipo"] == "agotado":
        return notif.alerta_inventario_agotado(a["item"]["id"], a["item"]["nombre"], "Dashboard")
    p = a["proyecto"]
    lider = nombre_de(usuarios, p.get("lider", "")) if p.get("lider") else ""
    return notif.alerta_proyecto_fecha(p["nombre"], a["tipo"] == "vencido", a["dias"],
                                       p["fecha_limite"], a["avance"], lider)


def marcar_enviada(clave: str) -> None:
    """Para alertas que ya se mandaron en el momento (p. ej. al marcar un ítem como agotado)."""
    try:
        if clave not in set(db.leer_df("Alertas_enviadas")["clave"]):
            db.agregar_filas("Alertas_enviadas", [{"clave": clave, "fecha": ahora_txt()}])
    except Exception as e:  # noqa: BLE001  nunca debe tumbar la vista
        log.warning("No se pudo registrar la alerta %s: %s", clave, e)


def revisar(forzar: bool = False) -> int:
    """Manda a Discord las alertas nuevas. Devuelve cuántas se mandaron."""
    global _ultima
    if not notif.hay_canal():
        return 0
    if not forzar and time.time() - _ultima < REVISAR_CADA_MIN * 60:
        return 0
    if not _candado.acquire(blocking=False):
        return 0
    try:
        _ultima = time.time()
        activas = calcular(db.leer_df("Inventario"), db.leer_df("Proyectos"))
        enviadas = db.leer_fresco_df("Alertas_enviadas")
        ya = set(enviadas["clave"])
        claves_activas = {a["clave"] for a in activas}
        viejas = ya - claves_activas
        if viejas:
            db.borrar_filas("Alertas_enviadas", "clave", viejas)
        nuevas = [a for a in activas if a["clave"] not in ya]
        if not nuevas:
            return 0
        usuarios = db.leer_df("Usuarios")
        if len(nuevas) > MAX_INDIVIDUALES:
            ok = notif.resumen_alertas([a["titulo"] for a in nuevas])
            enviadas_ok = nuevas if ok else []
        else:
            enviadas_ok = [a for a in nuevas if _enviar(a, usuarios)]
        if enviadas_ok:
            db.agregar_filas("Alertas_enviadas",
                             [{"clave": a["clave"], "fecha": ahora_txt()} for a in enviadas_ok])
        return len(enviadas_ok)
    except Exception as e:  # noqa: BLE001
        log.warning("No se pudieron revisar las alertas: %s", e)
        return 0
    finally:
        _candado.release()
