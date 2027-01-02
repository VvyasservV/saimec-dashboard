"""
exportar_powerbi.py
===================
Arma un Excel limpio con todos los datos de SAIMEC para usarlo en Power BI (web o
Desktop). Una hoja por pestaña del Sheet, con fechas y números ya tipados, más algunas
columnas calculadas que facilitan los reportes.

Nunca incluye password_hash. Las fotos guardadas dentro de la celda (data URI) se
quitan porque pesan mucho y Power BI no las muestra; los enlaces de Drive sí se quedan.
"""
from __future__ import annotations

import io

import pandas as pd

import database as db
from config import ahora
from esquema import ESTADOS_PROYECTO

MAX_CELDA = 32_767       # letras que caben en una celda de Excel (Sheets admite 50,000)
ORDEN_DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def _fecha(serie: pd.Series) -> pd.Series:
    return pd.to_datetime(serie.map(db.a_fecha), errors="coerce")


def _sin_data_uri(serie: pd.Series) -> pd.Series:
    return serie.map(lambda v: "" if str(v).startswith("data:") else v)


def _mes(serie: pd.Series) -> pd.Series:
    return serie.dt.to_period("M").dt.to_timestamp()


def _hoy() -> pd.Timestamp:
    return pd.Timestamp(ahora().replace(tzinfo=None))


def _hojas() -> dict[str, pd.DataFrame]:
    usuarios = db.leer_df("Usuarios").drop(columns=["password_hash"])
    usuarios["foto_url"] = _sin_data_uri(usuarios["foto_url"])
    usuarios["activo"] = usuarios["activo"].map(db.es_verdadero)
    usuarios["fecha_alta"] = _fecha(usuarios["fecha_alta"])
    nombres = dict(zip(usuarios["usuario"], usuarios["nombre"]))

    gastos = db.leer_df("Gastos")
    gastos["fecha"] = _fecha(gastos["fecha"])
    gastos["registrado_en"] = _fecha(gastos["registrado_en"])
    gastos["comprobante_url"] = _sin_data_uri(gastos["comprobante_url"])
    gastos["monto_con_signo"] = gastos["monto"].where(gastos["tipo"] == "Ingreso", -gastos["monto"])
    gastos["mes"] = _mes(gastos["fecha"])

    proyectos = db.leer_df("Proyectos")
    for c in ("fecha_inicio", "fecha_limite", "actualizado"):
        proyectos[c] = _fecha(proyectos[c])
    proyectos["integrantes"] = proyectos["equipo"].map(
        lambda e: len([x for x in str(e).split(",") if x.strip()]))
    proyectos["estado_orden"] = proyectos["estado"].map(
        lambda e: ESTADOS_PROYECTO.index(e) + 1 if e in ESTADOS_PROYECTO else 0)
    egresos = gastos[gastos["tipo"] == "Egreso"].groupby("proyecto_id")["monto"].sum()
    proyectos["gastado"] = proyectos["id"].map(egresos).fillna(0)
    proyectos["presupuesto_restante"] = proyectos["presupuesto"] - proyectos["gastado"]
    nombres_p = dict(zip(proyectos["id"], proyectos["nombre"]))

    postits = db.leer_df("Post_its")
    postits["fecha"] = _fecha(postits["fecha"])
    postits["proyecto"] = postits["proyecto_id"].map(nombres_p).fillna("")

    inventario = db.leer_df("Inventario")
    inventario["fecha_prestamo"] = _fecha(inventario["fecha_prestamo"])
    inventario["foto_url"] = _sin_data_uri(inventario["foto_url"])
    articulos = dict(zip(inventario["id"], inventario["nombre"]))

    prestamos = db.leer_df("Prestamos")
    prestamos["fecha_prestamo"] = _fecha(prestamos["fecha_prestamo"])
    prestamos["fecha_devolucion"] = _fecha(prestamos["fecha_devolucion"])
    prestamos["articulo"] = prestamos["item_id"].map(articulos).fillna("")
    fin = prestamos["fecha_devolucion"].fillna(_hoy())
    prestamos["dias_prestado"] = (fin - prestamos["fecha_prestamo"]).dt.days
    prestamos["mes"] = _mes(prestamos["fecha_prestamo"])

    actividad = db.leer_df("Actividad")
    actividad["fecha_hora"] = _fecha(actividad["fecha_hora"])
    actividad["fecha"] = actividad["fecha_hora"].dt.normalize()
    actividad["semana"] = actividad["fecha_hora"].dt.to_period("W").dt.start_time

    calendario = db.leer_df("Calendario")
    calendario["fecha"] = _fecha(calendario["fecha"])
    calendario["mes"] = _mes(calendario["fecha"])

    avisos = db.leer_df("Avisos")
    avisos["fecha"] = _fecha(avisos["fecha"])
    avisos["importante"] = avisos["importante"].map(db.es_verdadero)
    avisos["autor_nombre"] = avisos["autor"].map(nombres).fillna(avisos["autor"])
    avisos["proyecto"] = avisos["proyecto_id"].map(nombres_p).fillna("")

    horarios = db.leer_df("Horarios")
    horarios["actualizado"] = _fecha(horarios["actualizado"])
    filas = []
    for h in horarios.to_dict("records"):
        for b in str(h["bloques"]).split(","):
            dia, _, hora = b.strip().partition("-")
            if not hora.isdigit():
                continue
            filas.append({"usuario": h["usuario"], "nombre": nombres.get(h["usuario"], h["usuario"]),
                          "dia": dia, "dia_orden": ORDEN_DIAS.index(dia) + 1 if dia in ORDEN_DIAS else 0,
                          "hora": int(hora), "bloque": f"{int(hora):02d}:00-{int(hora) + 1:02d}:00"})
    disponibilidad = pd.DataFrame(filas, columns=["usuario", "nombre", "dia", "dia_orden", "hora",
                                                  "bloque"])

    carpetas = db.leer_df("Carpetas")
    carpetas["fecha"] = _fecha(carpetas["fecha"])

    archivos = db.leer_df("Archivos")
    archivos["fecha"] = _fecha(archivos["fecha"])
    archivos["url"] = _sin_data_uri(archivos["url"])
    archivos["proyecto"] = archivos["proyecto_id"].map(nombres_p).fillna("")
    archivos["mes"] = _mes(archivos["fecha"])

    reportes = db.leer_df("Reportes")
    for c in ("fecha", "actualizado"):
        reportes[c] = _fecha(reportes[c])
    reportes["captura_url"] = _sin_data_uri(reportes["captura_url"])
    reportes["nombre"] = reportes["usuario"].map(nombres).fillna(reportes["usuario"])

    from vistas.actividad import calcular_semaforo
    sem = calcular_semaforo()
    participacion = pd.DataFrame({
        "usuario": sem.get("usuario", pd.Series(dtype=str)),
        "nombre": sem.get("nombre", pd.Series(dtype=str)),
        "ultima_actividad": pd.to_datetime(sem.get("ultima", pd.Series(dtype=object)), errors="coerce"),
        "dias_sin_actividad": sem.get("dias", pd.Series(dtype=float)),
        "semaforo": sem.get("estado", pd.Series(dtype=str)),
        "horas_30_dias": sem.get("horas_30", pd.Series(dtype=float))})
    participacion["corte"] = _hoy().normalize()

    return {"Usuarios": usuarios, "Proyectos": proyectos, "Post_its": postits,
            "Inventario": inventario, "Prestamos": prestamos, "Gastos": gastos,
            "Actividad": actividad, "Calendario": calendario, "Participacion": participacion,
            "Avisos": avisos, "Horarios": horarios, "Disponibilidad": disponibilidad,
            "Carpetas": carpetas, "Archivos": archivos, "Reportes": reportes}


