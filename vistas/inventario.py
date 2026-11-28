"""Módulo 5 · Inventario + préstamos rápidos (check-in / check-out) + códigos QR."""
from __future__ import annotations

import io

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
import graficas as g
from componentes import (COLOR_ESTADO_INV, badge, encabezado, esc, fila_metricas, html_,
                         nombre_de, tarjeta, tarjeta_metrica)
from config import secreto
from esquema import (CATEGORIAS_INVENTARIO, ESTADO_AGOTADO, ESTADO_DISPONIBLE,
                     ESTADO_PRESTADO, ESTADOS_INVENTARIO)


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado("Inventario", "Material del laboratorio, préstamos y etiquetas QR.")

    inv = db.leer_df("Inventario")
    usuarios = db.leer_df("Usuarios")
    _resumen(inv)

    # Si se llegó escaneando un QR (?item=INV-0001) se pre-llena el préstamo
    item_qr = st.query_params.get("item", "")

    pestañas = ["Catálogo y préstamo", "Mis préstamos"]
    if auth.puede("inventario.ver_prestamos_todos"):
        pestañas.append("Todos los préstamos")
    if auth.puede("inventario.gestionar"):
        pestañas.append("Gestionar inventario")
    pestañas.append("Códigos QR")
    tabs = dict(zip(pestañas, st.tabs(pestañas)))

    with tabs["Catálogo y préstamo"]:
        _catalogo(inv, usuarios, u, item_qr)
    with tabs["Mis préstamos"]:
        _mis_prestamos(u)
    if "Todos los préstamos" in tabs:
        with tabs["Todos los préstamos"]:
            _todos_prestamos(usuarios, u)
    if "Gestionar inventario" in tabs:
        with tabs["Gestionar inventario"]:
            _gestionar(inv, u)
    with tabs["Códigos QR"]:
        _qr(inv)


def _resumen(inv: pd.DataFrame) -> None:
    conteo = inv["estado"].value_counts()
    fila_metricas([
        tarjeta_metrica("Ítems registrados", str(len(inv)),
                        f"{int(inv['cantidad'].sum())} piezas en total", "azul"),
        tarjeta_metrica("Disponibles", str(conteo.get(ESTADO_DISPONIBLE, 0)), "listos para prestar", "verde"),
        tarjeta_metrica("Prestados", str(conteo.get(ESTADO_PRESTADO, 0)), "en uso ahora", "naranja"),
        tarjeta_metrica("Agotados o dañados", str(conteo.get(ESTADO_AGOTADO, 0)), "por reponer",
                        "rojo" if conteo.get(ESTADO_AGOTADO, 0) else "verde"),
    ])
    c1, c2 = st.columns([1.3, 1])
    with c1, tarjeta("inv_categorias"):
        g.titulo("Ítems por categoría", "según su estado")
        if inv.empty:
            g.vacio("Da de alta material en Gestionar inventario para ver esta gráfica.")
        else:
            tabla = inv.groupby(["categoria", "estado"]).size().reset_index(name="items")
            orden = tabla.groupby("categoria")["items"].sum().sort_values().index.tolist()
            fig = px.bar(tabla, x="items", y="categoria", color="estado", orientation="h",
                         color_discrete_map=g.COLOR_ESTADO_INV,
                         category_orders={"estado": ESTADOS_INVENTARIO, "categoria": orden})
            fig.update_traces(hovertemplate="<b>%{y}</b><br>%{x} ítem(s)<extra></extra>")
            fig.update_xaxes(dtick=1 if len(inv) < 15 else None)
            fig.update_yaxes(showgrid=False)
            g.mostrar(fig, alto=max(250, 44 * len(orden) + 80))
    with c2, tarjeta("inv_prestamos"):
        g.titulo("Préstamos por mes", "últimos 6 meses")
        _prestamos_mes()


def _prestamos_mes() -> None:
    pre = db.leer_df("Prestamos")
    if pre.empty:
        g.vacio("Aquí verás cuántos préstamos se hacen cada mes.")
        return
    meses = g.ejes_meses()
    conteo = g.por_mes(pre, "fecha_prestamo").groupby("mes").size().reindex(meses, fill_value=0)
    fig = go.Figure(go.Bar(x=[g.etiqueta_mes(m) for m in meses], y=conteo.values,
                           marker=dict(color=g.NEGRO),
                           hovertemplate="%{x}: %{y} préstamo(s)<extra></extra>"))
    fig.update_yaxes(dtick=1 if conteo.max() < 10 else None)
    g.mostrar(fig, alto=250, leyenda=False)


