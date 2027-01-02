"""Módulo 5 · Inventario + préstamos rápidos (check-in / check-out) + códigos QR."""
from __future__ import annotations

import hashlib
import io

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
import drive
import subidas
import graficas as g
from componentes import (COLOR_ESTADO_INV, avatar, badge, drive_url_directa, encabezado, esc,
                         fila_metricas, html_, nombre_de, opciones_de, tarjeta,
                         tarjeta_metrica)
from config import ahora, secreto
from esquema import (CATEGORIAS_INVENTARIO, ESTADO_AGOTADO, ESTADO_DISPONIBLE,
                     ESTADO_PRESTADO, ESTADOS_INVENTARIO, INVENTARIO_PRINCIPAL, INVENTARIOS)

TODOS = "Todos"


def lista_inventarios(inv: pd.DataFrame) -> list[str]:
    """Edificio O, CIA y cualquier otro inventario que ya tenga ítems."""
    extra = sorted(set(inv["inventario"]) - set(INVENTARIOS)) if not inv.empty else []
    return INVENTARIOS + extra


def _elegir_inventario(inv: pd.DataFrame) -> str:
    opciones = [TODOS] + lista_inventarios(inv)
    if st.session_state.get("inv_lugar") not in opciones:
        st.session_state["inv_lugar"] = TODOS
    conteo = inv["inventario"].value_counts() if not inv.empty else {}
    etiqueta = {TODOS: f"Todos ({len(inv)})"} | {
        o: f"{o} ({int(conteo.get(o, 0))})" for o in opciones[1:]}
    elegido = st.segmented_control("Inventario", opciones, key="inv_lugar",
                                   format_func=etiqueta.get,
                                   help="Elige qué inventario ver: el del Edificio O, el del "
                                        "CIA o todos juntos.")
    return elegido or TODOS


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado("Inventario", "Material del laboratorio, préstamos y etiquetas QR.")

    inv_todo = db.leer_df("Inventario")
    usuarios = db.leer_df("Usuarios")
    lugar = _elegir_inventario(inv_todo)
    inv = inv_todo if lugar == TODOS else inv_todo[inv_todo["inventario"] == lugar]
    _resumen(inv)

    # Si se llegó escaneando un QR (?item=INV-0001) se pre-llena el préstamo
    item_qr = st.query_params.get("item", "")

    pestañas = ["Catálogo y préstamo", "Prestado ahora", "Mis préstamos"]
    if auth.puede("inventario.gestionar"):
        pestañas.append("Gestionar inventario")
    pestañas.append("Códigos QR")
    tabs = dict(zip(pestañas, st.tabs(pestañas)))

    with tabs["Catálogo y préstamo"]:
        _catalogo(inv, usuarios, u, item_qr)
    with tabs["Prestado ahora"]:
        _prestado_ahora(inv, usuarios, u)
    with tabs["Mis préstamos"]:
        _mis_prestamos(u)
    if "Gestionar inventario" in tabs:
        with tabs["Gestionar inventario"]:
            _gestionar(inv, u, lugar, lista_inventarios(inv_todo))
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
                st.query_params.pop("item", None)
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
    modo = st.segmented_control("Ver como", ["Tarjetas", "Tabla"], default="Tarjetas",
                                key="inv_modo", label_visibility="collapsed")
    if modo != "Tabla":
        _tarjetas_inventario(vista, len(inv))
        return
    st.dataframe(
        vista[["id", "nombre", "categoria", "inventario", "ubicacion", "cantidad", "estado",
               "prestado_a", "fecha_prestamo"]],
        hide_index=True, width="stretch",
        column_config={
            "id": "ID", "nombre": "Nombre", "categoria": "Categoría", "inventario": "Inventario",
            "ubicacion": "Ubicación",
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
                    f"{it['inventario'] or INVENTARIO_PRINCIPAL} · Ubicación: {it['ubicacion'] or '—'}"
                    f" · desde {it['fecha_prestamo']}")
        if c2.button("Devolver material", key=f"dev_{it['id']}", width="stretch"):
            ok, msg = db.devolver_item(it["id"], u["usuario"])
            st.toast(msg)
            st.rerun()


# ---------------------------------------------------------------------------
# Vista visual: tarjetas del catálogo y tablero de préstamos
# ---------------------------------------------------------------------------
CLASE_ESTADO = {ESTADO_DISPONIBLE: "disponible", ESTADO_PRESTADO: "prestado",
                ESTADO_AGOTADO: "agotado"}
MAX_TARJETAS = 60


def tiempo_prestado(fecha_txt: str) -> tuple[float, str, str]:
    """(días, 'hace 3 días', color) a partir de 'AAAA-MM-DD HH:MM'.
    Verde hasta 7 días, amarillo hasta 14 y rojo después."""
    ts = db.a_fecha(fecha_txt)
    if ts is None or pd.isna(ts):
        return 0.0, "sin fecha", "gris"
    horas = max(0.0, (pd.Timestamp(ahora()) - ts).total_seconds() / 3600)
    dias = horas / 24
    if horas < 1:
        texto = "hace menos de 1 h"
    elif horas < 24:
        texto = f"hace {int(horas)} h"
    else:
        texto = f"hace {int(dias)} día{'s' if int(dias) != 1 else ''}"
    color = "verde" if dias <= 7 else "amarillo" if dias <= 14 else "rojo"
    return dias, texto, color


def _tarjetas_inventario(vista: pd.DataFrame, total: int) -> None:
    if vista.empty:
        g.vacio("No hay material con esos filtros.", alto=120)
        return
    orden = {ESTADO_PRESTADO: 0, ESTADO_DISPONIBLE: 1, ESTADO_AGOTADO: 2}
    vista = vista.assign(_o=vista["estado"].map(orden).fillna(3)).sort_values(["_o", "nombre"])
    tarjetas = []
    for it in vista.head(MAX_TARJETAS).to_dict("records"):
        clase = CLASE_ESTADO.get(it["estado"], "agotado")
        foto = drive_url_directa(it.get("foto_url", ""))
        cabeza = (f"<img src='{esc(foto)}' alt='' referrerpolicy='no-referrer'>" if foto else
                  f"<div class='inv-inicial'>{esc(str(it['nombre'])[:1].upper())}</div>")
        pie = ""
        if it["estado"] == ESTADO_PRESTADO:
            _, hace, color = tiempo_prestado(it["fecha_prestamo"])
            pie = (f"<div class='inv-pie'><b>{esc(it['prestado_a'] or 'Alguien')}</b>"
                   f"<span class='dias dias-{color}'>{esc(hace)}</span></div>")
        tarjetas.append(
            f"<div class='inv-card inv-{clase}'><div class='inv-cabeza'>{cabeza}"
            f"<span class='inv-estado'>{esc(it['estado'])}</span></div>"
            f"<div class='inv-cuerpo'><div class='inv-nombre'>{esc(it['nombre'])}</div>"
            f"<div class='inv-meta'>{esc(it['id'])} · {esc(it['categoria'])}</div>"
            f"<div class='inv-meta'>{esc(it['inventario'])} · {esc(it['ubicacion'] or 'Sin ubicación')} · "
            f"{int(float(it['cantidad'] or 0))} pza(s)</div>{pie}</div></div>")
    html_("<div class='inv-grid'>" + "".join(tarjetas) + "</div>")
    extra = (f" Se muestran los primeros {MAX_TARJETAS}; usa el buscador o la vista Tabla para "
             f"ver el resto." if len(vista) > MAX_TARJETAS else "")
    st.caption(f"{len(vista)} de {total} ítems.{extra}")


def _prestado_ahora(inv: pd.DataFrame, usuarios: pd.DataFrame, u: dict) -> None:
    prestados = inv[inv["estado"] == ESTADO_PRESTADO].copy()
    if prestados.empty:
        st.success("No hay nada prestado en este momento: todo el material está en su lugar.")
        return
    info = prestados["fecha_prestamo"].map(tiempo_prestado)
    prestados = prestados.assign(
        dias=info.map(lambda x: x[0]), hace=info.map(lambda x: x[1]), color=info.map(lambda x: x[2]),
        quien=prestados["prestado_a"].map(lambda x: nombre_de(usuarios, x) if x else "Sin registrar"),
    ).sort_values("dias", ascending=False)

    atrasados = int((prestados["dias"] > 14).sum())
    fila_metricas([
        tarjeta_metrica("Objetos prestados", str(len(prestados)), "fuera de su lugar", "naranja"),
        tarjeta_metrica("Personas con material", str(prestados["prestado_a"].nunique()), "", "azul"),
        tarjeta_metrica("Más de 2 semanas", str(atrasados), "conviene pedirlos de vuelta",
                        "rojo" if atrasados else "verde"),
    ])
    st.caption("Verde: hasta 7 días · Amarillo: de 8 a 14 días · Rojo: más de 14 días.")

    tarjetas = []
    for it in prestados.to_dict("records"):
        persona = usuarios[usuarios["usuario"] == it["prestado_a"]]
        foto = persona.iloc[0]["foto_url"] if not persona.empty else ""
        tarjetas.append(
            f"<div class='prestamo-card prestamo-{it['color']}'>"
            f"<div class='prestamo-dias'>{esc(it['hace'])}</div>"
            f"<div class='prestamo-item'>{esc(it['nombre'])}<small>{esc(it['id'])} · "
            f"{esc(it['categoria'])}</small></div>"
            f"<div class='prestamo-persona'>{avatar(foto, it['quien'], 'avatar avatar-chico')}"
            f"<span>{esc(it['quien'])}<small>desde {esc(it['fecha_prestamo'])}</small></span></div>"
            f"</div>")
    html_("<div class='prestamos-grid'>" + "".join(tarjetas) + "</div>")

    c1, c2 = st.columns(2)
    with c1, tarjeta("pre_dias"):
        g.titulo("Días que lleva prestado", "cada objeto")
        top = prestados.head(15).iloc[::-1]
        colores = {"verde": "#2E9E4F", "amarillo": "#E0A100", "rojo": g.ROJO, "gris": g.NEGRO}
        fig = go.Figure(go.Bar(
            y=top["nombre"], x=top["dias"].round(1), orientation="h",
            marker_color=top["color"].map(colores), text=top["hace"], textposition="outside",
            customdata=top["quien"],
            hovertemplate="<b>%{y}</b><br>%{customdata}<br>%{x} días<extra></extra>"))
        fig.update_yaxes(showgrid=False)
        fig.update_xaxes(range=[0, max(1.0, float(top["dias"].max())) * 1.45])  # cabe el texto
        g.mostrar(fig, alto=max(240, 34 * len(top) + 70), leyenda=False)
    with c2, tarjeta("pre_personas"):
        g.titulo("Quién tiene material", "objetos prestados por persona")
        por = prestados["quien"].value_counts().sort_values()
        fig = go.Figure(go.Bar(y=por.index, x=por.values, orientation="h", marker_color=g.NEGRO,
                               text=por.values, textposition="outside",
                               hovertemplate="<b>%{y}</b><br>%{x} objeto(s)<extra></extra>"))
        fig.update_yaxes(showgrid=False)
        fig.update_xaxes(dtick=1, range=[0, por.max() * 1.25])
        g.mostrar(fig, alto=max(240, 38 * len(por) + 70), leyenda=False)

    if auth.puede("inventario.gestionar"):
        with st.expander("Registrar una devolución"):
            ops = opciones_de(prestados["id"], prestados["nombre"] + " · " + prestados["quien"])
            iid = st.selectbox("Objeto", list(ops), format_func=ops.get, key="adev_item")
            if st.button("Registrar devolución", key="adev_btn"):
                fila = prestados[prestados["id"] == iid].iloc[0]
                ok, msg = db.devolver_item(iid, fila["prestado_a"], por=u["usuario"])
                st.toast(msg)
                st.rerun()


def _importar(u, lugar: str, inventarios: list[str]) -> None:
    import importar_inventario as imp

    with st.expander("Importar inventario desde Excel"):
        st.caption("Sube un Excel con columnas de descripción, cantidad y observaciones "
                   "(y si quieres, ubicación de cada fila). Se agregan como ítems nuevos; lo que "
                   "ya existe no se toca.")
        archivo = st.file_uploader("Archivo .xlsx", type=["xlsx"], key="inv_excel")
        c1, c2 = st.columns(2)
        destino = c1.selectbox("¿A qué inventario van?", inventarios,
                               index=inventarios.index(lugar) if lugar in inventarios else 0,
                               key="inv_excel_destino")
        ubicacion = c2.text_input("Ubicación para las filas que no la traen", "Taller",
                                  key="inv_excel_ubic")
        if not archivo:
            return
        try:
            filas = imp.leer_excel(archivo.getvalue(), ubicacion.strip() or "Taller", destino)
        except Exception as e:  # noqa: BLE001  archivo con otro formato
            st.error(f"No pude leer el archivo: {e}")
            return
        # Un Excel que ya se importó en esta sesión no se vuelve a agregar por otro clic
        huella = hashlib.sha256(destino.encode() + archivo.getvalue()).hexdigest()
        importados = st.session_state.setdefault("inv_importados", {})
        vista = pd.DataFrame(filas)
        c1, c2, c3 = st.columns(3)
        c1.metric("Herramientas", len(vista))
        c2.metric("Piezas", int(vista["cantidad"].sum()) if not vista.empty else 0)
        c3.metric("Marcadas como dañadas", int((vista["estado"] == ESTADO_AGOTADO).sum())
                  if not vista.empty else 0)
        st.dataframe(vista[["nombre", "categoria", "ubicacion", "cantidad", "estado", "descripcion"]],
                     hide_index=True, width="stretch", height=260)
        if huella not in importados and (repetidos := _ya_existen(vista, destino)):
            st.warning(f"{len(repetidos)} ya existe(n) en {destino} y quedarían repetidos: "
                       f"{', '.join(repetidos[:8])}{'…' if len(repetidos) > 8 else ''}.")
        if st.button(f"Importar {len(vista)} ítems", type="primary", key="inv_importar",
                     disabled=vista.empty or huella in importados):
            importados[huella] = ""          # antes de guardar: un doble clic reinicia la página
            try:
                ids = db.importar_items(filas, u["usuario"])
            except db.ErrorDatos as e:
                del importados[huella]
                st.error(str(e))
                return
            importados[huella] = (f"Listo: se agregaron {len(ids)} ítems al inventario {destino} "
                                  f"({ids[0]} a {ids[-1]}).")
            st.rerun()
        if importados.get(huella):
            st.success(importados[huella])
        elif huella in importados:
            st.info("Este Excel ya se importó. Revísalo en el catálogo.")


def _ya_existen(nuevos: pd.DataFrame, destino: str) -> list[str]:
    """Nombres del Excel que ya están en ese inventario, sin fijarse en mayúsculas."""
    inv = db.leer_df("Inventario")
    actuales = set(inv.loc[inv["inventario"] == destino, "nombre"].str.lower())
    return [] if nuevos.empty else [n for n in nuevos["nombre"] if n.strip().lower() in actuales]


def _gestionar(inv, u, lugar: str, inventarios: list[str]) -> None:
    _importar(u, lugar, inventarios)
    por_defecto = inventarios.index(lugar) if lugar in inventarios else 0
    st.markdown("#### Agregar ítem")
    with st.form("nuevo_item", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 1.5, 1])
        nombre = c1.text_input("Nombre *")
        categoria = c2.selectbox("Categoría", CATEGORIAS_INVENTARIO)
        cantidad = c3.number_input("Cantidad", min_value=0, value=1, step=1)
        c4, c5, c6 = st.columns(3)
        inventario = c4.selectbox("Inventario", inventarios, index=por_defecto)
        ubicacion = c5.text_input("Ubicación", placeholder="Cajón 4 / Estante A1")
        estado = c6.selectbox("Estado", [ESTADO_DISPONIBLE, ESTADO_AGOTADO])
        descripcion = st.text_input("Descripción / modelo")
        campo = subidas.campo_foto("Foto (opcional, desde tu celular o computadora)", "", "nuevo_item")
        if st.form_submit_button("Guardar ítem", type="primary"):
            if not nombre.strip():
                st.warning("El nombre es obligatorio.")
                return
            try:
                foto = subidas.foto_final(campo, "", drive.CARPETA_INVENTARIO)
            except subidas.ErrorSubida as e:
                st.error(str(e))
                return
            iid = db.crear_item({"nombre": nombre.strip(), "categoria": categoria,
                                 "descripcion": descripcion, "ubicacion": ubicacion,
                                 "cantidad": int(cantidad), "estado": estado,
                                 "prestado_a": "", "fecha_prestamo": "", "foto_url": foto,
                                 "inventario": inventario},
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
        c4, c5, c6 = st.columns(3)
        inventario = c4.selectbox("Inventario", inventarios,
                                  index=inventarios.index(it["inventario"])
                                  if it["inventario"] in inventarios else 0)
        ubicacion = c5.text_input("Ubicación", it["ubicacion"])
        estado = c6.selectbox("Estado", ESTADOS_INVENTARIO,
                              index=ESTADOS_INVENTARIO.index(it["estado"])
                              if it["estado"] in ESTADOS_INVENTARIO else 0)
        descripcion = st.text_input("Descripción", it["descripcion"])
        campo = subidas.campo_foto("Cambiar foto (desde tu celular o computadora)",
                                   it.get("foto_url", ""), f"editar_item_{iid}")
        if st.form_submit_button("Actualizar", type="primary"):
            try:
                foto = subidas.foto_final(campo, it.get("foto_url", ""), drive.CARPETA_INVENTARIO)
            except subidas.ErrorSubida as e:
                st.error(str(e))
                return
            cambios = {"nombre": nombre, "categoria": categoria, "cantidad": int(cantidad),
                       "ubicacion": ubicacion, "estado": estado, "descripcion": descripcion,
                       "foto_url": foto, "inventario": inventario}
            if estado != ESTADO_PRESTADO and it["estado"] == ESTADO_PRESTADO:
                # Si se saca de "prestado" a mano, se cierra el préstamo
                ok, msg = db.devolver_item(iid, it["prestado_a"], por=u["usuario"])
                if not ok:
                    st.error(msg)
                    return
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
