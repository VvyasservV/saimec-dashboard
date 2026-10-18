"""Módulo 6 · Control de gastos y finanzas con gráficos de presupuesto."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
from componentes import dinero, fila_metricas, tarjeta_metrica
from config import hoy
from esquema import CATEGORIAS_FINANZAS

AZUL, VERDE, ROJO, GRIS = "#3B82F6", "#10B981", "#EF4444", "#94A3B8"


def mostrar() -> None:
    u = auth.usuario_actual()
    st.markdown("## 💰 Finanzas")

    gastos = db.leer_df("Gastos")
    proy = db.leer_df("Proyectos")
    nombres_proy = dict(zip(proy["id"], proy["nombre"]))

    ingresos = gastos.loc[gastos["tipo"] == "Ingreso", "monto"].sum()
    egresos = gastos.loc[gastos["tipo"] == "Egreso", "monto"].sum()
    asignado = proy["presupuesto"].sum()
    fila_metricas([
        tarjeta_metrica("📥", "Ingresos", dinero(ingresos), "", "verde"),
        tarjeta_metrica("📤", "Egresos", dinero(egresos), "", "rojo"),
        tarjeta_metrica("🏦", "Saldo disponible", dinero(ingresos - egresos), "",
                        "azul" if ingresos >= egresos else "rojo"),
        tarjeta_metrica("🎯", "Presupuesto asignado", dinero(asignado),
                        "suma de todos los proyectos", "naranja"),
    ])

    _formulario(u, nombres_proy)

    if gastos.empty:
        st.info("Aún no hay movimientos registrados.")
        return

    st.markdown("### 📊 Presupuesto por proyecto")
    _grafico_presupuesto(gastos, proy)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Egresos por categoría")
        eg = gastos[gastos["tipo"] == "Egreso"].groupby("categoria", as_index=False)["monto"].sum()
        if not eg.empty:
            fig = px.pie(eg, names="categoria", values="monto", hole=0.55)
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=320)
            st.plotly_chart(fig, width="stretch")
    with c2:
        st.markdown("#### Saldo en el tiempo")
        mov = gastos.assign(fecha_dt=gastos["fecha"].map(db.a_fecha)).dropna(subset=["fecha_dt"])
        mov = mov.assign(fecha_dt=pd.to_datetime(mov["fecha_dt"]))
        mov = mov.assign(signo=mov["monto"].where(mov["tipo"] == "Ingreso", -mov["monto"]))
        mov = mov.sort_values("fecha_dt")
        mov["saldo"] = mov["signo"].cumsum()
        fig = px.area(mov, x="fecha_dt", y="saldo", labels={"fecha_dt": "", "saldo": "Saldo ($)"})
        fig.update_traces(line_color=AZUL)
        fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=320)
        st.plotly_chart(fig, width="stretch")

    st.markdown("### 🧾 Movimientos")
    _tabla(gastos, nombres_proy, u)


def _formulario(u: dict, nombres_proy: dict) -> None:
    tipos = ["Egreso"] + (["Ingreso"] if auth.puede("finanzas.registrar_ingreso") else [])
    with st.expander("➕ Registrar movimiento", expanded=False):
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
            comprobante = st.text_input("URL del ticket/comprobante en Drive",
                                        placeholder="https://drive.google.com/file/d/…/view")
            if st.form_submit_button("💾 Guardar", type="primary"):
                if monto <= 0 or not concepto.strip():
                    st.warning("Monto y concepto son obligatorios.")
                    return
                db.registrar_movimiento({
                    "fecha": fecha.isoformat(), "tipo": tipo, "concepto": concepto.strip(),
                    "monto": round(float(monto), 2), "categoria": categoria,
                    "proyecto_id": proyecto, "comprobante_url": comprobante.strip(),
                }, u["usuario"], nombres_proy.get(proyecto, ""))
                st.toast(f"{tipo} registrado ✅")
                st.rerun()


def _grafico_presupuesto(gastos: pd.DataFrame, proy: pd.DataFrame) -> None:
    ejecutado = (gastos[(gastos["tipo"] == "Egreso") & (gastos["proyecto_id"] != "")]
                 .groupby("proyecto_id")["monto"].sum())
    df = proy[["id", "nombre", "presupuesto"]].copy()
    df["ejecutado"] = df["id"].map(ejecutado).fillna(0)
    df["restante"] = (df["presupuesto"] - df["ejecutado"]).clip(lower=0)
    df["excedido"] = (df["ejecutado"] - df["presupuesto"]).clip(lower=0)
    df = df[(df["presupuesto"] > 0) | (df["ejecutado"] > 0)]
    if df.empty:
        st.info("Asigna presupuesto a los proyectos para ver esta gráfica.")
        return
    fig = go.Figure()
    fig.add_bar(y=df["nombre"], x=df["ejecutado"] - df["excedido"], name="Ejecutado",
                orientation="h", marker_color=AZUL)
    fig.add_bar(y=df["nombre"], x=df["restante"], name="Restante",
                orientation="h", marker_color=GRIS)
    fig.add_bar(y=df["nombre"], x=df["excedido"], name="Excedido",
                orientation="h", marker_color=ROJO)
    fig.update_layout(barmode="stack", height=90 + 45 * len(df),
                      margin=dict(t=10, b=10, l=10, r=10), xaxis_title="$",
                      legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")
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
    st.dataframe(
        vista.sort_values("fecha", ascending=False)[
            ["fecha", "tipo", "concepto", "monto", "categoria", "proyecto",
             "comprobante_url", "registrado_por", "id"]],
        hide_index=True, width="stretch",
        column_config={
            "fecha": "Fecha", "tipo": "Tipo", "concepto": "Concepto",
            "monto": st.column_config.NumberColumn("Monto", format="$%.2f"),
            "categoria": "Categoría", "proyecto": "Proyecto",
            "comprobante_url": st.column_config.LinkColumn("Comprobante", display_text="🧾 Ver"),
            "registrado_por": "Registró", "id": "ID",
        })

    if auth.puede("finanzas.eliminar"):
        with st.expander("🗑️ Eliminar un movimiento"):
            op = dict(zip(gastos["id"], gastos["fecha"] + " · " + gastos["concepto"]
                          + " · " + gastos["monto"].map(dinero)))
            mid = st.selectbox("Movimiento", list(op), format_func=op.get)
            if st.button("Eliminar movimiento"):
                db.eliminar_movimiento(mid, u["usuario"])
                st.rerun()