def _catalogo(inv, usuarios, u, item_qr: str) -> None:
    # ---- Préstamo rápido ---------------------------------------------------
    st.markdown("#### Préstamo rápido")
    disponibles = inv[inv["estado"] == ESTADO_DISPONIBLE]
    with st.form("prestamo_rapido", clear_on_submit=True):
        c1, c2, c3 = st.columns([1.2, 2, 1])
        codigo = c1.text_input("ID corto (o escanea el QR)", value=item_qr,
                               placeholder="INV-0001")
        opciones = {"": "— o elige de la lista —"} | dict(
            zip(disponibles["id"], disponibles["id"] + " · " + disponibles["nombre"]))
        elegido = c2.selectbox("Material disponible", list(opciones), format_func=opciones.get)
        c3.write("")
        prestar = c3.form_submit_button("Prestar", type="primary", width="stretch")
    if prestar:
        item_id = (codigo or elegido).strip()
        if not item_id:
            st.warning("Escribe un ID o elige un material.")
        else:
            ok, msg = db.prestar_item(item_id, u["usuario"])
            if ok:
                st.query_params.clear()
                st.toast(msg)
                st.rerun()
            st.error(msg)

    # ---- Tabla con buscador y filtros ---------------------------------------
    st.markdown("#### Catálogo")
    c1, c2, c3 = st.columns([2, 1.5, 1.5])
    texto = c1.text_input("Buscar", placeholder="nombre, ID o ubicación", key="inv_buscar")
    cats = c2.multiselect("Categoría", CATEGORIAS_INVENTARIO, key="inv_cat")
    estados = c3.multiselect("Estado", ESTADOS_INVENTARIO, key="inv_estado")

    vista = inv.copy()
    if texto:
        t = texto.lower()
        vista = vista[vista[["id", "nombre", "ubicacion", "descripcion"]]
                      .apply(lambda f: t in " ".join(f).lower(), axis=1)]
    if cats:
        vista = vista[vista["categoria"].isin(cats)]
    if estados:
        vista = vista[vista["estado"].isin(estados)]

    vista = vista.assign(
        prestado_a=vista["prestado_a"].map(lambda x: nombre_de(usuarios, x) if x else ""),
    )
    st.dataframe(
        vista[["id", "nombre", "categoria", "ubicacion", "cantidad", "estado",
               "prestado_a", "fecha_prestamo"]],
        hide_index=True, width="stretch",
        column_config={
            "id": "ID", "nombre": "Nombre", "categoria": "Categoría", "ubicacion": "Ubicación",
            "cantidad": st.column_config.NumberColumn("Cant.", format="%d"),
            "estado": "Estado", "prestado_a": "Prestado a", "fecha_prestamo": "Desde",
        })
    st.caption(f"{len(vista)} de {len(inv)} ítems")


def _mis_prestamos(u) -> None:
    mios = db.prestamos_activos(u["usuario"])
    if mios.empty:
        st.success("No tienes material prestado.")
        return
    st.caption("Devuelve el material con un clic cuando lo regreses a su lugar.")
    for it in mios.to_dict("records"):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{it['nombre']}** · `{it['id']}`  \n"
                    f"Ubicación: {it['ubicacion'] or '—'} · desde {it['fecha_prestamo']}")
        if c2.button("Devolver material", key=f"dev_{it['id']}", width="stretch"):
            ok, msg = db.devolver_item(it["id"], u["usuario"])
            st.toast(msg)
            st.rerun()


def _todos_prestamos(usuarios, u) -> None:
    todos = db.prestamos_activos()
    if todos.empty:
        st.info("No hay préstamos activos.")
        return
    es_admin = auth.puede("inventario.gestionar")
    for it in todos.sort_values("fecha_prestamo").to_dict("records"):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{it['nombre']}** · `{it['id']}` → {nombre_de(usuarios, it['prestado_a'])} "
                    f"· desde {it['fecha_prestamo']}")
        if es_admin and c2.button("Registrar devolución", key=f"adev_{it['id']}"):
            db.devolver_item(it["id"], it["prestado_a"], por=u["usuario"])
            st.rerun()


def _importar(u) -> None:
    import importar_inventario as imp

    with st.expander("Importar inventario desde Excel"):
        st.caption("Sube un Excel con columnas de descripción, cantidad y observaciones "
                   "(como el inventario del taller). Se agregan como ítems nuevos; lo que ya "
                   "existe no se toca.")
        archivo = st.file_uploader("Archivo .xlsx", type=["xlsx", "xls"], key="inv_excel")
        ubicacion = st.text_input("Ubicación para todos", "Taller", key="inv_excel_ubic")
        if not archivo:
            return
        try:
            filas = imp.leer_excel(archivo.getvalue(), ubicacion.strip() or "Taller")
        except Exception as e:  # noqa: BLE001  archivo con otro formato
            st.error(f"No pude leer el archivo: {e}")
            return
        vista = pd.DataFrame(filas)
        c1, c2, c3 = st.columns(3)
        c1.metric("Herramientas", len(vista))
        c2.metric("Piezas", int(vista["cantidad"].sum()) if not vista.empty else 0)
        c3.metric("Marcadas como dañadas", int((vista["estado"] == ESTADO_AGOTADO).sum())
                  if not vista.empty else 0)
        st.dataframe(vista[["nombre", "categoria", "cantidad", "estado", "descripcion"]],
                     hide_index=True, width="stretch", height=260)
        if st.button(f"Importar {len(vista)} ítems", type="primary", disabled=vista.empty):
            ids = db.importar_items(filas, u["usuario"])
            st.success(f"Listo: se agregaron {len(ids)} ítems ({ids[0]} a {ids[-1]}).")


