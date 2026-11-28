"""
datos_prueba.py
===============
Datos de prueba para ver funcionar Avisos, Horarios, Evidencias, Fotos de eventos y
Documentos con el Google Sheet real. El Admin los carga y los borra desde
Usuarios > Datos de prueba.

Cómo se reconocen para poder borrarlos:
- Avisos, Carpetas y Archivos: el id lleva "-PRB" (ej. AVS-PRB01).
- Horarios: la nota termina en "(dato de prueba)". Solo se crean para quien no tenía horario.

Las imágenes son ilustraciones SVG pequeñas guardadas dentro de la celda (no usan Drive).
"""
from __future__ import annotations

import base64
import datetime as dt

import pandas as pd

from config import ahora
from esquema import DIAS_SEMANA, SECCION_DOCUMENTO, SECCION_EVIDENCIA, SECCION_FOTO

MARCA = "-PRB"
NOTA = "(dato de prueba)"
HOJAS = ["Avisos", "Horarios", "Carpetas", "Archivos"]

_COLORES = ["#D7192A", "#111111", "#8C1C24", "#3A3A3A", "#E5484D", "#5A0F15"]


def es_prueba(hoja: str, fila: pd.Series) -> bool:
    if hoja == "Horarios":
        return str(fila.get("nota", "")).endswith(NOTA)
    return MARCA in str(fila.get("id", ""))


def imagen(texto: str, color: str) -> str:
    """Ilustración SVG de 400x300 con el texto al centro, como data URI."""
    texto = texto.replace("&", "y").replace("<", "").replace(">", "")[:28]
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='400' height='300'>"
           f"<rect width='400' height='300' fill='{color}'/>"
           f"<polygon points='0,230 400,150 400,300 0,300' fill='#ffffff' opacity='.12'/>"
           f"<text x='200' y='140' font-family='Arial' font-weight='bold' font-size='26' "
           f"fill='#fff' text-anchor='middle'>{texto}</text>"
           f"<text x='200' y='180' font-family='Arial' font-size='16' fill='#fff' "
           f"text-anchor='middle' opacity='.8'>foto de prueba</text></svg>")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def pagina(titulo: str, lineas: list[str]) -> str:
    """Hoja tamaño carta en SVG que simula un documento (para ver la vista previa)."""
    limpio = lambda t: t.replace("&", "y").replace("<", "").replace(">", "")   # noqa: E731
    texto = "".join(f"<text x='60' y='{190 + i * 34}' font-family='Arial' font-size='18' "
                    f"fill='#222'>{limpio(l)}</text>" for i, l in enumerate(lineas))
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='612' height='792'>"
           f"<rect width='612' height='792' fill='#fff' stroke='#111' stroke-width='4'/>"
           f"<rect width='612' height='18' fill='#D7192A'/>"
           f"<text x='60' y='110' font-family='Arial' font-weight='bold' font-size='28' "
           f"fill='#111'>{limpio(titulo)}</text>"
           f"<line x1='60' y1='135' x2='552' y2='135' stroke='#D7192A' stroke-width='3'/>{texto}"
           f"<text x='60' y='740' font-family='Arial' font-size='14' fill='#888'>"
           f"SAIMEC · documento de prueba</text></svg>")
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _fecha(dias_atras: int, hora: str = "10:00") -> str:
    return f"{(ahora() - dt.timedelta(days=dias_atras)).date().isoformat()} {hora}"


def _bloques(i: int) -> str:
    """Horarios distintos por persona, con varias horas en común (Lun y Mié por la tarde)."""
    base = ["Lun-16", "Lun-17", "Mié-16", "Mié-17"]
    extra = [f"{DIAS_SEMANA[(i + k) % 5]}-{9 + (i * 2 + k) % 9:02d}" for k in range(4)]
    return ",".join(sorted(set(base[: 2 + i % 3] + extra)))


