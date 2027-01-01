"""Reportes: cualquiera manda problemas, bugs o sugerencias y el Admin los atiende."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import auth
import database as db
import drive
import graficas as g
import subidas
from componentes import badge, drive_url_directa, encabezado, esc, html_, nombre_de, opciones_de, tarjeta
from esquema import ESTADOS_REPORTE, TIPOS_REPORTE

APARTADOS = ["General", "Inicio", "Avisos", "Proyectos", "Fotos de eventos", "Documentos",
             "Horarios", "Miembros", "Inventario", "Finanzas", "Actividad", "Mi perfil",
             "Usuarios", "Manual de usuario", "App instalada en el celular", "Inicio de sesión"]
COLOR_TIPO = {"Bug": "rojo", "Problema": "naranja", "Sugerencia": "azul"}
COLOR_ESTADO = {"Nuevo": "rojo", "En revisión": "naranja", "Resuelto": "verde",
                "Descartado": "gris"}
AYUDA_TIPO = {"Problema": "algo no funciona como esperabas",
              "Bug": "un error: la página falla, sale un mensaje raro o algo se ve mal",
              "Sugerencia": "una idea para mejorar o algo nuevo que te gustaría"}


def tarjeta_reporte(r: dict, autor: str, con_autor: bool = True) -> str:
    descripcion = esc(r.get("descripcion", "")).replace("\n", "<br>")
    captura = ""
    if r.get("captura_url"):
        captura = (f"<div class='reporte-captura'><img src='{esc(drive_url_directa(r['captura_url']))}' "
                   "alt='Captura del reporte' loading='lazy'></div>")
    respuesta = ""
    if str(r.get("respuesta", "")).strip():
        respuesta = ("<div class='reporte-respuesta'><b>Respuesta del Admin:</b> "
                     f"{esc(r['respuesta']).replace(chr(10), '<br>')}</div>")
    quien = f"{esc(autor)} · " if con_autor else ""
    return (f"<div class='aviso reporte'>"
            f"<div class='reporte-etiquetas'>{badge(r.get('tipo', ''), COLOR_TIPO.get(r.get('tipo'), 'gris'))}"
            f"{badge(r.get('estado', ''), COLOR_ESTADO.get(r.get('estado'), 'gris'))}"
            f"{badge(r.get('apartado', ''), 'gris')}</div>"
            f"<div class='aviso-titulo'>{esc(r.get('titulo', ''))}</div>"
            f"<div class='aviso-texto'>{descripcion}</div>{captura}{respuesta}"
            f"<div class='aviso-pie'>{quien}{esc(r.get('fecha', ''))} · {esc(r.get('id', ''))}</div>"
            "</div>")


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado("Reportes", "Avisa de problemas, bugs o manda sugerencias. Le llegan al Admin "
                           "y aquí ves su respuesta.")
    reportes = db.leer_df("Reportes")
    if not reportes.empty:
        reportes = reportes.sort_values("fecha", ascending=False)
    usuarios = db.leer_df("Usuarios")

    nombres = ["Enviar reporte", "Mis reportes"]
    admin = auth.puede("reportes.gestionar")
    if admin:
        nuevos = int((reportes["estado"] == "Nuevo").sum()) if not reportes.empty else 0
        nombres.insert(0, f"Bandeja ({nuevos} nuevos)" if nuevos else "Bandeja")
    tabs = st.tabs(nombres)
    if admin:
        with tabs[0]:
            _bandeja(reportes, usuarios, u)
        tabs = tabs[1:]
    with tabs[0]:
        _enviar(u)
    with tabs[1]:
        _mis_reportes(reportes, u)


def _enviar(u: dict) -> None:
    with tarjeta("rep_enviar"):
        g.titulo("Nuevo reporte", "entre más detalle, más fácil de arreglar")
        with st.form("nuevo_reporte", clear_on_submit=True):
            c1, c2 = st.columns(2)
            tipo = c1.radio("Tipo", TIPOS_REPORTE, horizontal=True,
                            captions=[AYUDA_TIPO[t] for t in TIPOS_REPORTE])
            apartado = c2.selectbox("¿En qué parte de la app?", APARTADOS)
            titulo = st.text_input("Título *", max_chars=120,
                                   placeholder="ej. No me deja devolver un material")
            descripcion = st.text_area(
                "Descripción *", height=130, max_chars=3000,
                placeholder="Qué pasó, qué esperabas que pasara y los pasos para que vuelva a "
                            "pasar. Si es una sugerencia, cuéntanos tu idea.")
            campo = subidas.campo_foto("Captura de pantalla o foto (opcional)", "", "rep_captura")
            if st.form_submit_button("Enviar reporte", type="primary"):
                if not titulo.strip() or not descripcion.strip():
                    st.warning("Escribe el título y la descripción.")
                    return
                try:
                    captura = subidas.foto_final(campo, "", drive.CARPETA_REPORTES)
                except subidas.ErrorSubida as e:
                    st.error(str(e))
                    return
                db.enviar_reporte(u["usuario"], tipo, apartado, titulo.strip(),
                                  descripcion.strip(), captura.strip())
                st.toast("Reporte enviado. Gracias, el Admin ya lo puede ver.")
                st.rerun()


def _mis_reportes(reportes: pd.DataFrame, u: dict) -> None:
    mios = reportes[reportes["usuario"] == u["usuario"]] if not reportes.empty else reportes
    if mios.empty:
        g.vacio("Todavía no has enviado reportes.", alto=140)
        return
    html_("<div class='muro-avisos'>" + "".join(
        tarjeta_reporte(r, "", con_autor=False) for r in mios.to_dict("records")) + "</div>")


def _bandeja(reportes: pd.DataFrame, usuarios: pd.DataFrame, u: dict) -> None:
    if reportes.empty:
        g.vacio("No hay reportes. Cuando alguien envíe uno aparecerá aquí.", alto=160)
        return
    cuenta = reportes["estado"].value_counts()
    for col, estado in zip(st.columns(4), ESTADOS_REPORTE):
        col.metric(estado, int(cuenta.get(estado, 0)))

    c1, c2 = st.columns([1.7, 1])
    with c2, tarjeta("rep_tipos"):
        g.titulo("Reportes por tipo", "todos")
        por_tipo = reportes["tipo"].value_counts().reindex(TIPOS_REPORTE, fill_value=0)
        g.dona(por_tipo.index, por_tipo.values, centro=str(len(reportes)), sub="reportes",
               alto=240)
    with c1:
        f1, f2 = st.columns(2)
        estados = f1.multiselect("Estado", ESTADOS_REPORTE, default=["Nuevo", "En revisión"],
                                 key="rep_f_estado")
        tipos = f2.multiselect("Tipo", TIPOS_REPORTE, default=TIPOS_REPORTE, key="rep_f_tipo")
        vista = reportes[reportes["estado"].isin(estados) & reportes["tipo"].isin(tipos)]
        if vista.empty:
            g.vacio("No hay reportes con esos filtros.", alto=140)
        else:
            html_("<div class='muro-avisos'>" + "".join(
                tarjeta_reporte(r, nombre_de(usuarios, r["usuario"]))
                for r in vista.to_dict("records")) + "</div>")

    with st.expander("Atender un reporte"):
        op = opciones_de(reportes["id"], reportes["estado"] + " · " + reportes["titulo"])
        rid = st.selectbox("Reporte", list(op), format_func=op.get, key="rep_sel")
        fila = reportes[reportes["id"] == rid].iloc[0].to_dict()
        with st.form(f"atender_{rid}"):
            estado = st.selectbox("Estado", ESTADOS_REPORTE,
                                  index=ESTADOS_REPORTE.index(fila["estado"])
                                  if fila["estado"] in ESTADOS_REPORTE else 0)
            respuesta = st.text_area("Respuesta para quien lo envió", fila.get("respuesta", ""),
                                     height=90, max_chars=1500)
            if st.form_submit_button("Guardar", type="primary"):
                db.atender_reporte(rid, estado, respuesta.strip(), u["usuario"])
                st.toast("Reporte actualizado")
                st.rerun()
        confirmar = st.checkbox("Confirmo eliminar este reporte", key=f"rep_conf_{rid}")
        if st.button("Eliminar reporte", disabled=not confirmar, key=f"rep_del_{rid}"):
            db.eliminar_reporte(rid, u["usuario"])
            st.rerun()
