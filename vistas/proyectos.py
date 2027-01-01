"""Módulo 3 · Proyectos con barra de progreso, cronograma y muro de Post-its."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

import auth
import database as db
import graficas as g
from componentes import (COLOR_ESTADO_PROYECTO, acceso_denegado, badge, barra_progreso, dinero,
                         encabezado, esc, fila_metricas, html_, nombre_de, opciones_de, postit, tarjeta,
                         tarjeta_metrica)
from config import hoy
from esquema import CATEGORIAS_POSTIT, ESTADOS_CERRADOS, ESTADOS_PROYECTO, ROL_LIDER


def _tarjeta_proyecto(p: dict, lider: str) -> str:
    limite = db.a_fecha(p["fecha_limite"])
    if limite is not None and p["estado"] not in ESTADOS_CERRADOS:
        dias = (limite.date() - hoy()).days
        plazo = (f"Faltan {dias} días" if dias >= 0
                 else f"<span class='alerta'>Vencido hace {-dias} días</span>")
    else:
        plazo = p["estado"] if p["estado"] in ESTADOS_CERRADOS else "Sin fecha límite"
    return (f"<div class='proyecto'>"
            f"<div class='proyecto-cab'><div><div class='proyecto-id'>{esc(p['id'])}</div>"
            f"<b>{esc(p['nombre'])}</b></div>"
            f"{badge(p['estado'], COLOR_ESTADO_PROYECTO.get(p['estado'], 'gris'))}</div>"
            f"<div class='proyecto-desc'>{esc(p['descripcion'])}</div>"
            f"{barra_progreso(p['progreso'])}"
            f"<div class='proyecto-pie'><span>Líder: {esc(lider)}</span>"
            f"<span>{plazo}</span></div></div>")


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado("Proyectos", "Avance, fechas y notas de cada proyecto de SAIMEC.")

    proy = db.leer_df("Proyectos")
    usuarios = db.leer_df("Usuarios")
    activos_u = usuarios[usuarios["activo"].map(db.es_verdadero)]
    nombres = opciones_de(activos_u["usuario"], activos_u["nombre"])

    _resumen(proy, usuarios)

    if auth.puede("proyectos.crear"):
        _formulario_nuevo(u, nombres)

    # ---- Filtros ----------------------------------------------------------
    st.markdown("### Lista de proyectos")
    c1, c2, c3 = st.columns([2, 2, 1])
    texto = c1.text_input("Buscar", placeholder="nombre o descripción")
    estados = c2.multiselect("Estado", ESTADOS_PROYECTO,
                             default=[e for e in ESTADOS_PROYECTO if e not in ESTADOS_CERRADOS])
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

    # Aviso para el líder: quién pidió unirse a sus proyectos
    con_sol = [f"{r['nombre']} ({len([x for x in str(r.get('solicitudes', '')).split(',') if x.strip()])})"
               for r in proy.to_dict("records")
               if str(r.get("solicitudes", "")).strip() and auth.puede_editar_proyecto(r)]
    if con_sol:
        st.info("Hay personas que quieren unirse a: " + ", ".join(con_sol)
                + ". Abre el proyecto para aceptarlas o rechazarlas.")

    # ---- Detalle de un proyecto ---------------------------------------------
    st.divider()
    ids = list(proy["id"])
    if st.session_state.get("proyecto_sel") not in ids:
        st.session_state["proyecto_sel"] = ids[0]
    pid = st.session_state["proyecto_sel"]
    g.titulo("Abrir proyecto", "toca un proyecto para ver su detalle y su muro")
    por_fila = 4
    lista = proy.to_dict("records")
    for i in range(0, len(lista), por_fila):
        for col, r in zip(st.columns(por_fila), lista[i:i + por_fila]):
            abierto = r["id"] == pid
            with col.container(key=f"carpeta_{'abierta' if abierto else 'cerrada'}_proy_{r['id']}"):
                if st.button(f"**{r['nombre']}**  \n{r['id']} · {r['estado']} · {_pct(r)} %",
                             key=f"btn_proy_{r['id']}", width="stretch",
                             icon=":material/rocket_launch:"):
                    st.session_state["proyecto_sel"] = r["id"]
                    st.rerun()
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
                    + (f"**Presupuesto:** {dinero(float(p['presupuesto']))}  \n"
                       if auth.puede("finanzas.ver") else "")
                    + f"**Actualizado:** {p['actualizado'] or '—'}")
        if p["estado"] in ESTADOS_CERRADOS:
            st.caption(f"Proyecto {p['estado'].lower()}: se conserva como historial con su equipo.")
        _unirse(p, u, equipo)
        if auth.puede_editar_proyecto(p):
            _solicitudes(p, u, usuarios)
            _formulario_edicion(p, u, nombres, usuarios)

    with der:
        _muro_postits(p, u, usuarios)


def _resumen(proy: pd.DataFrame, usuarios: pd.DataFrame) -> None:
    activos = proy[~proy["estado"].isin(ESTADOS_CERRADOS)]
    limites = activos["fecha_limite"].map(db.a_fecha)
    vencidos = sum(1 for f in limites if pd.notna(f) and f.date() < hoy())
    fila_metricas([
        tarjeta_metrica("Proyectos", str(len(proy)), f"{len(activos)} activos", "azul"),
        tarjeta_metrica("Finalizados", str(int((proy["estado"] == "Finalizado").sum())),
                        f"{int((proy['estado'] == 'Cancelado').sum())} cancelados", "verde"),
        tarjeta_metrica("Vencidos", str(vencidos), "activos con fecha pasada",
                        "rojo" if vencidos else "verde"),
        (tarjeta_metrica("Presupuesto asignado", dinero(proy["presupuesto"].sum()),
                         "suma de todos los proyectos", "naranja")
         if auth.puede("finanzas.ver") else
         acceso_denegado("Presupuesto asignado", "Solo mesa directiva y Admin")),
    ])

    c1, c2 = st.columns([1.7, 1])
    with c1, tarjeta("cronograma"):
        g.titulo("Cronograma", "inicio → fecha límite")
        _cronograma(proy)
    with c2, tarjeta("por_lider"):
        g.titulo("Proyectos por líder")
        _por_lider(proy, usuarios)


def _cronograma(proy: pd.DataFrame) -> None:
    df = proy.assign(ini=proy["fecha_inicio"].map(db.a_fecha), fin=proy["fecha_limite"].map(db.a_fecha))
    df = df.dropna(subset=["ini", "fin"])
    df = df[df["fin"] >= df["ini"]]
    if df.empty:
        g.vacio("Agrega fecha de inicio y fecha límite a los proyectos para ver el cronograma.")
        return
    df = df.sort_values("ini")
    fig = px.timeline(df, x_start="ini", x_end="fin", y="nombre", color="estado",
                      color_discrete_map=g.COLOR_ESTADO_PROYECTO,
                      category_orders={"estado": ESTADOS_PROYECTO},
                      custom_data=["progreso", "fecha_inicio", "fecha_limite"])
    fig.update_traces(hovertemplate="<b>%{y}</b><br>%{customdata[1]} → %{customdata[2]}"
                                    "<br>Avance %{customdata[0]:.0f}%<extra></extra>")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.add_vline(x=hoy().isoformat(), line_width=2, line_dash="dot",
                  line_color=g.ROJO)
    g.mostrar(fig, alto=max(240, 44 * len(df) + 70))


def _por_lider(proy: pd.DataFrame, usuarios: pd.DataFrame) -> None:
    if proy.empty:
        g.vacio("Aún no hay proyectos.")
        return
    df = proy.assign(lider_nombre=proy["lider"].map(lambda x: nombre_de(usuarios, x) if x else "Sin líder"))
    tabla = df.groupby(["lider_nombre", "estado"]).size().reset_index(name="proyectos")
    fig = px.bar(tabla, x="proyectos", y="lider_nombre", color="estado", orientation="h",
                 color_discrete_map=g.COLOR_ESTADO_PROYECTO,
                 category_orders={"estado": ESTADOS_PROYECTO})
    fig.update_traces(hovertemplate="<b>%{y}</b><br>%{x} proyecto(s)<extra></extra>")
    fig.update_xaxes(dtick=1)
    fig.update_yaxes(showgrid=False)
    g.mostrar(fig, alto=max(240, 48 * tabla["lider_nombre"].nunique() + 80))


def _formulario_nuevo(u: dict, nombres: dict) -> None:
    with st.expander("Nuevo proyecto"):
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
                st.toast(f"Proyecto {pid} creado")
                st.rerun()


def _unirse(p: dict, u: dict, equipo: list[str]) -> None:
    """Botón para que un miembro pida entrar al equipo de un proyecto abierto."""
    if u["usuario"] in equipo or u["usuario"] == p["lider"] or p["estado"] in ESTADOS_CERRADOS:
        return
    pendientes = [x.strip() for x in str(p.get("solicitudes", "")).split(",") if x.strip()]
    if u["usuario"] in pendientes:
        st.info("Ya pediste unirte. El líder del proyecto tiene que aceptarte.")
        if st.button("Cancelar mi solicitud", key=f"cancelar_sol_{p['id']}"):
            db.cancelar_solicitud(p["id"], u["usuario"])
            st.rerun()
    elif st.button("Solicitar unirme", type="primary", key=f"unirme_{p['id']}"):
        db.solicitar_unirse(p["id"], u["usuario"])
        st.toast("Solicitud enviada al líder del proyecto")
        st.rerun()


def _solicitudes(p: dict, u: dict, usuarios: pd.DataFrame) -> None:
    """El líder (o el Admin) acepta o rechaza a quien pidió unirse."""
    pendientes = [x.strip() for x in str(p.get("solicitudes", "")).split(",") if x.strip()]
    if not pendientes:
        return
    with st.container(border=True):
        st.markdown(f"**Quieren unirse ({len(pendientes)})**")
        for quien in pendientes:
            c1, c2, c3 = st.columns([2.2, 1, 1])
            c1.write(nombre_de(usuarios, quien))
            if c2.button("Aceptar", key=f"sol_ok_{p['id']}_{quien}", type="primary"):
                db.resolver_solicitud(p["id"], quien, True, u["usuario"])
                st.rerun()
            if c3.button("Rechazar", key=f"sol_no_{p['id']}_{quien}"):
                db.resolver_solicitud(p["id"], quien, False, u["usuario"])
                st.rerun()


def _formulario_edicion(p: dict, u: dict, nombres: dict, usuarios: pd.DataFrame) -> None:
    # Quien ya está en el proyecto sigue en la lista aunque su cuenta esté inactiva
    actual = list(dict.fromkeys(x.strip() for x in p["equipo"].split(",") if x.strip()))
    inactivos = [x for x in dict.fromkeys(actual + [p["lider"]]) if x and x not in nombres]
    personas = nombres | {x: f"{t} (inactivo)" for x, t in opciones_de(
        inactivos, [nombre_de(usuarios, x) for x in inactivos]).items()}
    with st.expander("Actualizar avance o editar"):
        with st.form(f"editar_{p['id']}"):
            progreso = st.slider("Progreso (%)", 0, 100, int(p["progreso"]), step=5)
            estado = st.selectbox("Estado", ESTADOS_PROYECTO,
                                  index=ESTADOS_PROYECTO.index(p["estado"])
                                  if p["estado"] in ESTADOS_PROYECTO else 0)
            descripcion = st.text_area("Descripción", p["descripcion"], height=80)
            equipo = st.multiselect("Equipo", list(personas), default=actual,
                                    format_func=personas.get)
            limite_actual = db.a_fecha(p["fecha_limite"])
            limite = st.date_input("Fecha límite", value=limite_actual.date() if limite_actual else None,
                                   format="DD/MM/YYYY")
            # Lo que muestra el formulario al abrirse; al guardar solo se manda lo que cambió
            inicial = {"progreso": int(p["progreso"]), "descripcion": p["descripcion"],
                       "estado": p["estado"] if p["estado"] in ESTADOS_PROYECTO else ESTADOS_PROYECTO[0],
                       "equipo": actual, "fecha_limite": limite_actual.date() if limite_actual else None}
            final = {"progreso": progreso, "descripcion": descripcion, "estado": estado,
                     "equipo": equipo, "fecha_limite": limite}
            if auth.puede("proyectos.presupuesto"):
                inicial |= {"presupuesto": float(p["presupuesto"]), "lider": p["lider"]}
                final["presupuesto"] = st.number_input(
                    "Presupuesto ($)", min_value=0.0, value=float(p["presupuesto"]), step=500.0)
                lideres = ({} if p["lider"] else {"": "Sin líder"}) | personas
                final["lider"] = st.selectbox("Líder", list(lideres), format_func=lideres.get,
                                              index=list(lideres).index(p["lider"]))
            if st.form_submit_button("Actualizar", type="primary"):
                cambios = {k: v for k, v in final.items() if v != inicial[k]}
                if "equipo" in cambios:
                    cambios["equipo"] = ",".join(equipo)
                if "fecha_limite" in cambios:
                    cambios["fecha_limite"] = limite.isoformat() if limite else ""
                if cambios:
                    db.actualizar_proyecto(p["id"], cambios, u["usuario"])
                    st.toast("Proyecto actualizado")
                    st.rerun()
                st.info("No cambiaste nada, así que no hay nada que guardar.")

        if auth.puede("proyectos.eliminar"):
            confirmar = st.checkbox("Confirmo que quiero eliminar este proyecto", key=f"conf_{p['id']}")
            if st.button("Eliminar proyecto", disabled=not confirmar, key=f"del_{p['id']}"):
                db.eliminar_proyecto(p["id"], u["usuario"])
                st.session_state.pop("proyecto_sel", None)
                st.toast("Proyecto eliminado")
                st.rerun()


def _muro_postits(p: dict, u: dict, usuarios) -> None:
    st.markdown("### Muro de Post-its")
    with st.form(f"postit_{p['id']}", clear_on_submit=True):
        c1, c2 = st.columns([1, 3])
        categoria = c1.selectbox("Categoría", CATEGORIAS_POSTIT)
        contenido = c2.text_area("Nota rápida", max_chars=280, height=68,
                                 placeholder="Escribe una idea, avance, tarea o bloqueo…")
        if st.form_submit_button("Pegar Post-it"):
            if contenido.strip():
                db.crear_postit(p["id"], p["nombre"], u["usuario"], categoria, contenido.strip())
                st.toast("Post-it publicado" + (" y alerta enviada"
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
        st.info("Aún no hay notas en este proyecto.")
        return
    html_("<div class='muro'>" + "".join(
        postit(n, nombre_de(usuarios, n["autor"])) for n in notas.to_dict("records")) + "</div>")

    # Borrar: el autor borra las suyas; quien modera, cualquiera
    borrables = notas if auth.puede("postits.moderar") else notas[notas["autor"] == u["usuario"]]
    if not borrables.empty:
        with st.expander("Quitar un Post-it"):
            op = opciones_de(borrables["id"], borrables["categoria"] + " · "
                             + borrables["contenido"].str[:50])
            nid = st.selectbox("Post-it", list(op), format_func=op.get, key=f"sel_del_{p['id']}")
            if st.button("Quitar", key=f"btn_del_{p['id']}"):
                db.eliminar_postit(nid, u["usuario"])
                st.rerun()


def _pct(p: dict) -> int:
    try:
        return int(float(p.get("progreso") or 0))
    except (TypeError, ValueError):
        return 0
