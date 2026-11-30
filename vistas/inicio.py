"""Módulo 2 · Inicio: métricas clave, gráficas de resumen, alertas y calendario."""
from __future__ import annotations

import calendar
import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
import graficas as g
from componentes import (acceso_denegado, badge, dinero, encabezado, esc, fila_metricas, html_,
                         nombre_de, punto, tarjeta, tarjeta_metrica)
from config import hoy
from vistas import avisos as avisos_vista
from esquema import ESTADO_AGOTADO, ESTADO_PRESTADO, ESTADOS_INVENTARIO, ESTADOS_PROYECTO, TIPOS_EVENTO
from esquema import ESTADOS_CERRADOS

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
COLOR_EVENTO = {"Asamblea": "morado", "Reunión": "azul", "Competencia": "rojo",
                "Entrega": "naranja", "Taller": "verde", "Otro": "gris"}


def _eventos() -> pd.DataFrame:
    """Une el Calendario con las fechas límite de los proyectos no finalizados."""
    cal = db.leer_df("Calendario")
    proy = db.leer_df("Proyectos")
    proy = proy[(~proy["estado"].isin(ESTADOS_CERRADOS)) & (proy["fecha_limite"] != "")]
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


def _tip_evento(ev: dict) -> str:
    """Ventana con toda la info del evento (aparece al pasar el cursor o tocar el día)."""
    color = COLOR_EVENTO.get(ev["tipo"], "gris")
    datos = [str(ev.get("tipo", "") or "")]
    if str(ev.get("hora", "") or "").strip():
        datos.append(str(ev["hora"]))
    if str(ev.get("lugar", "") or "").strip():
        datos.append(str(ev["lugar"]))
    desc = str(ev.get("descripcion", "") or "").strip()
    return (f"<div class='cal-tip-ev'><div class='cal-tip-titulo'><i class='cal-{color}'></i>"
            f"{esc(ev['titulo'])}</div>"
            f"<div class='cal-tip-datos'>{esc(' · '.join(d for d in datos if d))}</div>"
            + (f"<div class='cal-tip-desc'>{esc(desc).replace(chr(10), '<br>')}</div>" if desc else "")
            + "</div>")


