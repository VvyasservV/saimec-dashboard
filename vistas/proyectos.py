"""Módulo 3 · Proyectos con barra de progreso + muro de Post-its."""
from __future__ import annotations

import streamlit as st

import auth
import database as db
from componentes import (COLOR_ESTADO_PROYECTO, badge, barra_progreso, dinero, esc,
                         html_, nombre_de, postit)
from config import hoy
from esquema import CATEGORIAS_POSTIT, ESTADOS_PROYECTO, ROL_ADMIN, ROL_LIDER


def _tarjeta_proyecto(p: dict, lider: str) -> str:
    limite = db.a_fecha(p["fecha_limite"])
    if limite is not None and p["estado"] != "Finalizado":
        dias = (limite.date() - hoy()).days
        plazo = f"⏳ {dias} días" if dias >= 0 else f"⚠️ vencido hace {-dias} días"
    else:
        plazo = "🏁 Cerrado" if p["estado"] == "Finalizado" else "Sin fecha"
    return (f"<div class='proyecto'>"
            f"<div class='proyecto-cab'><b>{esc(p['nombre'])}</b>"
            f"{badge(p['estado'], COLOR_ESTADO_PROYECTO.get(p['estado'], 'gris'))}</div>"
            f"<div class='proyecto-desc'>{esc(p['descripcion'])}</div>"
            f"{barra_progreso(p['progreso'])}"
            f"<div class='proyecto-pie'><span>👤 {esc(lider)}</span>"
            f"<span>📅 {esc(p['fecha_limite'])}</span><span>{plazo}</span></div></div>")


def mostrar() -> None:
    u = auth.usuario_actual()
    st.markdown("## 🚀 Proyectos")

    proy = db.leer_df("Proyectos")
    usuarios = db.leer_df("Usuarios")
    activos_u = usuarios[usuarios["activo"].map(db.es_verdadero)]
    nombres = dict(zip(activos_u["usuario"], activos_u["nombre"]))

    if auth.puede("proyectos.crear"):
        _formulario_nuevo(u, nombres)

    # ---- Filtros ----------------------------------------------------------
    c1, c2, c3 = st.columns([2, 2, 1])
    texto = c1.text_input("🔎 Buscar", placeholder="nombre o descripción")
    estados = c2.multiselect("Estado", ESTADOS_PROYECTO,
                             default=[e for e in ESTADOS_PROYECTO if e != "Finalizado"])
    solo_mios = c3.toggle("Solo los míos")

    vista = proy.copy()
    if texto:
        t = texto.lower()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False)
                      | vista["descripcion"].str.lower().str.contains(t, regex=False)]
    if estados:
        vista = vista[vista["estado"].isin(estados)]
    if solo_mios:
        vista = vista[(vista["lider"] == u["usuario"])
                      | vista["equipo"].str.split(",").map(
                          lambda e: u["usuario"] in [x.strip() for x in e])]

    if vista.empty:
        st.info("No hay proyectos con esos filtros.")
    else:
        html_("<div class='grid-proyectos'>" + "".join(
            _tarjeta_proyecto(p, nombre_de(usuarios, p["lider"]))
            for p in vista.to_dict("records")) + "</div>")

    if proy.empty:
        return

    # ---- Detalle de un proyecto ---------------------------------------------
    st.divider()
    opciones = dict(zip(proy["id"], proy["id"] + " · " + proy["nombre"]))
    ids = list(opciones)
    previo = st.session_state.get("proyecto_sel")
    pid = st.selectbox("📂 Abrir proyecto", ids, format_func=opciones.get,
                       index=ids.index(previo) if previo in ids else 0)
    st.session_state["proyecto_sel"] = pid
    p = proy[proy["id"] == pid].iloc[0].to_dict()

    izq, der = st.columns([1, 2])
    with izq:
        st.markdown(f"### {p['nombre']}")
        html_(badge(p["estado"], COLOR_ESTADO_PROYECTO.get(p["estado"], "gris"))
              + barra_progreso(p["progreso"]))
        st.write(p["descripcion"] or "_Sin descripción_")
        equipo = [x.strip() for x in p["equipo"].split(",") if x.strip()]
        st.markdown(f"**Líder:** {nombre_de(usuarios, p['lider'])}  \n"
                    f"**Equipo:** {', '.join(nombre_de(usuarios, x) for x in equipo) or '—'}  \n"
                    f"**Inicio:** {p['fecha_inicio'] or '—'} · **Límite:** {p['fecha_limite'] or '—'}  \n"
                    f"**Presupuesto:** {dinero(float(p['presupuesto']))}  \n"
                    f"**Actualizado:** {p['actualizado'] or '—'}")
        if auth.puede_editar_proyecto(p):
            _formulario_edicion(p, u, nombres)

    with der:
        _muro_postits(p, u, usuarios)