def _gestionar(inv, u) -> None:
    _importar(u)
    st.markdown("#### Agregar ítem")
    with st.form("nuevo_item", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 1.5, 1])
        nombre = c1.text_input("Nombre *")
        categoria = c2.selectbox("Categoría", CATEGORIAS_INVENTARIO)
        cantidad = c3.number_input("Cantidad", min_value=0, value=1, step=1)
        c4, c5 = st.columns(2)
        ubicacion = c4.text_input("Ubicación", placeholder="Estante A1")
        estado = c5.selectbox("Estado", [ESTADO_DISPONIBLE, ESTADO_AGOTADO])
        descripcion = st.text_input("Descripción / modelo")
        foto = st.text_input("URL de foto en Drive (opcional)")
        if st.form_submit_button("Guardar ítem", type="primary"):
            if not nombre.strip():
                st.warning("El nombre es obligatorio.")
            else:
                iid = db.crear_item({"nombre": nombre.strip(), "categoria": categoria,
                                     "descripcion": descripcion, "ubicacion": ubicacion,
                                     "cantidad": int(cantidad), "estado": estado,
                                     "prestado_a": "", "fecha_prestamo": "", "foto_url": foto},
                                    u["usuario"])
                st.toast(f"Ítem {iid} agregado")
                st.rerun()

    if inv.empty:
        return
    st.markdown("#### Editar o eliminar")
    op = dict(zip(inv["id"], inv["id"] + " · " + inv["nombre"]))
    iid = st.selectbox("Ítem", list(op), format_func=op.get, key="inv_editar")
    it = inv[inv["id"] == iid].iloc[0].to_dict()
    html_(badge(it["estado"], COLOR_ESTADO_INV.get(it["estado"], "gris")))
    with st.form(f"editar_{iid}"):
        c1, c2, c3 = st.columns([2, 1.5, 1])
        nombre = c1.text_input("Nombre", it["nombre"])
        categoria = c2.selectbox("Categoría", CATEGORIAS_INVENTARIO,
                                 index=CATEGORIAS_INVENTARIO.index(it["categoria"])
                                 if it["categoria"] in CATEGORIAS_INVENTARIO else 0)
        cantidad = c3.number_input("Cantidad", min_value=0, value=int(it["cantidad"]), step=1)
        c4, c5 = st.columns(2)
        ubicacion = c4.text_input("Ubicación", it["ubicacion"])
        estado = c5.selectbox("Estado", ESTADOS_INVENTARIO,
                              index=ESTADOS_INVENTARIO.index(it["estado"])
                              if it["estado"] in ESTADOS_INVENTARIO else 0)
        descripcion = st.text_input("Descripción", it["descripcion"])
        if st.form_submit_button("Actualizar", type="primary"):
            cambios = {"nombre": nombre, "categoria": categoria, "cantidad": int(cantidad),
                       "ubicacion": ubicacion, "estado": estado, "descripcion": descripcion}
            if estado != ESTADO_PRESTADO and it["estado"] == ESTADO_PRESTADO:
                # Si se saca de "prestado" a mano, se cierra el préstamo
                db.devolver_item(iid, it["prestado_a"], por=u["usuario"])
            if estado == ESTADO_PRESTADO and it["estado"] != ESTADO_PRESTADO:
                st.warning("Para prestar usa el botón Prestar; así queda registrado quién lo tiene.")
                return
            if estado == it["estado"]:
                cambios.pop("estado")  # evita re-enviar la alerta de agotado
            db.actualizar_item(iid, cambios, u["usuario"], nombre)
            st.toast("Ítem actualizado")
            st.rerun()

    confirmar = st.checkbox("Confirmo que quiero eliminar este ítem", key=f"conf_inv_{iid}")
    if st.button("Eliminar ítem", disabled=not confirmar, key=f"del_inv_{iid}"):
        db.eliminar_item(iid, u["usuario"])
        st.toast("Ítem eliminado")
        st.rerun()


def _qr(inv) -> None:
    """Genera el QR de cada ítem. Si configuras [app] url_publica, el QR abre la
    app directamente en el préstamo de ese ítem; si no, solo contiene el ID."""
    if inv.empty:
        st.info("No hay ítems.")
        return
    import segno

    op = dict(zip(inv["id"], inv["id"] + " · " + inv["nombre"]))
    iid = st.selectbox("Ítem", list(op), format_func=op.get, key="inv_qr")
    base = secreto("app", "url_publica", "").rstrip("/")
    contenido = f"{base}/?item={iid}" if base else iid
    buf = io.BytesIO()
    segno.make(contenido, error="m").save(buf, kind="png", scale=8, border=2)
    c1, c2 = st.columns([1, 2])
    c1.image(buf.getvalue(), caption=iid, width=220)
    with c2:
        st.markdown(f"**Contenido del QR:** `{esc(contenido)}`")
        st.download_button("Descargar etiqueta PNG", buf.getvalue(),
                           file_name=f"{iid}.png", mime="image/png")
        if not base:
            st.caption("Tip: agrega `url_publica` en la sección [app] de secrets para que el QR "
                       "abra el préstamo directamente.")