def _calendario_mes(eventos: pd.DataFrame, anio: int, mes: int) -> str:
    por_dia = eventos.groupby("dia")
    celdas = "".join(f"<div class='cal-cab'>{d}</div>" for d in DIAS)
    for semana_i, semana in enumerate(calendar.Calendar(firstweekday=0).monthdatescalendar(anio, mes)):
        for dia in semana:
            clases = ["cal-dia"]
            if dia.month != mes:
                clases.append("cal-fuera")
            if dia == hoy():
                clases.append("cal-hoy")
            puntos = tip = extra = ""
            if dia in por_dia.groups:
                evs = por_dia.get_group(dia).to_dict("records")
                for ev in evs:
                    color = COLOR_EVENTO.get(ev["tipo"], "gris")
                    puntos += (f"<div class='cal-evento cal-{color}'>"
                               f"{esc(ev['titulo'][:18])}</div>")
                clases.append("cal-con-evento")
                lado = ("cal-tip-der" if dia.weekday() <= 1 else
                        "cal-tip-izq" if dia.weekday() >= 5 else "")
                abajo = " cal-tip-abajo" if semana_i <= 1 else ""
                tip = (f"<div class='cal-tip {lado}{abajo}'>"
                       f"<div class='cal-tip-fecha'>{dia.day} de {MESES[dia.month - 1].lower()}</div>"
                       + "".join(_tip_evento(ev) for ev in evs) + "</div>")
                extra = " tabindex='0'"
            celdas += (f"<div class='{' '.join(clases)}'{extra}><span>{dia.day}</span>"
                       f"{puntos}{tip}</div>")
    return f"<div class='calendario'>{celdas}</div>"


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado(f"Hola, {u['nombre'].split()[0]}",
               "Resumen general de avisos, proyectos, inventario y agenda de SAIMEC.",
               f"{hoy().day} de {MESES[hoy().month - 1].lower()} de {hoy().year}", con_logo=True)

    proy = db.leer_df("Proyectos")
    gastos = db.leer_df("Gastos")
    inv = db.leer_df("Inventario")

    activos = proy[~proy["estado"].isin(ESTADOS_CERRADOS)]
    ingresos = gastos.loc[gastos["tipo"] == "Ingreso", "monto"].sum()
    egresos = gastos.loc[gastos["tipo"] == "Egreso", "monto"].sum()
    agotados = inv[inv["estado"] == ESTADO_AGOTADO]
    prestados = inv[inv["estado"] == ESTADO_PRESTADO]
    avance = activos["progreso"].mean() if not activos.empty else 0

    ve_finanzas = auth.puede("finanzas.ver")
    avisos = avisos_vista.ordenar(avisos_vista.visibles(db.leer_df("Avisos"), u, proy))
    if ve_finanzas:
        tarjeta_central = tarjeta_metrica("Saldo disponible", dinero(ingresos - egresos),
                                          f"Ingresos {dinero(ingresos)} · egresos {dinero(egresos)}",
                                          "verde" if ingresos >= egresos else "rojo")
    else:
        tarjeta_central = acceso_denegado("Saldo disponible", "Solo mesa directiva y Admin")

    if not avisos.empty:
        usuarios = db.leer_df("Usuarios")
        html_("<div class='muro-avisos'>" + "".join(
            avisos_vista.tarjeta_aviso(a, nombre_de(usuarios, a["autor"]),
                                       dict(zip(proy["id"], proy["nombre"])).get(a["proyecto_id"], ""))
            for a in avisos.head(2).to_dict("records")) + "</div>")
        st.caption("Ve todos en **Avisos**.")

    fila_metricas([
        tarjeta_metrica("Proyectos activos", str(len(activos)),
                        f"{len(proy)} en total · avance promedio {avance:.0f}%", "azul"),
        tarjeta_central,
        tarjeta_metrica("Préstamos activos", str(len(prestados)),
                        f"{len(inv)} ítems en inventario", "naranja"),
        tarjeta_metrica("Material agotado", str(len(agotados)), "ítems por reponer",
                        "rojo" if len(agotados) else "verde"),
    ])

    # ---- Fila 1 de gráficas -------------------------------------------------
    c1, c2 = st.columns([1, 1.6])
    with c1, tarjeta("estado_proyectos"):
        g.titulo("Proyectos por estado", f"{len(proy)} proyectos")
        _dona_proyectos(proy)
    with c2, tarjeta("avance_proyectos"):
        g.titulo("Avance de proyectos activos", "% completado")
        _barras_avance(activos)

    # ---- Fila 2 de gráficas -------------------------------------------------
    c1, c2 = st.columns([1.6, 1])
    with c1, tarjeta("flujo_mensual"):
        if ve_finanzas:
            g.titulo("Ingresos y egresos", "últimos 6 meses")
            _flujo_mensual(gastos)
        else:
            g.titulo("Ingresos y egresos", "últimos 6 meses")
            html_(acceso_denegado("Finanzas de SAIMEC", "Las finanzas solo las ve la mesa directiva "
                                  "aprobada y el Admin. Si eres de la mesa directiva, pídelo en "
                                  "Mi perfil.", grande=True))
    with c2, tarjeta("estado_inventario"):
        g.titulo("Inventario por estado", f"{len(inv)} ítems")
        _dona_inventario(inv)

    # ---- Agenda y alertas ---------------------------------------------------
    eventos = _eventos()
    izq, der = st.columns([1.6, 1])
    with izq, tarjeta("calendario"):
        g.titulo("Calendario")
        c1, c2 = st.columns(2)
        mes = c1.selectbox("Mes", range(1, 13), index=hoy().month - 1,
                           format_func=lambda m: MESES[m - 1], key="cal_mes")
        anio = c2.number_input("Año", 2020, 2100, hoy().year, key="cal_anio")
        html_(_calendario_mes(eventos, int(anio), int(mes)))
        html_("<div class='leyenda'>" + "".join(
            badge(t, COLOR_EVENTO[t]) for t in TIPOS_EVENTO) + "</div>")

    with der:
        with tarjeta("proximas"):
            g.titulo("Próximas fechas")
            _proximas(eventos)
        with tarjeta("alertas"):
            g.titulo("Alertas")
            _alertas(agotados, activos)

    if auth.puede("calendario.gestionar"):
        gestionar_eventos(u["usuario"])


# ---------------------------------------------------------------------------
# Gráficas
# ---------------------------------------------------------------------------
def _dona_proyectos(proy: pd.DataFrame) -> None:
    if proy.empty:
        g.vacio("Aún no hay proyectos. Crea el primero en el apartado Proyectos.")
        return
    conteo = proy["estado"].value_counts().reindex(ESTADOS_PROYECTO, fill_value=0)
    conteo = conteo[conteo > 0]
    g.dona(conteo.index, conteo.values, g.COLOR_ESTADO_PROYECTO, centro=str(len(proy)),
           sub="proyectos", alto=260)


def _barras_avance(activos: pd.DataFrame) -> None:
    if activos.empty:
        g.vacio("Cuando haya proyectos activos verás aquí su porcentaje de avance.")
        return
    df = activos.sort_values("progreso").tail(10)
    fig = go.Figure(go.Bar(
        y=df["nombre"], x=df["progreso"], orientation="h",
        marker=dict(color=[g.COLOR_ESTADO_PROYECTO.get(e, g.ROJO) for e in df["estado"]]),
        text=[f"{int(v)}%" for v in df["progreso"]], textposition="outside",
        customdata=df["estado"],
        hovertemplate="<b>%{y}</b><br>%{x:.0f}% · %{customdata}<extra></extra>"))
    fig.update_xaxes(range=[0, 112], showticklabels=False)
    fig.update_yaxes(showgrid=False)
    g.mostrar(fig, alto=max(220, 46 * len(df) + 40), leyenda=False)


