"""Módulo 2 · Inicio: métricas clave, alertas y calendario de entregas/reuniones."""
from __future__ import annotations

import calendar
import datetime as dt

import pandas as pd
import streamlit as st

import auth
import database as db
from componentes import badge, dinero, esc, fila_metricas, html_, tarjeta_metrica
from config import hoy
from esquema import ESTADO_AGOTADO, ESTADO_PRESTADO, TIPOS_EVENTO

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
COLOR_EVENTO = {"Asamblea": "morado", "Reunión": "azul", "Competencia": "rojo",
                "Entrega": "naranja", "Taller": "verde", "Otro": "gris"}


def _eventos() -> pd.DataFrame:
    """Une el Calendario con las fechas límite de los proyectos no finalizados."""
    cal = db.leer_df("Calendario")
    proy = db.leer_df("Proyectos")
    proy = proy[(proy["estado"] != "Finalizado") & (proy["fecha_limite"] != "")]
    entregas = pd.DataFrame({
        "id": "", "fecha": proy["fecha_limite"], "hora": "",
        "titulo": "Entrega: " + proy["nombre"], "tipo": "Entrega",
        "lugar": "", "descripcion": "", "creado_por": "",
    })
    todo = pd.concat([cal, entregas], ignore_index=True)
    todo["dia"] = todo["fecha"].map(lambda v: (db.a_fecha(v) or pd.NaT))
    todo = todo.dropna(subset=["dia"])
    todo["dia"] = pd.to_datetime(todo["dia"]).dt.date
    return todo.sort_values(["dia", "hora"])


def _calendario_mes(eventos: pd.DataFrame, anio: int, mes: int) -> str:
    por_dia = eventos.groupby("dia")
    celdas = "".join(f"<div class='cal-cab'>{d}</div>" for d in DIAS)
    for semana in calendar.Calendar(firstweekday=0).monthdatescalendar(anio, mes):
        for dia in semana:
            clases = ["cal-dia"]
            if dia.month != mes:
                clases.append("cal-fuera")
            if dia == hoy():
                clases.append("cal-hoy")
            puntos = ""
            if dia in por_dia.groups:
                for _, ev in por_dia.get_group(dia).iterrows():
                    color = COLOR_EVENTO.get(ev["tipo"], "gris")
                    puntos += (f"<div class='cal-evento cal-{color}' title='{esc(ev['titulo'])}'>"
                               f"{esc(ev['titulo'][:18])}</div>")
            celdas += f"<div class='{' '.join(clases)}'><span>{dia.day}</span>{puntos}</div>"
    return f"<div class='calendario'>{celdas}</div>"