def generar(usuarios: pd.DataFrame, proyectos: pd.DataFrame, eventos: pd.DataFrame,
            horarios: pd.DataFrame, por: str) -> dict[str, list[dict]]:
    activos = usuarios[usuarios["activo"].map(lambda v: str(v).strip().upper() in
                                              {"TRUE", "VERDADERO", "SI", "SÍ", "1", "X"})]
    gente = activos["usuario"].tolist() or [por]
    quien = lambda i: gente[i % len(gente)]                                  # noqa: E731
    pids = proyectos["id"].tolist()
    nombres_p = dict(zip(proyectos["id"], proyectos["nombre"]))
    eids = eventos.sort_values("fecha", ascending=False)["id"].tolist()[:3]
    nombres_e = dict(zip(eventos["id"], eventos["titulo"]))

    avisos = [
        {"id": "AVS-PRB01", "fecha": _fecha(1, "18:00"), "autor": por, "importante": True,
         "titulo": "Asamblea general (prueba)",
         "contenido": "Aviso de prueba fijado arriba por ser importante.\nTraigan su avance."},
        {"id": "AVS-PRB02", "fecha": _fecha(9), "autor": por, "importante": False,
         "titulo": "Material nuevo en el taller (prueba)",
         "contenido": "Llegaron sensores y servomotores. Pídanlos desde Inventario."},
        {"id": "AVS-PRB03", "fecha": _fecha(40), "autor": por, "importante": False,
         "titulo": "Suban sus evidencias (prueba)",
         "contenido": "Recuerden registrar su trabajo con evidencia en Actividad."},
    ]

    con_horario = set(horarios["usuario"]) if not horarios.empty else set()
    filas_h = [{"usuario": u, "bloques": _bloques(i), "actualizado": _fecha(i % 6),
                "nota": f"Puedo en línea los viernes {NOTA}" if i % 3 == 0 else NOTA}
               for i, u in enumerate(g for g in gente if g not in con_horario)][:8]

    carpetas = [{"id": f"CAR-PRB0{i}", "nombre": f"{n} (prueba)", "drive_id": "",
                 "creada_por": por, "fecha": _fecha(30 - i)}
                for i, n in enumerate(["Actas de asamblea", "Reglamentos", "Planos y diseños"], 1)]

    base = {"carpeta_id": "", "evento_id": "", "proyecto_id": "", "nombre_archivo": "",
            "drive_id": ""}
    archivos = []
    evidencias = ["Soldadura del PCB", "Pruebas del motor", "Diseño en CAD", "Cableado",
                  "Ensamble del chasis", "Calibración"]
    for i, t in enumerate(evidencias):
        pid = pids[i % len(pids)] if pids else ""
        archivos.append({**base, "id": f"ARC-PRB{i:02d}", "seccion": SECCION_EVIDENCIA,
                         "fecha": _fecha(3 + i * 17), "usuario": quien(i), "titulo": t,
                         "descripcion": f"Evidencia de prueba de {nombres_p.get(pid, 'la asociación')}.",
                         "proyecto_id": pid, "evento_id": eids[0] if eids and i == 0 else "",
                         "tipo_mime": "image/svg+xml", "url": imagen(t, _COLORES[i % 6])})
    archivos.append({**base, "id": "ARC-PRB06", "seccion": SECCION_EVIDENCIA, "fecha": _fecha(12),
                     "usuario": quien(1), "titulo": "Reporte de avance",
                     "descripcion": "Documento de prueba.", "proyecto_id": pids[0] if pids else "",
                     "tipo_mime": "image/svg+xml",
                     "url": pagina("Reporte de avance", ["Avance general: 65 %",
                                                         "Pendiente: pruebas de campo.",
                                                         "Responsable: equipo del proyecto."])})
    for j, eid in enumerate(eids):
        for k in range(3):
            n = j * 3 + k
            archivos.append({**base, "id": f"ARC-PRB{10 + n:02d}", "seccion": SECCION_FOTO,
                             "fecha": _fecha(2 + n * 9), "usuario": quien(n + 2),
                             "titulo": f"{nombres_e.get(eid, 'Evento')} ({k + 1})",
                             "descripcion": "Foto de prueba.", "evento_id": eid,
                             "tipo_mime": "image/svg+xml",
                             "url": imagen(nombres_e.get(eid, "Evento"), _COLORES[(n + 2) % 6])})
    documentos = [
        ("Acta de la asamblea de octubre", 0, ["Asistentes: 18 miembros.", "1. Informe de tesorería.",
                                                "2. Avance de proyectos.", "3. Asuntos generales."]),
        ("Acta de la asamblea de noviembre", 0, ["Asistentes: 21 miembros.",
                                                  "1. Competencia regional.",
                                                  "2. Compra de material.", "Acuerdos: aprobado."]),
        ("Reglamento interno", 1, ["Art. 1. Del objeto de la asociación.",
                                   "Art. 2. De los miembros.", "Art. 3. De la mesa directiva.",
                                   "Art. 4. Del uso del laboratorio."]),
        ("Plano del chasis", 2, ["Material: aluminio 6061.", "Largo: 420 mm  Ancho: 300 mm.",
                                 "Tolerancia: 0.5 mm.", "Revisión B."]),
    ]
    for n, (t, c, lineas) in enumerate(documentos):
        archivos.append({**base, "id": f"ARC-PRB{30 + n:02d}", "seccion": SECCION_DOCUMENTO,
                         "fecha": _fecha(5 + n * 20), "usuario": por, "titulo": t,
                         "descripcion": "Documento de prueba.", "carpeta_id": carpetas[c]["id"],
                         "tipo_mime": "image/svg+xml", "url": pagina(t, lineas)})

    return {"Avisos": avisos, "Horarios": filas_h, "Carpetas": carpetas, "Archivos": archivos}
