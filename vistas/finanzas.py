"""Módulo 6 · Control de gastos y finanzas con gráficos de presupuesto."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
import drive
import subidas
import graficas as g
from componentes import (acceso_denegado, dinero, drive_url_directa, encabezado, fila_metricas,
                         html_, tarjeta, tarjeta_metrica)
from config import hoy
from esquema import CATEGORIAS_FINANZAS


def mostrar() -> None:
    u = auth.usuario_actual()
    gastos = db.leer_df("Gastos")
    proy = db.leer_df("Proyectos")
    nombres_proy = dict(zip(proy["id"], proy["nombre"]))

    if not auth.puede("finanzas.ver"):
        _vista_restringida(u, gastos, nombres_proy)
        return
    encabezado("Finanzas", "Ingresos, egresos y presupuesto ejecutado por proyecto.")

    ingresos = gastos.loc[gastos["tipo"] == "Ingreso", "monto"].sum()
    egresos = gastos.loc[gastos["tipo"] == "Egreso", "monto"].sum()
    asignado = proy["presupuesto"].sum()
    fila_metricas([
        tarjeta_metrica("Ingresos", dinero(ingresos),
                        f"{int((gastos['tipo'] == 'Ingreso').sum())} movimientos", "verde"),
        tarjeta_metrica("Egresos", dinero(egresos),
                        f"{int((gastos['tipo'] == 'Egreso').sum())} movimientos", "rojo"),
        tarjeta_metrica("Saldo disponible", dinero(ingresos - egresos), "ingresos menos egresos",
                        "azul" if ingresos >= egresos else "rojo"),
        tarjeta_metrica("Presupuesto asignado", dinero(asignado),
                        "suma de todos los proyectos", "naranja"),
    ])

    _formulario(u, nombres_proy)

    c1, c2 = st.columns([1.6, 1])
    with c1, tarjeta("fin_mensual"):
        g.titulo("Ingresos y egresos por mes", "últimos 12 meses")
        _mensual(gastos)
    with c2, tarjeta("fin_categorias"):
        g.titulo("Egresos por categoría")
        _categorias(gastos)

    c1, c2 = st.columns([1, 1])
    with c1, tarjeta("fin_presupuesto"):
        g.titulo("Presupuesto por proyecto", "ejecutado vs. restante")
        _grafico_presupuesto(gastos, proy)
    with c2, tarjeta("fin_saldo"):
        g.titulo("Saldo acumulado")
        _saldo(gastos)

    st.markdown("### Movimientos")
    if gastos.empty:
        g.vacio("Aún no hay movimientos registrados.", alto=120)
        return
    _tabla(gastos, nombres_proy, u)


def _vista_restringida(u: dict, gastos: pd.DataFrame, nombres_proy: dict) -> None:
    """Para quien no es Admin ni mesa directiva aprobada: puede reportar lo que gastó
    y ver SOLO sus propios movimientos; nunca saldos ni movimientos de otros."""
    encabezado("Mis gastos", "Reporta lo que gastaste para la asociación. Los saldos y los "
                             "movimientos de todos solo los ve la mesa directiva.")
    html_(acceso_denegado("Saldos y movimientos de todos", "Solo los ve la mesa directiva "
                          "aprobada y el Admin. Aquí puedes reportar y ver tus propios gastos.",
                          grande=True))
    if str(u.get("directiva", "")) == "Solicitada":
        st.info("Tu solicitud de mesa directiva está pendiente. Cuando un Admin la apruebe "
                "verás aquí las finanzas completas.")
    mios = gastos[gastos["registrado_por"] == u["usuario"]]
    fila_metricas([
        tarjeta_metrica("Gastos reportados", dinero(mios.loc[mios["tipo"] == "Egreso", "monto"].sum()),
                        f"{len(mios)} movimiento(s) tuyos", "rojo"),
    ])
    _formulario(u, nombres_proy)
    with tarjeta("fin_mios"):
        g.titulo("Lo que he reportado por mes", "últimos 6 meses")
        if mios.empty:
            g.vacio("Aún no has reportado gastos.")
        else:
            meses = g.ejes_meses(6)
            serie = (g.por_mes(mios, "fecha", 6).groupby("mes")["monto"].sum()
                     .reindex(meses, fill_value=0))
            fig = go.Figure(go.Bar(x=[g.etiqueta_mes(m) for m in meses], y=serie,
                                   marker_color=g.ROJO,
                                   hovertemplate="$%{y:,.2f}<extra></extra>"))
            fig.update_yaxes(tickprefix="$", separatethousands=True)
            g.mostrar(fig, alto=260, leyenda=False)
    if not mios.empty:
        vista = mios.assign(proyecto=mios["proyecto_id"].map(nombres_proy).fillna("General"),
                            comprobante_url=mios["comprobante_url"].map(drive_url_directa))
        st.dataframe(vista.sort_values("fecha", ascending=False)[
            ["fecha", "concepto", "monto", "categoria", "proyecto", "comprobante_url"]],
            hide_index=True, width="stretch",
            column_config={"fecha": "Fecha", "concepto": "Concepto",
                           "monto": st.column_config.NumberColumn("Monto", format="$%.2f"),
                           "categoria": "Categoría", "proyecto": "Proyecto",
                           "comprobante_url": st.column_config.ImageColumn("Comprobante")})


def _formulario(u: dict, nombres_proy: dict) -> None:
    tipos = ["Egreso"] + (["Ingreso"] if auth.puede("finanzas.registrar_ingreso") else [])
    with st.expander("Registrar movimiento", expanded=False):
        with st.form("movimiento", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            tipo = c1.selectbox("Tipo", tipos)
            monto = c2.number_input("Monto ($) *", min_value=0.0, step=50.0, format="%.2f")
            fecha = c3.date_input("Fecha", value=hoy(), format="DD/MM/YYYY")
            concepto = st.text_input("Concepto *", placeholder="ej. Compra de sensores")
            c4, c5 = st.columns(2)
            categoria = c4.selectbox("Categoría", CATEGORIAS_FINANZAS)
            opciones = {"": "General (sin proyecto)"} | nombres_proy
            proyecto = c5.selectbox("Proyecto asociado", list(opciones), format_func=opciones.get)
            campo = subidas.campo_foto("Foto del ticket o comprobante (desde tu celular o "
                                       "computadora)", "", "comprobante")
            if st.form_submit_button("Guardar", type="primary"):
                if monto <= 0 or not concepto.strip():
                    st.warning("Monto y concepto son obligatorios.")
                    return
                try:
                    comprobante = subidas.foto_final(campo, "", drive.CARPETA_COMPROBANTES)
                except subidas.ErrorSubida as e:
                    st.error(str(e))
                    return
                db.registrar_movimiento({
                    "fecha": fecha.isoformat(), "tipo": tipo, "concepto": concepto.strip(),
                    "monto": round(float(monto), 2), "categoria": categoria,
                    "proyecto_id": proyecto, "comprobante_url": comprobante.strip(),
                }, u["usuario"], nombres_proy.get(proyecto, ""))
                st.toast(f"{tipo} registrado")
                st.rerun()


def _mensual(gastos: pd.DataFrame) -> None:
    if gastos.empty:
        g.vacio("Cuando registres movimientos verás aquí el flujo de cada mes.")
        return
    meses = g.ejes_meses(12)
    d = g.por_mes(gastos, "fecha", 12)
    tabla = (d.pivot_table(index="mes", columns="tipo", values="monto", aggfunc="sum")
             .reindex(meses, fill_value=0).fillna(0))
    ing = tabla.get("Ingreso", pd.Series(0.0, index=meses))
    egr = tabla.get("Egreso", pd.Series(0.0, index=meses))
    x = [g.etiqueta_mes(m) for m in meses]
    fig = go.Figure()
    fig.add_bar(x=x, y=ing, name="Ingresos", marker=dict(color=g.NEGRO),
                hovertemplate="Ingresos: $%{y:,.2f}<extra></extra>")
    fig.add_bar(x=x, y=egr, name="Egresos", marker=dict(color=g.ROJO),
                hovertemplate="Egresos: $%{y:,.2f}<extra></extra>")
    fig.add_scatter(x=x, y=ing - egr, name="Balance del mes", mode="lines+markers",
                    line=dict(color=g.GRIS, width=3, dash="dash"), marker=dict(size=8, symbol="diamond"),
                    hovertemplate="Balance: $%{y:,.2f}<extra></extra>")
    fig.update_layout(barmode="group", bargroupgap=0.12)
    fig.update_yaxes(tickprefix="$", separatethousands=True)
    g.mostrar(fig, alto=320)


def _categorias(gastos: pd.DataFrame) -> None:
    eg = (gastos[gastos["tipo"] == "Egreso"].groupby("categoria")["monto"].sum()
          .sort_values(ascending=False))
    if eg.empty:
        g.vacio("Sin egresos registrados.")
        return
    g.dona(eg.index, eg.values, centro=dinero(eg.sum()).split(".")[0], sub="egresos", alto=320)


def _saldo(gastos: pd.DataFrame) -> None:
    mov = gastos.assign(fecha_dt=gastos["fecha"].map(db.a_fecha)).dropna(subset=["fecha_dt"])
    if mov.empty:
        g.vacio("Sin movimientos con fecha.")
        return
    mov = mov.assign(fecha_dt=pd.to_datetime(mov["fecha_dt"]))
    mov = mov.assign(signo=mov["monto"].where(mov["tipo"] == "Ingreso", -mov["monto"]))
    mov = mov.sort_values("fecha_dt")
    mov["saldo"] = mov["signo"].cumsum()
    fig = go.Figure(go.Scatter(
        x=mov["fecha_dt"], y=mov["saldo"], mode="lines", line=dict(color=g.ROJO, width=2.5, shape="hv"),
        fill="tozeroy", fillcolor="rgba(201,151,28,.18)",
        hovertemplate="%{x|%d/%m/%Y}<br>Saldo: $%{y:,.2f}<extra></extra>"))
    fig.update_yaxes(tickprefix="$", separatethousands=True)
    g.mostrar(fig, alto=300, leyenda=False)


def _grafico_presupuesto(gastos: pd.DataFrame, proy: pd.DataFrame) -> None:
    ejecutado = (gastos[(gastos["tipo"] == "Egreso") & (gastos["proyecto_id"] != "")]
                 .groupby("proyecto_id")["monto"].sum())
    df = proy[["id", "nombre", "presupuesto"]].copy()
    df["ejecutado"] = df["id"].map(ejecutado).fillna(0)
    df["restante"] = (df["presupuesto"] - df["ejecutado"]).clip(lower=0)
    df["excedido"] = (df["ejecutado"] - df["presupuesto"]).clip(lower=0)
    df = df[(df["presupuesto"] > 0) | (df["ejecutado"] > 0)]
    if df.empty:
        g.vacio("Asigna presupuesto a los proyectos para ver esta gráfica.")
        return
    fig = go.Figure()
    fig.add_bar(y=df["nombre"], x=df["ejecutado"] - df["excedido"], name="Ejecutado",
                orientation="h", marker_color=g.NEGRO,
                hovertemplate="Ejecutado: $%{x:,.2f}<extra></extra>")
    fig.add_bar(y=df["nombre"], x=df["restante"], name="Restante",
                orientation="h", marker_color=g.GRIS_CLARO,
                hovertemplate="Restante: $%{x:,.2f}<extra></extra>")
    fig.add_bar(y=df["nombre"], x=df["excedido"], name="Excedido",
                orientation="h", marker_color=g.ROJO,
                hovertemplate="Excedido: $%{x:,.2f}<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_xaxes(tickprefix="$", separatethousands=True)
    fig.update_yaxes(showgrid=False)
    g.mostrar(fig, alto=max(260, 90 + 45 * len(df)))
    sobre = df[df["excedido"] > 0]
    for _, p in sobre.iterrows():
        st.error(f"**{p['nombre']}** excedió su presupuesto por {dinero(p['excedido'])}.")


def _tabla(gastos: pd.DataFrame, nombres_proy: dict, u: dict) -> None:
    c1, c2 = st.columns(2)
    tipo = c1.segmented_control("Tipo", ["Todos", "Ingreso", "Egreso"], default="Todos")
    proyecto = c2.selectbox("Proyecto", ["Todos", "General"] + list(nombres_proy.values()))
    vista = gastos.copy()
    vista["proyecto"] = vista["proyecto_id"].map(nombres_proy).fillna("")
    vista.loc[vista["proyecto_id"] == "", "proyecto"] = "General"
    if tipo and tipo != "Todos":
        vista = vista[vista["tipo"] == tipo]
    if proyecto != "Todos":
        vista = vista[vista["proyecto"] == proyecto]
    vista = vista.assign(comprobante_url=vista["comprobante_url"].map(drive_url_directa))
    st.dataframe(
        vista.sort_values("fecha", ascending=False)[
            ["fecha", "tipo", "concepto", "monto", "categoria", "proyecto",
             "comprobante_url", "registrado_por", "id"]],
        hide_index=True, width="stretch",
        column_config={
            "fecha": "Fecha", "tipo": "Tipo", "concepto": "Concepto",
            "monto": st.column_config.NumberColumn("Monto", format="$%.2f"),
            "categoria": "Categoría", "proyecto": "Proyecto",
            "comprobante_url": st.column_config.ImageColumn("Comprobante"),
            "registrado_por": "Registró", "id": "ID",
        })

    if auth.puede("finanzas.eliminar"):
        with st.expander("Eliminar un movimiento"):
            op = dict(zip(gastos["id"], gastos["fecha"] + " · " + gastos["concepto"]
                          + " · " + gastos["monto"].map(dinero)))
            mid = st.selectbox("Movimiento", list(op), format_func=op.get)
            if st.button("Eliminar movimiento"):
                db.eliminar_movimiento(mid, u["usuario"])
                st.rerun()
