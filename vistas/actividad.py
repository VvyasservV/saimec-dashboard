"""Módulo 7 · Bitácora automática, registro manual de trabajo y semáforo de participación."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import auth
import database as db
from componentes import avatar, esc, fila_metricas, html_, tarjeta_metrica
from config import ahora, hoy

# Umbrales del semáforo (días desde la última actividad)
DIAS_ACTIVO = 7
DIAS_REGULAR = 15


def clasificar(dias: float | None) -> tuple[str, str, str]:
    """Devuelve (emoji, etiqueta, clase CSS)."""
    if dias is None:
        return "⚪", "Sin actividad", "gris"
    if dias <= DIAS_ACTIVO:
        return "🟢", "Activo", "verde"
    if dias <= DIAS_REGULAR:
        return "🟡", "Regular", "amarillo"
    return "🔴", "Inactivo", "rojo"


def calcular_semaforo() -> pd.DataFrame:
    usuarios = db.leer_df("Usuarios")
    usuarios = usuarios[usuarios["activo"].map(db.es_verdadero)]
    act = db.leer_df("Actividad")
    act = act.assign(ts=pd.to_datetime(act["fecha_hora"].map(db.a_fecha), errors="coerce"))
    ultima = act.groupby("usuario")["ts"].max()
    hace_30 = pd.Timestamp(ahora()) - pd.Timedelta(days=30)
    horas_30 = act[act["ts"] >= hace_30].groupby("usuario")["horas"].sum()

    filas = []
    for m in usuarios.to_dict("records"):
        ts = ultima.get(m["usuario"])
        dias = None if ts is None or pd.isna(ts) else max(0, (pd.Timestamp(ahora()) - ts).days)
        emoji, etiqueta, clase = clasificar(dias)
        filas.append({**m, "ultima": ts, "dias": dias, "emoji": emoji, "estado": etiqueta,
                      "clase": clase, "horas_30": float(horas_30.get(m["usuario"], 0))})
    df = pd.DataFrame(filas)
    if not df.empty:
        df = df.sort_values("dias", ascending=False, na_position="first")
    return df


def mostrar() -> None:
    u = auth.usuario_actual()
    ver_todos = auth.puede("actividad.ver_todos")
    st.markdown("## 🚦 Actividad y participación")

    tabs = st.tabs(["🚦 Semáforo", "📝 Registrar trabajo", "📜 Bitácora"])
    with tabs[0]:
        _semaforo(u, ver_todos)
    with tabs[1]:
        _registro_manual(u)
    with tabs[2]:
        _bitacora(u, ver_todos)


def _semaforo(u: dict, ver_todos: bool) -> None:
    sem = calcular_semaforo()
    if sem.empty:
        st.info("No hay miembros activos.")
        return
    if not ver_todos:  # un Miembro solo ve su propio estado
        sem = sem[sem["usuario"] == u["usuario"]]

    conteo = sem["estado"].value_counts()
    fila_metricas([
        tarjeta_metrica("🟢", "Activos", str(conteo.get("Activo", 0)), f"≤ {DIAS_ACTIVO} días", "verde"),
        tarjeta_metrica("🟡", "Regulares", str(conteo.get("Regular", 0)),
                        f"{DIAS_ACTIVO}–{DIAS_REGULAR} días", "amarillo"),
        tarjeta_metrica("🔴", "Inactivos", str(conteo.get("Inactivo", 0) + conteo.get("Sin actividad", 0)),
                        f"+{DIAS_REGULAR} días", "rojo"),
    ])

    tarjetas = ""
    for m in sem.to_dict("records"):
        if m["dias"] is None or pd.isna(m["dias"]):
            cuando = "Nunca ha registrado actividad"
        elif m["dias"] == 0:
            cuando = "Activo hoy"
        else:
            cuando = f"Hace {int(m['dias'])} días"
        tarjetas += (f"<div class='semaforo semaforo-{m['clase']}'>"
                     f"{avatar(m['foto_url'], m['nombre'], 'avatar avatar-chico')}"
                     f"<div class='semaforo-info'><b>{esc(m['nombre'])}</b>"
                     f"<small>{esc(m['rol_saimec'] or m['rol'])}</small>"
                     f"<small>{cuando} · {m['horas_30']:.1f} h (30 días)</small></div>"
                     f"<div class='semaforo-luz'>{m['emoji']}</div></div>")
    html_(f"<div class='grid-semaforo'>{tarjetas}</div>")
    st.caption("🟢 actividad en los últimos 7 días · 🟡 entre 7 y 15 días · 🔴 más de 15 días.")


def _registro_manual(u: dict) -> None:
    st.caption("Registra trabajo hecho fuera de la plataforma (horas en laboratorio, "
               "reuniones, diseño, etc.). Cuenta para el semáforo.")
    proy = db.leer_df("Proyectos")
    with st.form("trabajo_manual", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 1, 1])
        opciones = ["General"] + proy["nombre"].tolist()
        proyecto = c1.selectbox("Proyecto", opciones)
        horas = c2.number_input("Horas", min_value=0.0, max_value=24.0, value=1.0, step=0.5)
        fecha = c3.date_input("Fecha", value=hoy(), max_value=hoy(), format="DD/MM/YYYY")
        descripcion = st.text_area("¿Qué hiciste? *", height=80)
        if st.form_submit_button("💾 Guardar registro", type="primary"):
            if not descripcion.strip():
                st.warning("Describe brevemente la tarea.")
                return
            extra = f" (realizado el {fecha.isoformat()})" if fecha != hoy() else ""
            db.registrar_actividad(u["usuario"], "Trabajo manual",
                                   f"[{proyecto}] {descripcion.strip()}{extra}",
                                   horas=float(horas), tipo="Manual")
            st.toast("Trabajo registrado ✅")
            st.rerun()


def _bitacora(u: dict, ver_todos: bool) -> None:
    act = db.leer_df("Actividad")
    if not ver_todos:
        act = act[act["usuario"] == u["usuario"]]
    c1, c2, c3 = st.columns(3)
    usuarios = sorted(act["usuario"].unique())
    quien = c1.multiselect("Usuario", usuarios) if ver_todos else []
    modulos = c2.multiselect("Módulo", sorted(act["modulo"].unique()))
    texto = c3.text_input("Buscar en descripción")
    if quien:
        act = act[act["usuario"].isin(quien)]
    if modulos:
        act = act[act["modulo"].isin(modulos)]
    if texto:
        act = act[act["descripcion"].str.contains(texto, case=False, regex=False)]
    st.dataframe(act.sort_values("fecha_hora", ascending=False), hide_index=True, width="stretch",
                 column_config={"fecha_hora": "Fecha/Hora", "usuario": "Usuario",
                                "modulo": "Módulo", "descripcion": "Descripción de la acción",
                                "horas": st.column_config.NumberColumn("Horas", format="%.1f"),
                                "tipo": "Tipo"})
    st.download_button("⬇️ Exportar CSV", act.to_csv(index=False).encode("utf-8-sig"),
                       file_name="actividad_saimec.csv", mime="text/csv")
