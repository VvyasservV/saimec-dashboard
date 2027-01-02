"""Módulo 7 · Bitácora automática, registro manual de trabajo y semáforo de participación."""
from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

import auth
import database as db
import drive
import subidas
import plotly.express as px
import plotly.graph_objects as go

import graficas as g
from vistas import archivos
from componentes import (avatar, encabezado, esc, fila_metricas, html_, opciones_de, punto, tarjeta,
                         tarjeta_metrica)
from config import ahora, hoy

log = logging.getLogger(__name__)

# Umbrales del semáforo (días desde la última actividad)
DIAS_ACTIVO = 7
DIAS_REGULAR = 15


def clasificar(dias: float | None) -> tuple[str, str, str]:
    """Devuelve (color, etiqueta, clase CSS)."""
    if dias is None:
        return "gris", "Sin actividad", "gris"
    if dias <= DIAS_ACTIVO:
        return "verde", "Activo", "verde"
    if dias <= DIAS_REGULAR:
        return "amarillo", "Regular", "amarillo"
    return "rojo", "Inactivo", "rojo"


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
    encabezado("Actividad y participación",
               "Quién está activo, cuántas horas se trabajan y la bitácora de cambios.")

    tabs = st.tabs(["Semáforo", "Estadísticas", "Registrar trabajo", "Evidencias", "Bitácora"])
    with tabs[0]:
        _semaforo(u, ver_todos)
    with tabs[1]:
        _estadisticas(u, ver_todos)
    with tabs[2]:
        _registro_manual(u)
    with tabs[3]:
        archivos.galeria_evidencias()
    with tabs[4]:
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
        tarjeta_metrica("Activos", str(conteo.get("Activo", 0)), f"≤ {DIAS_ACTIVO} días", "verde"),
        tarjeta_metrica("Regulares", str(conteo.get("Regular", 0)),
                        f"{DIAS_ACTIVO}–{DIAS_REGULAR} días", "amarillo"),
        tarjeta_metrica("Inactivos", str(conteo.get("Inactivo", 0) + conteo.get("Sin actividad", 0)),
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
        tarjetas += (f"<div class='semaforo'>"
                     f"{avatar(m['foto_url'], m['nombre'], 'avatar avatar-chico')}"
                     f"<div class='semaforo-info'><b>{esc(m['nombre'])}</b>"
                     f"<small>{esc(m['rol_saimec'] or m['rol'])}</small>"
                     f"<small>{cuando} · {m['horas_30']:.1f} h en 30 días</small></div>"
                     f"<div class='semaforo-estado'>{punto(m['clase'])}{esc(m['estado'])}</div></div>")
    html_(f"<div class='grid-semaforo'>{tarjetas}</div>")
    st.caption("Activo: actividad en los últimos 7 días · Regular: entre 7 y 15 días · "
               "Inactivo: más de 15 días.")


def _estadisticas(u: dict, ver_todos: bool) -> None:
    act = db.leer_df("Actividad")
    if not ver_todos:
        act = act[act["usuario"] == u["usuario"]]
    act = act.assign(ts=pd.to_datetime(act["fecha_hora"].map(db.a_fecha), errors="coerce"))
    act = act.dropna(subset=["ts"])
    usuarios = db.leer_df("Usuarios")
    nombres = dict(zip(usuarios["usuario"], usuarios["nombre"]))

    hace_30 = pd.Timestamp(ahora()) - pd.Timedelta(days=30)
    ult = act[act["ts"] >= hace_30]
    fila_metricas([
        tarjeta_metrica("Acciones (30 días)", str(len(ult)), "registros en la bitácora", "azul"),
        tarjeta_metrica("Horas registradas", f"{ult['horas'].sum():.1f}", "trabajo manual en 30 días",
                        "verde"),
        tarjeta_metrica("Personas activas", str(ult["usuario"].nunique()), "con al menos una acción",
                        "naranja"),
    ])

    c1, c2 = st.columns([1.6, 1])
    with c1, tarjeta("act_semanas"):
        g.titulo("Actividad por semana", "últimas 12 semanas")
        if act.empty:
            g.vacio("Todavía no hay actividad registrada.")
        else:
            inicio = (pd.Timestamp(hoy()) - pd.Timedelta(weeks=11)).to_period("W").start_time
            semanas = pd.date_range(inicio, periods=12, freq="7D")
            sem = act.assign(semana=act["ts"].dt.to_period("W").dt.start_time)
            acciones = sem.groupby("semana").size().reindex(semanas, fill_value=0)
            horas = sem.groupby("semana")["horas"].sum().reindex(semanas, fill_value=0)
            x = [s.strftime("%d/%m") for s in semanas]
            fig = go.Figure()
            fig.add_bar(x=x, y=acciones.values, name="Acciones",
                        marker=dict(color=g.ROJO),
                        hovertemplate="Semana del %{x}: %{y} acciones<extra></extra>")
            fig.add_scatter(x=x, y=horas.values, name="Horas", yaxis="y2", mode="lines+markers",
                            line=dict(color=g.NEGRO, width=3),
                            hovertemplate="Semana del %{x}: %{y:.1f} h<extra></extra>")
            fig.update_layout(yaxis=dict(rangemode="tozero"),
                              yaxis2=dict(overlaying="y", side="right", showgrid=False, rangemode="tozero",
                                          tickfont=dict(size=11)))
            g.mostrar(fig, alto=300)
    with c2, tarjeta("act_modulos"):
        g.titulo("Acciones por apartado", "30 días")
        if ult.empty:
            g.vacio("Sin acciones en los últimos 30 días.")
        else:
            m = ult["modulo"].value_counts()
            g.dona(m.index, m.values, centro=str(int(m.sum())), sub="acciones", alto=300)

    if ver_todos:
        with tarjeta("act_personas"):
            g.titulo("Participación por persona", "30 días")
            if ult.empty:
                g.vacio("Sin actividad en los últimos 30 días.")
            else:
                p = (ult.groupby("usuario").agg(acciones=("usuario", "size"), horas=("horas", "sum"))
                     .reset_index())
                p["nombre"] = p["usuario"].map(lambda x: nombres.get(x, x))
                p = p.sort_values("acciones")
                fig = px.bar(p, x="acciones", y="nombre", orientation="h", custom_data=["horas"])
                fig.update_traces(marker=dict(color=g.ROJO),
                                  hovertemplate="<b>%{y}</b><br>%{x} acciones · "
                                                "%{customdata[0]:.1f} h<extra></extra>")
                fig.update_yaxes(showgrid=False)
                g.mostrar(fig, alto=max(220, 40 * len(p) + 60), leyenda=False)


def _registro_manual(u: dict) -> None:
    st.caption("Registra trabajo hecho fuera de la plataforma (horas en laboratorio, "
               "reuniones, diseño, etc.) y sube su evidencia. Cuenta para el semáforo.")
    proy = db.leer_df("Proyectos")
    eventos = db.leer_df("Calendario").sort_values("fecha", ascending=False)
    con_drive = drive.configurado()
    # El formulario se limpia solo cuando el trabajo ya se guardó: cada guardado estrena llaves
    n_form = st.session_state.setdefault("trabajo_form", 0)
    with st.form(f"trabajo_manual_{n_form}"):
        c1, c2, c3 = st.columns([2, 1, 1])
        op_p = {"": "General"} | opciones_de(proy["id"], proy["nombre"])
        pid = c1.selectbox("Proyecto", list(op_p), format_func=op_p.get, key=f"trab_proyecto_{n_form}")
        horas = c2.number_input("Horas", min_value=0.0, max_value=24.0, value=1.0, step=0.5,
                                key=f"trab_horas_{n_form}")
        fecha = c3.date_input("Fecha", value=hoy(), max_value=hoy(), format="DD/MM/YYYY",
                              key=f"trab_fecha_{n_form}")
        descripcion = st.text_area("¿Qué hiciste? *", height=80, key=f"trab_texto_{n_form}")
        st.markdown("**Evidencia** (fotos o documentos de lo que hiciste)")
        c1, c2 = st.columns([1, 2])
        op_e = {"": "Sin evento"} | opciones_de(eventos["id"], eventos["fecha"] + " · " + eventos["titulo"])
        eid = c1.selectbox("Evento (opcional)", list(op_e), format_func=op_e.get,
                           key=f"trab_evento_{n_form}")
        tipos = archivos.TIPOS_IMAGEN + (archivos.TIPOS_DOCUMENTO if con_drive else [])
        subidos = c2.file_uploader(
            ("Archivos" if con_drive else "Fotos") + " desde tu celular o computadora "
            f"(opcional, máx. {drive.MAX_MB} MB cada uno)",
            type=tipos, accept_multiple_files=True, key=f"trab_archivos_{n_form}")
        enlace = "" if con_drive else c2.text_input(
            "o pega un enlace de Google Drive (opcional)",
            placeholder="https://drive.google.com/file/d/…/view", key=f"trab_enlace_{n_form}")
        guardar = st.form_submit_button("Guardar registro", type="primary")
    if not guardar:
        return
    if not descripcion.strip():
        st.warning("Describe brevemente la tarea.")
        return
    enlace = enlace.strip()
    if enlace and not enlace.startswith("http"):
        st.warning("Pega el enlace completo de la evidencia (empieza con https://).")
        return
    texto = descripcion.strip()
    # Si la evidencia ya se guardó y falló lo demás, al reintentar no se sube otra vez
    evidencia = (n_form, pid, eid, enlace, tuple(f.file_id for f in subidos or []))
    previa, n = st.session_state.get("trabajo_evidencia", (None, 0))
    try:
        if previa != evidencia:
            with st.spinner("Guardando evidencia…"):
                n = archivos.guardar_evidencia(
                    texto[:120], f"Trabajo del {fecha.strftime('%d/%m/%Y')}", pid, eid,
                    subidos or [], enlace, u["usuario"])
            st.session_state["trabajo_evidencia"] = (evidencia, n)
    except (drive.ErrorDrive, subidas.ErrorSubida) as e:
        st.error(str(e))
        return
    extra = f" (realizado el {fecha.isoformat()})" if fecha != hoy() else ""
    evid = f" · {n} evidencia(s)" if n else ""
    try:
        db.registrar_trabajo(u["usuario"], f"[{op_p[pid]}] {texto}{extra}{evid}", float(horas))
    except Exception as e:  # noqa: BLE001
        log.error("No se pudo registrar el trabajo: %s", e)
        st.error("No se pudo guardar tu trabajo. Lo que escribiste sigue en el formulario: espera "
                 "unos segundos y presiona **Guardar registro** otra vez.")
        return
    st.session_state["trabajo_form"] = n_form + 1
    st.session_state.pop("trabajo_evidencia", None)
    st.toast("Trabajo registrado" + (" con evidencia" if n else ""))
    st.rerun()


def _bitacora(u: dict, ver_todos: bool) -> None:
    act = db.leer_df("Actividad")
    if not ver_todos:
        act = act[act["usuario"] == u["usuario"]]
    if not auth.puede("finanzas.ver"):      # los registros viejos llevan monto y concepto
        act = act[(act["modulo"] != "Finanzas") | (act["usuario"] == u["usuario"])]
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
    act = act.drop(columns="id")            # solo sirve para no repetir registros al guardar
    st.dataframe(act.sort_values("fecha_hora", ascending=False), hide_index=True, width="stretch",
                 column_config={"fecha_hora": "Fecha/Hora", "usuario": "Usuario",
                                "modulo": "Módulo", "descripcion": "Descripción de la acción",
                                "horas": st.column_config.NumberColumn("Horas", format="%.1f"),
                                "tipo": "Tipo"})
    st.download_button("Exportar CSV", act.to_csv(index=False).encode("utf-8-sig"),
                       file_name="actividad_saimec.csv", mime="text/csv")