def _flujo_mensual(gastos: pd.DataFrame) -> None:
    if gastos.empty:
        g.vacio("Registra ingresos y egresos en Finanzas para ver el flujo mensual.")
        return
    d = g.por_mes(gastos, "fecha")
    meses = g.ejes_meses()
    tabla = (d.pivot_table(index="mes", columns="tipo", values="monto", aggfunc="sum")
             .reindex(meses, fill_value=0).fillna(0))
    x = [g.etiqueta_mes(m) for m in meses]
    fig = go.Figure()
    fig.add_bar(x=x, y=tabla.get("Ingreso", pd.Series(0, index=meses)), name="Ingresos",
                marker=dict(color=g.NEGRO),
                hovertemplate="Ingresos: $%{y:,.2f}<extra></extra>")
    fig.add_bar(x=x, y=tabla.get("Egreso", pd.Series(0, index=meses)), name="Egresos",
                marker=dict(color=g.ROJO),
                hovertemplate="Egresos: $%{y:,.2f}<extra></extra>")
    fig.update_layout(barmode="group", bargroupgap=0.12)
    fig.update_yaxes(tickprefix="$", separatethousands=True)
    g.mostrar(fig, alto=280)


def _dona_inventario(inv: pd.DataFrame) -> None:
    if inv.empty:
        g.vacio("Da de alta material en Inventario para ver su estado.")
        return
    conteo = inv["estado"].value_counts().reindex(ESTADOS_INVENTARIO, fill_value=0)
    conteo = conteo[conteo > 0]
    g.dona(conteo.index, conteo.values, g.COLOR_ESTADO_INV, centro=str(len(inv)),
           sub="ítems", alto=280)


# ---------------------------------------------------------------------------
# Listas
# ---------------------------------------------------------------------------
def _proximas(eventos: pd.DataFrame) -> None:
    proximos = eventos[eventos["dia"] >= hoy()].head(6)
    if proximos.empty:
        g.vacio("No hay eventos próximos.", alto=120)
        return
    filas = ""
    for _, ev in proximos.iterrows():
        faltan = (ev["dia"] - hoy()).days
        cuando = "Hoy" if faltan == 0 else ("Mañana" if faltan == 1 else f"En {faltan} días")
        detalles = " · ".join(x for x in [esc(ev["tipo"]), esc(ev["hora"]), esc(ev["lugar"]), cuando] if x)
        filas += (f"<div class='evento evento-{COLOR_EVENTO.get(ev['tipo'], 'gris')}'>"
                  f"<div class='evento-fecha'>{ev['dia'].day}"
                  f"<small>{MESES[ev['dia'].month - 1][:3]}</small></div>"
                  f"<div><b>{esc(ev['titulo'])}</b><br><small>{detalles}</small></div></div>")
    html_(filas)


def _alertas(agotados: pd.DataFrame, activos: pd.DataFrame) -> None:
    filas = []
    for _, it in agotados.iterrows():
        filas.append(("rojo", f"{esc(it['nombre'])} está agotado o dañado", esc(it["id"])))
    for _, p in activos.iterrows():
        limite = db.a_fecha(p["fecha_limite"])
        if limite is None:
            continue
        dias = (limite.date() - hoy()).days
        if dias < 0:
            filas.append(("rojo", f"{esc(p['nombre'])} venció hace {-dias} días",
                          f"Avance {int(p['progreso'])}%"))
        elif dias <= 7:
            filas.append(("amarillo", f"{esc(p['nombre'])} vence en {dias} días",
                          f"Avance {int(p['progreso'])}%"))
    if not filas:
        html_(f"<div class='todo-ok'>{punto('verde')} Todo en orden, no hay pendientes urgentes.</div>")
        return
    html_("".join(f"<div class='alerta-item'>{punto(c)}<div>{t}<small>{d}</small></div></div>"
                  for c, t, d in filas))


def gestionar_eventos(usuario: str, titulo: str = "Agendar o eliminar eventos",
                       abierto: bool = False) -> None:
    """Formulario para agendar eventos (también se usa en Fotos de eventos)."""
    with st.expander(titulo, expanded=abierto):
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
                    st.toast("Evento agendado")
                    st.rerun()

        cal = db.leer_df("Calendario")
        if not cal.empty:
            opciones = dict(zip(cal["id"], cal["fecha"] + " · " + cal["titulo"]))
            c1, c2 = st.columns([3, 1])
            eid = c1.selectbox("Evento a eliminar", list(opciones), format_func=opciones.get)
            c2.write("")
            if c2.button("Eliminar", key="del_evento"):
                db.eliminar_evento(eid, usuario)
                st.toast("Evento eliminado")
                st.rerun()
