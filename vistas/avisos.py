"""Muro de avisos: comunicados de la asociación, con aviso automático a Discord."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
import graficas as g
import notificaciones as notif
from esquema import ESTADOS_CERRADOS, ROL_ADMIN
from componentes import encabezado, esc, html_, nombre_de, opciones_de, tarjeta

MENSAJE_RECORDATORIO = ("Recuerden subir al dashboard las evidencias de lo que trabajaron "
                        "(fotos, documentos o avances) en Actividad > Registrar trabajo, y las fotos "
                        "de los eventos en Fotos de eventos.")


def integrantes(p: dict) -> set[str]:
    """Líder y equipo de un proyecto."""
    return {x.strip() for x in str(p.get("equipo", "")).split(",") if x.strip()} | \
        {str(p.get("lider", "")).strip()}


def visibles(avisos: pd.DataFrame, u: dict, proyectos: pd.DataFrame) -> pd.DataFrame:
    """Los avisos generales los ve todo el mundo. Los de un proyecto solo su líder, su
    equipo, quien lo publicó y el Admin."""
    if avisos.empty or u.get("rol") == ROL_ADMIN:
        return avisos
    mios = {p["id"] for p in proyectos.to_dict("records") if u["usuario"] in integrantes(p)}
    pid = avisos["proyecto_id"].astype(str).str.strip()
    return avisos[(pid == "") | pid.isin(mios) | (avisos["autor"] == u["usuario"])]


def tarjeta_aviso(a: dict, autor: str, proyecto: str = "") -> str:
    importante = db.es_verdadero(a.get("importante", ""))
    clase = "aviso aviso-importante" if importante else "aviso"
    etiqueta = "<div class='aviso-etiqueta'>Importante</div>" if importante else ""
    if proyecto:
        etiqueta += f"<div class='aviso-etiqueta aviso-proyecto'>Solo equipo · {esc(proyecto)}</div>"
    contenido = esc(a.get("contenido", "")).replace("\n", "<br>")
    return (f"<div class='{clase}'>{etiqueta}<div class='aviso-titulo'>{esc(a.get('titulo', ''))}</div>"
            f"<div class='aviso-texto'>{contenido}</div>"
            f"<div class='aviso-pie'>{esc(autor)} · {esc(a.get('fecha', ''))}</div></div>")


def ordenar(avisos: pd.DataFrame) -> pd.DataFrame:
    """Importantes primero; dentro de cada grupo, lo más reciente arriba."""
    if avisos.empty:
        return avisos
    return (avisos.assign(_imp=avisos["importante"].map(db.es_verdadero))
            .sort_values(["_imp", "fecha"], ascending=[False, False]).drop(columns="_imp"))


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado("Muro de avisos", "Comunicados de la mesa directiva y los líderes. "
                                 "Cada aviso nuevo también se manda al Discord.")
    proyectos = db.leer_df("Proyectos")
    avisos = ordenar(visibles(db.leer_df("Avisos"), u, proyectos))
    usuarios = db.leer_df("Usuarios")
    nombres_p = dict(zip(proyectos["id"], proyectos["nombre"]))

    if auth.puede("avisos.publicar"):
        _publicar(u, proyectos)
    if auth.puede("discord.recordatorio"):
        _recordatorio(u)

    c1, c2 = st.columns([1.7, 1])
    with c1:
        if avisos.empty:
            g.vacio("Todavía no hay avisos publicados.", alto=160)
        else:
            html_("<div class='muro-avisos'>" + "".join(
                tarjeta_aviso(a, nombre_de(usuarios, a["autor"]), nombres_p.get(a["proyecto_id"], ""))
                for a in avisos.to_dict("records"))
                + "</div>")
    with c2, tarjeta("avisos_mes"):
        g.titulo("Avisos por mes", "últimos 6 meses")
        _grafica(avisos)

    if not avisos.empty:
        _eliminar(avisos, u)


def destinos(u: dict, proyectos: pd.DataFrame) -> dict[str, str]:
    """A quién puede mandar un aviso: a todos o a un proyecto. El Líder solo a los
    proyectos que lidera; el Admin y la mesa directiva, a cualquiera que no haya terminado."""
    abiertos = proyectos[~proyectos["estado"].isin(ESTADOS_CERRADOS)] if not proyectos.empty else proyectos
    if u.get("rol") != ROL_ADMIN and not auth.es_directiva(u):
        abiertos = abiertos[abiertos["lider"] == u["usuario"]]
    return {"": "Todos (aviso general)"} | opciones_de(
        abiertos["id"], "Solo el equipo de " + abiertos["nombre"])


def _publicar(u: dict, proyectos: pd.DataFrame) -> None:
    with st.expander("Publicar aviso"):
        with st.form("nuevo_aviso", clear_on_submit=True):
            op = destinos(u, proyectos)
            destino = st.selectbox("¿Para quién?", list(op), format_func=op.get,
                                   help="Un aviso para un proyecto solo lo ven su líder y su "
                                        "equipo, y no se manda al Discord general.")
            titulo = st.text_input("Título *", max_chars=120)
            contenido = st.text_area("Mensaje *", height=110, max_chars=1500)
            c1, c2 = st.columns(2)
            importante = c1.toggle("Importante (se fija arriba)")
            a_discord = c2.toggle("Mandar también a Discord", value=True)
            if st.form_submit_button("Publicar", type="primary"):
                if not titulo.strip() or not contenido.strip():
                    st.warning("Escribe el título y el mensaje.")
                    return
                enviado = db.publicar_aviso(titulo.strip(), contenido.strip(), importante,
                                            u["usuario"], u.get("nombre", ""), a_discord, destino)
                if enviado is False:
                    st.session_state["aviso_sin_discord"] = True
                st.toast("Aviso publicado y enviado a Discord" if enviado else "Aviso publicado")
                st.rerun()
    if st.session_state.pop("aviso_sin_discord", False):
        st.warning("El aviso se publicó, pero no llegó a Discord. Revisa que el webhook esté en "
                   "los Secrets ([notificaciones] discord_webhook_url).")


def _recordatorio(u: dict) -> None:
    with st.expander("Mandar recordatorio a Discord"):
        with st.form("recordatorio", clear_on_submit=False):
            titulo = st.text_input("Título", notif.TITULO_RECORDATORIO, max_chars=120)
            texto = st.text_area("Mensaje", MENSAJE_RECORDATORIO, height=90)
            if st.form_submit_button("Enviar recordatorio"):
                if notif.recordatorio_evidencias(texto.strip() or MENSAJE_RECORDATORIO,
                                                 u.get("nombre", u["usuario"]),
                                                 titulo.strip() or notif.TITULO_RECORDATORIO):
                    db.registrar_actividad(u["usuario"], "Avisos",
                                           f"Envió el recordatorio '{titulo.strip()}' a Discord")
                    st.success("Recordatorio enviado al Discord.")
                else:
                    st.error("No se pudo enviar. Revisa que el webhook de Discord esté "
                             "configurado en los Secrets ([notificaciones] discord_webhook_url).")


def _grafica(avisos: pd.DataFrame) -> None:
    if avisos.empty:
        g.vacio("Sin avisos todavía.")
        return
    meses = g.ejes_meses(6)
    d = g.por_mes(avisos.assign(imp=avisos["importante"].map(db.es_verdadero)), "fecha", 6)
    normales = d[~d["imp"]].groupby("mes").size().reindex(meses, fill_value=0)
    importantes = d[d["imp"]].groupby("mes").size().reindex(meses, fill_value=0)
    x = [g.etiqueta_mes(m) for m in meses]
    fig = go.Figure()
    fig.add_bar(x=x, y=normales, name="Normales", marker_color=g.NEGRO,
                hovertemplate="%{y} aviso(s)<extra></extra>")
    fig.add_bar(x=x, y=importantes, name="Importantes", marker_color=g.ROJO,
                hovertemplate="%{y} importante(s)<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(dtick=1)
    g.mostrar(fig, alto=280)


def _eliminar(avisos: pd.DataFrame, u: dict) -> None:
    propios = avisos if auth.puede("avisos.eliminar_todos") else avisos[avisos["autor"] == u["usuario"]]
    if propios.empty:
        return
    with st.expander("Eliminar un aviso"):
        op = opciones_de(propios["id"], propios["fecha"] + " · " + propios["titulo"])
        aid = st.selectbox("Aviso", list(op), format_func=op.get, key="del_aviso")
        if st.button("Eliminar aviso"):
            db.eliminar_aviso(aid, u["usuario"])
            st.rerun()