def mostrar() -> None:
    u = auth.usuario_actual()
    st.markdown(f"## 👋 Hola, {u['nombre'].split()[0]}")
    st.caption(f"Hoy es {hoy().strftime('%d/%m/%Y')} · Rol: {u['rol']}")

    proy = db.leer_df("Proyectos")
    gastos = db.leer_df("Gastos")
    inv = db.leer_df("Inventario")

    activos = proy[proy["estado"] != "Finalizado"]
    ingresos = gastos.loc[gastos["tipo"] == "Ingreso", "monto"].sum()
    egresos = gastos.loc[gastos["tipo"] == "Egreso", "monto"].sum()
    agotados = inv[inv["estado"] == ESTADO_AGOTADO]
    prestados = inv[inv["estado"] == ESTADO_PRESTADO]

    fila_metricas([
        tarjeta_metrica("🚀", "Proyectos activos", str(len(activos)),
                        f"{len(proy)} en total", "azul"),
        tarjeta_metrica("💰", "Presupuesto disponible", dinero(ingresos - egresos),
                        f"Ejecutado {dinero(egresos)}", "verde" if ingresos >= egresos else "rojo"),
        tarjeta_metrica("📦", "Inventario agotado", str(len(agotados)),
                        "ítems por reponer", "rojo" if len(agotados) else "verde"),
        tarjeta_metrica("🤝", "Préstamos activos", str(len(prestados)),
                        f"{len(inv)} ítems registrados", "naranja"),
    ])

    izq, der = st.columns([1.7, 1])

    eventos = _eventos()
    with izq:
        st.markdown("### 📅 Calendario de SAIMEC")
        c1, c2 = st.columns(2)
        mes = c1.selectbox("Mes", range(1, 13), index=hoy().month - 1,
                           format_func=lambda m: MESES[m - 1], key="cal_mes")
        anio = c2.number_input("Año", 2020, 2100, hoy().year, key="cal_anio")
        html_(_calendario_mes(eventos, int(anio), int(mes)))
        html_("<div class='leyenda'>" + "".join(
            badge(t, COLOR_EVENTO[t]) for t in TIPOS_EVENTO) + "</div>")

    with der:
        st.markdown("### ⏰ Próximas fechas")
        proximos = eventos[eventos["dia"] >= hoy()].head(8)
        if proximos.empty:
            st.info("No hay eventos próximos.")
        for _, ev in proximos.iterrows():
            faltan = (ev["dia"] - hoy()).days
            cuando = "Hoy" if faltan == 0 else ("Mañana" if faltan == 1 else f"En {faltan} días")
            hora = f" · {esc(ev['hora'])}" if ev["hora"] else ""
            lugar = f" · 📍 {esc(ev['lugar'])}" if ev["lugar"] else ""
            html_(f"<div class='evento evento-{COLOR_EVENTO.get(ev['tipo'], 'gris')}'>"
                  f"<div class='evento-fecha'>{ev['dia'].strftime('%d/%m')}<br>"
                  f"<small>{cuando}</small></div><div><b>{esc(ev['titulo'])}</b><br>"
                  f"<small>{esc(ev['tipo'])}{hora}{lugar}</small></div></div>")

        st.markdown("### ⚠️ Alertas")
        hay_alertas = False
        for _, it in agotados.iterrows():
            hay_alertas = True
            st.error(f"📦 **{it['nombre']}** ({it['id']}) está agotado o dañado.")
        for _, p in activos.iterrows():
            limite = db.a_fecha(p["fecha_limite"])
            if limite is None:
                continue
            dias = (limite.date() - hoy()).days
            if dias < 0:
                hay_alertas = True
                st.error(f"⏳ **{p['nombre']}** venció hace {-dias} días ({int(p['progreso'])}%).")
            elif dias <= 7:
                hay_alertas = True
                st.warning(f"⏳ **{p['nombre']}** vence en {dias} días ({int(p['progreso'])}%).")
        if not hay_alertas:
            st.success("Todo en orden. 🎉")

    if auth.puede("calendario.gestionar"):
        _gestionar_eventos(u["usuario"])


def _gestionar_eventos(usuario: str) -> None:
    with st.expander("➕ Agendar o eliminar eventos"):
        with st.form("nuevo_evento", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            titulo = c1.text_input("Título *")
            tipo = c2.selectbox("Tipo", TIPOS_EVENTO)
            lugar = c3.text_input("Lugar")
            c4, c5 = st.columns(2)
            fecha = c4.date_input("Fecha", value=hoy(), format="DD/MM/YYYY")
            hora = c5.time_input("Hora", value=dt.time(18, 0))
            descripcion = st.text_area("Descripción", height=70)
            if st.form_submit_button("Guardar evento", type="primary"):
                if not titulo.strip():
                    st.warning("El título es obligatorio.")
                else:
                    db.crear_evento({"fecha": fecha.isoformat(), "hora": hora.strftime("%H:%M"),
                                     "titulo": titulo.strip(), "tipo": tipo, "lugar": lugar,
                                     "descripcion": descripcion}, usuario)
                    st.toast("Evento agendado ✅")
                    st.rerun()

        cal = db.leer_df("Calendario")
        if not cal.empty:
            opciones = dict(zip(cal["id"], cal["fecha"] + " · " + cal["titulo"]))
            c1, c2 = st.columns([3, 1])
            eid = c1.selectbox("Evento a eliminar", list(opciones), format_func=opciones.get)
            c2.write("")
            if c2.button("🗑️ Eliminar", key="del_evento"):
                db.eliminar_evento(eid, usuario)
                st.toast("Evento eliminado")
                st.rerun()