def _sin_formulas(hoja) -> None:
    """Un texto que empieza con "=" es lo que alguien escribió, no una fórmula."""
    for fila in hoja.iter_rows():
        for celda in fila:
            if celda.data_type == "f":
                celda.data_type = "s"


def generar_respaldo() -> bytes:
    """Excel con las pestañas tal como están en el Sheet, menos las contraseñas. No es el de
    Power BI: no calcula ni quita nada, para poder volver a capturar los datos desde aquí."""
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        pd.DataFrame({"Respaldo de SAIMEC": [
            f"Hecho el {ahora():%Y-%m-%d %H:%M}.",
            "No trae contraseñas: quien se recupere de aquí necesita una nueva.",
            f"Excel corta los textos en {MAX_CELDA} letras. Si una foto no cabe, sigue en la "
            "columna (2): junta las dos partes, sin espacio."]}).to_excel(
                xl, sheet_name="Leeme", index=False)
        for nombre, columnas in db.ESQUEMA.items():
            df = pd.DataFrame(db.obtener_backend().leer(nombre))
            df = df.reindex(columns=[*columnas, *df.columns.difference(columnas)])
            df = df.drop(columns="password_hash", errors="ignore").astype(object)
            for c in list(df.columns):
                df[c] = df[c].map(lambda v: ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v)
                largos = df[c].map(lambda v: isinstance(v, str) and len(v) > MAX_CELDA)
                if largos.any():
                    resto = df[c].where(largos, "").str[MAX_CELDA:]
                    df.insert(df.columns.get_loc(c) + 1, f"{c} (2)", resto)
                    df[c] = df[c].map(lambda v: v[:MAX_CELDA] if isinstance(v, str) else v)
            df.to_excel(xl, sheet_name=nombre, index=False)
            _sin_formulas(xl.sheets[nombre])
    return buf.getvalue()


def generar_excel() -> bytes:
    """Devuelve el .xlsx listo para subir a Power BI."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl", datetime_format="YYYY-MM-DD HH:MM",
                        date_format="YYYY-MM-DD") as xl:
        for nombre, df in _hojas().items():
            df = df.copy()
            for c in df.columns:                 # Excel no acepta fechas con zona horaria
                if isinstance(df[c].dtype, pd.DatetimeTZDtype):
                    df[c] = df[c].dt.tz_localize(None)
            df.to_excel(xl, sheet_name=nombre, index=False)
            hoja = xl.sheets[nombre]
            _sin_formulas(hoja)
            hoja.freeze_panes = "A2"
            for col in hoja.columns:
                ancho = max((len(str(c.value)) for c in col[:200] if c.value is not None), default=8)
                hoja.column_dimensions[col[0].column_letter].width = min(max(ancho + 2, 10), 50)
    return buf.getvalue()