def _formulario_nuevo(u: dict, nombres: dict) -> None:
    with st.expander("➕ Nuevo proyecto"):
        with st.form("nuevo_proyecto", clear_on_submit=True):
            nombre = st.text_input("Nombre del proyecto *")
            descripcion = st.text_area("Descripción", height=80)
            c1, c2, c3 = st.columns(3)
            estado = c1.selectbox("Estado", ESTADOS_PROYECTO)
            inicio = c2.date_input("Fecha de inicio", value=hoy(), format="DD/MM/YYYY")
            limite = c3.date_input("Fecha límite", value=None, format="DD/MM/YYYY")
            lideres = list(nombres)
            if u["rol"] == ROL_LIDER:  # un Líder crea proyectos a su nombre
                lideres = [u["usuario"]]
            c4, c5 = st.columns(2)
            lider = c4.selectbox("Líder", lideres, format_func=lambda x: nombres.get(x, x),
                                 index=lideres.index(u["usuario"]) if u["usuario"] in lideres else 0)
            equipo = c5.multiselect("Equipo", list(nombres), format_func=lambda x: nombres.get(x, x))
            presupuesto = 0.0
            if auth.puede("proyectos.presupuesto"):
                presupuesto = st.number_input("Presupuesto asignado ($)", min_value=0.0, step=500.0)
            if st.form_submit_button("Guardar proyecto", type="primary"):
                if not nombre.strip():
                    st.warning("El nombre es obligatorio.")
                    return
                pid = db.crear_proyecto({
                    "nombre": nombre.strip(), "descripcion": descripcion, "estado": estado,
                    "progreso": 0, "lider": lider, "equipo": ",".join(equipo),
                    "fecha_inicio": inicio.isoformat() if inicio else "",
                    "fecha_limite": limite.isoformat() if limite else "",
                    "presupuesto": presupuesto,
                }, u["usuario"])
                st.session_state["proyecto_sel"] = pid
                st.toast(f"Proyecto {pid} creado ✅")
                st.rerun()


def _formulario_edicion(p: dict, u: dict, nombres: dict) -> None:
    with st.expander("✏️ Actualizar avance / editar"):
        with st.form(f"editar_{p['id']}"):
            progreso = st.slider("Progreso (%)", 0, 100, int(p["progreso"]), step=5)
            estado = st.selectbox("Estado", ESTADOS_PROYECTO,
                                  index=ESTADOS_PROYECTO.index(p["estado"])
                                  if p["estado"] in ESTADOS_PROYECTO else 0)
            descripcion = st.text_area("Descripción", p["descripcion"], height=80)
            actual = [x.strip() for x in p["equipo"].split(",") if x.strip() in nombres]
            equipo = st.multiselect("Equipo", list(nombres), default=actual,
                                    format_func=lambda x: nombres.get(x, x))
            limite_actual = db.a_fecha(p["fecha_limite"])
            limite = st.date_input("Fecha límite", value=limite_actual.date() if limite_actual else None,
                                   format="DD/MM/YYYY")
            cambios_admin = {}
            if auth.puede("proyectos.presupuesto"):
                cambios_admin["presupuesto"] = st.number_input(
                    "Presupuesto ($)", min_value=0.0, value=float(p["presupuesto"]), step=500.0)
                lideres = list(nombres)
                cambios_admin["lider"] = st.selectbox(
                    "Líder", lideres, format_func=lambda x: nombres.get(x, x),
                    index=lideres.index(p["lider"]) if p["lider"] in lideres else 0)
            if st.form_submit_button("Actualizar", type="primary"):
                db.actualizar_proyecto(p["id"], {
                    "progreso": progreso, "estado": estado, "descripcion": descripcion,
                    "equipo": ",".join(equipo),
                    "fecha_limite": limite.isoformat() if limite else "",
                    **cambios_admin,
                }, u["usuario"])
                st.toast("Proyecto actualizado ✅")
                st.rerun()

        if auth.puede("proyectos.eliminar"):
            confirmar = st.checkbox("Confirmo que quiero eliminar este proyecto", key=f"conf_{p['id']}")
            if st.button("🗑️ Eliminar proyecto", disabled=not confirmar, key=f"del_{p['id']}"):
                db.eliminar_proyecto(p["id"], u["usuario"])
                st.session_state.pop("proyecto_sel", None)
                st.toast("Proyecto eliminado")
                st.rerun()


def _muro_postits(p: dict, u: dict, usuarios) -> None:
    st.markdown("### 🗒️ Muro de Post-its")
    with st.form(f"postit_{p['id']}", clear_on_submit=True):
        c1, c2 = st.columns([1, 3])
        categoria = c1.selectbox("Categoría", CATEGORIAS_POSTIT)
        contenido = c2.text_area("Nota rápida", max_chars=280, height=68,
                                 placeholder="Escribe una idea, avance, tarea o bloqueo…")
        if st.form_submit_button("📌 Pegar Post-it"):
            if contenido.strip():
                db.crear_postit(p["id"], p["nombre"], u["usuario"], categoria, contenido.strip())
                st.toast("Post-it publicado" + (" y alerta enviada 🚨"
                                                 if categoria == "Urgente/Bloqueo" else ""))
                st.rerun()
            else:
                st.warning("La nota está vacía.")

    notas = db.leer_df("Post_its")
    notas = notas[notas["proyecto_id"] == p["id"]].sort_values("fecha", ascending=False)
    filtro = st.pills("Filtrar", CATEGORIAS_POSTIT, selection_mode="multi", key=f"f_{p['id']}")
    if filtro:
        notas = notas[notas["categoria"].isin(filtro)]
    if notas.empty:
        st.info("Aún no hay notas. ¡Sé el primero en pegar una!")
        return
    html_("<div class='muro'>" + "".join(
        postit(n, nombre_de(usuarios, n["autor"])) for n in notas.to_dict("records")) + "</div>")

    # Borrar: el autor borra las suyas; el Admin cualquiera
    borrables = notas if u["rol"] == ROL_ADMIN else notas[notas["autor"] == u["usuario"]]
    if not borrables.empty:
        with st.expander("🧹 Quitar un Post-it"):
            op = dict(zip(borrables["id"], borrables["categoria"] + " · "
                          + borrables["contenido"].str[:50]))
            nid = st.selectbox("Post-it", list(op), format_func=op.get, key=f"sel_del_{p['id']}")
            if st.button("Quitar", key=f"btn_del_{p['id']}"):
                db.eliminar_postit(nid, u["usuario"])
                st.rerun()
