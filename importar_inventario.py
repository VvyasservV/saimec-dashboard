"""
importar_inventario.py
======================
Convierte una hoja de Excel de inventario (como "Inventario de Herramientas_Taller")
en filas para la pestaña Inventario. Lo usa el botón "Importar desde Excel" de
Inventario > Gestionar inventario (solo Admin).

Formato que reconoce: una fila de encabezados con una columna de descripción
(nombre de la herramienta) y, opcionalmente, cantidad y observaciones. Las
filas de título, totales y vacías se ignoran.
"""
from __future__ import annotations

import io
import re
import unicodedata

import pandas as pd

from esquema import ESTADO_AGOTADO, ESTADO_DISPONIBLE, INVENTARIO_PRINCIPAL

PALABRAS_DANADO = ("quemad", "dañad", "danad", "roto", "rota", "no sirve", "no funciona",
                   "descompuest", "agotad")
CATEGORIA_POR_PALABRA = [
    (("remache", "grapa", "lija", "disco", "clavo", "pija", "taquete", "soldadura",
      "pegamento", "silicon", "estaño", "estano", "cinta", "masquin", "diurex", "pritt", "jabon",
      "jabón", "franela", "bolsa", "cordon", "cordón", "tubo termorretractil",
      "tubo termorretráctil"), "Consumible"),
    (("led", "arduino", "sensor", "senssor", "resistencia", "capacitor", "cable", "motor", "fuente",
      "bateria", "batería", "transistor", "pila", "portapilas", "esp-32", "esp32", "modulo",
      "módulo", "servomotor", "micromotor", "pantalla", "driver", "puente", "celda", "antena",
      "bocina", "bornera", "borne", "conector", "adaptador", "cargador", "potenciometro",
      "potenciómetro", "circuito", "buzzer", "fotopuerta", "regulador", "microstep", "disipador",
      "interruptor", "rueda", "usb", "headers", "jumpers", "caja de jumpers", "caja de led",
      "caja de cable", "caja de alambre", "cajita de headers", "dron", "transistor", "micromotor",
      "mini rueda", "mini bateria", "miniplug"), "Componente electrónico"),
    (("multicontacto", "extension", "extensión", "laptop", "computadora", "monitor", "teclado", "mouse", "impresora 3d"), "Equipo de cómputo"),
    (("lamina", "lámina", "madera", "perfil", "placa", "tubo", "pieza"), "Material"),
]


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _normal(texto) -> str:
    return _sin_acentos(str(texto or "")).strip().lower()


def categoria_para(nombre: str) -> str:
    """Solo mira la PRIMERA palabra ("Lijas de metal" = consumible, pero "Pistola de
    silicón" o "Cinta métrica" siguen siendo herramientas). Ante la duda: Herramienta."""
    n = _normal(nombre)
    for palabras, categoria in CATEGORIA_POR_PALABRA:
        if any(re.match(rf"{re.escape(_normal(p))}(es|s)?\b", n) for p in palabras):
            return categoria
    return "Herramienta"


def _buscar_encabezados(crudo: pd.DataFrame) -> tuple[int, dict[str, int]]:
    for i, fila in crudo.head(30).iterrows():
        celdas = {j: _normal(v) for j, v in enumerate(fila.tolist())}
        desc = next((j for j, v in celdas.items() if v.startswith(("descripcion", "nombre",
                                                                    "herramienta"))), None)
        if desc is None:
            continue
        cant = next((j for j, v in celdas.items() if v.startswith("cantidad")), None)
        obs = next((j for j, v in celdas.items() if v.startswith(("observacion", "estado",
                                                                   "notas"))), None)
        ubic = next((j for j, v in celdas.items() if v.startswith(("ubicacion", "lugar",
                                                                    "cajon"))), None)
        return int(i), {"nombre": desc, "cantidad": cant, "obs": obs, "ubic": ubic}
    raise ValueError("No encontré la fila de encabezados: debe haber una columna "
                     "'Descripción' (o 'Nombre') y de preferencia 'Cantidad'.")


def _cantidad(valor, obs: str) -> int:
    try:
        n = int(float(valor))
        if n >= 0:
            return n
    except (TypeError, ValueError):
        pass
    m = re.search(r"\((\d+)\)", obs)          # ej. "freno (2)"
    return int(m.group(1)) if m else 1


def leer_excel(contenido: bytes, ubicacion: str = "Taller",
               inventario: str = INVENTARIO_PRINCIPAL) -> list[dict]:
    """Devuelve filas listas para db.importar_items (sin id)."""
    crudo = pd.read_excel(io.BytesIO(contenido), header=None, dtype=object)
    inicio, col = _buscar_encabezados(crudo)
    filas = []
    for _, r in crudo.iloc[inicio + 1:].iterrows():
        nombre = str(r[col["nombre"]]).strip() if pd.notna(r[col["nombre"]]) else ""
        if not nombre or _normal(nombre).startswith("total"):
            continue
        obs = (str(r[col["obs"]]).strip() if col["obs"] is not None and pd.notna(r[col["obs"]])
               else "")
        cantidad = _cantidad(r[col["cantidad"]] if col["cantidad"] is not None else None, obs)
        danado = any(p in _normal(obs) for p in PALABRAS_DANADO)
        lugar = (str(r[col["ubic"]]).strip() if col["ubic"] is not None and pd.notna(r[col["ubic"]])
                 else "") or ubicacion
        filas.append({"nombre": nombre, "categoria": categoria_para(nombre), "descripcion": obs,
                      "ubicacion": lugar, "cantidad": cantidad,
                      "estado": ESTADO_AGOTADO if danado else ESTADO_DISPONIBLE,
                      "prestado_a": "", "fecha_prestamo": "", "foto_url": "",
                      "inventario": inventario})
    return filas
