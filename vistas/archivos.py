"""Evidencias de trabajo, fotos de eventos y documentos (archivos en Google Drive)."""
from __future__ import annotations

import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import auth
import database as db
import drive
import subidas
import graficas as g
from componentes import drive_url_directa, encabezado, esc, html_, nombre_de, opciones_de, tarjeta
from esquema import SECCION_DOCUMENTO, SECCION_EVIDENCIA, SECCION_FOTO

TIPOS_IMAGEN = ["png", "jpg", "jpeg", "webp", "gif", "heic"]
TIPOS_DOCUMENTO = ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "zip",
                   "stl", "step", "dwg", "ino", "py"]


# ---------------------------------------------------------------------------
# Utilidades compartidas
# ---------------------------------------------------------------------------
def es_imagen(fila: dict) -> bool:
    mime = str(fila.get("tipo_mime", ""))
    nombre = str(fila.get("nombre_archivo", "")).lower()
    return mime.startswith("image/") or nombre.rsplit(".", 1)[-1] in TIPOS_IMAGEN


def url_imagen(fila: dict) -> str:
    if fila.get("drive_id"):
        return drive.url_miniatura(fila["drive_id"])
    return drive_url_directa(fila.get("url", ""))


def id_drive(fila: dict) -> str:
    """ID del archivo en Drive (subido por la app o pegado como enlace)."""
    if fila.get("drive_id"):
        return str(fila["drive_id"])
    url = str(fila.get("url", ""))
    if "drive.google.com" not in url and "docs.google.com" not in url:
        return ""
    m = re.search(r"/d/([a-zA-Z0-9_-]{10,})", url) or re.search(r"[?&]id=([a-zA-Z0-9_-]{10,})", url)
    return m.group(1) if m else ""


def vista_previa(fila: dict, alto: int = 620) -> None:
    """Muestra el contenido del archivo dentro del dashboard: imágenes directo, y PDF,
    Word, Excel, PowerPoint, etc. con el visor de Google Drive."""
    url = str(fila.get("url", ""))
    did = id_drive(fila)
    sub = " · ".join(x for x in [str(fila.get("nombre_archivo", "")),
                                 str(fila.get("fecha", ""))[:10]] if x)
    html_(f"<div class='visor-titulo'><b>{esc(fila.get('titulo', ''))}</b>"
          f"<span>{esc(sub)}</span></div>")
    if fila.get("descripcion"):
        st.caption(fila["descripcion"])
    if es_imagen(fila) and not did:
        html_(f"<div class='visor-imagen'><img src='{esc(url)}' alt='{esc(fila.get('titulo', ''))}' "
              f"referrerpolicy='no-referrer'></div>")
    elif did:
        components.iframe(f"https://drive.google.com/file/d/{did}/preview", height=alto)
    elif url.lower().split("?")[0].endswith(".pdf"):
        components.iframe(url, height=alto)
    else:
        st.info("Este archivo no se puede mostrar aquí; ábrelo en una pestaña nueva.")
    if url.startswith("http"):
        st.link_button("Abrir en una pestaña nueva", url)


def _archivos(seccion: str) -> pd.DataFrame:
    df = db.leer_df("Archivos")
    return df[df["seccion"] == seccion].sort_values("fecha", ascending=False)


def _aviso_sin_drive() -> None:
    st.info("Puedes subir **fotos** desde tu celular o computadora. Para subir **documentos** "
            "(PDF, Word, etc.) falta conectar Google Drive; mientras tanto súbelos a Drive, "
            "compártelos como **Cualquier persona con el enlace** y pega el link. "
            "(Admin: ver `autorizar_drive.py`.)")


def _formulario_subida(clave: str, seccion: str, tipos: list[str], carpeta, extras: dict,
                       titulo_por_defecto: str = "", pide_titulo: bool = True) -> None:
    """Formulario común. `carpeta` es una función que devuelve el ID de carpeta en Drive
    (se llama solo al subir, para no crear carpetas vacías). Sin Drive, las fotos se guardan
    reducidas en el Sheet y los documentos van como enlace."""
    u = auth.usuario_actual()
    con_drive = drive.configurado()
    if not con_drive:
        _aviso_sin_drive()
    with st.form(f"subir_{clave}", clear_on_submit=True):
        titulo = st.text_input("Título *", titulo_por_defecto, max_chars=120) if pide_titulo else ""
        descripcion = st.text_area("Descripción", height=70, max_chars=600)
        permitidos = tipos if con_drive else [t for t in tipos if t in subidas.TIPOS_IMAGEN]
        subidos = st.file_uploader(
            ("Archivos" if con_drive else "Fotos") +
            f" desde tu celular o computadora (máx. {drive.MAX_MB} MB cada uno)", type=permitidos or None, accept_multiple_files=True)
        enlace = "" if con_drive else st.text_input(
            "o pega un enlace (para documentos)", placeholder="https://drive.google.com/file/d/…/view")
        if not st.form_submit_button("Subir", type="primary"):
            return
    titulo = (titulo or titulo_por_defecto).strip()
    enlace = enlace.strip()
    if pide_titulo and not titulo:
        st.warning("Escribe un título.")
        return
    if not subidos and not enlace:
        st.warning("Elige al menos un archivo" + ("." if con_drive else " o pega un enlace."))
        return
    if enlace and not enlace.startswith("http"):
        st.warning("Pega el enlace completo del archivo (empieza con https://).")
        return

    base = {"seccion": seccion, "descripcion": descripcion.strip(), "proyecto_id": "",
            "evento_id": "", "carpeta_id": "", **extras}
    try:
        with st.spinner("Subiendo…"):
            if enlace:
                db.registrar_archivo({**base, "titulo": titulo, "nombre_archivo": "",
                                      "tipo_mime": "", "drive_id": "", "url": enlace}, u["usuario"])
            carpeta_id = carpeta() if con_drive and subidos else ""
            for i, f in enumerate(subidos, start=1):
                if con_drive:
                    res = drive.subir(f.getvalue(), f.name, f.type, carpeta_id)
                    url, did, mime = res["url"], res["id"], f.type or ""
                else:
                    url, did, mime = subidas.imagen_a_data_uri(f.getvalue()), "", "image/jpeg"
                nombre = titulo if len(subidos) == 1 else f"{titulo} ({i})"
                db.registrar_archivo({**base, "titulo": nombre or f.name, "nombre_archivo": f.name,
                                      "tipo_mime": mime, "drive_id": did, "url": url}, u["usuario"])
    except (drive.ErrorDrive, subidas.ErrorSubida) as e:
        st.error(str(e))
        return
    st.toast(f"{len(subidos) + bool(enlace)} archivo(s) guardado(s)")
    st.rerun()


def url_descarga(fila: dict) -> str:
    """Enlace que descarga el archivo (Drive) o, si no es de Drive, el enlace original."""
    did = id_drive(fila)
    return f"https://drive.google.com/uc?export=download&id={did}" if did else str(fila.get("url", ""))


def url_grande(fila: dict) -> str:
    did = id_drive(fila)
    return drive.url_miniatura(did, 1600) if did else drive_url_directa(fila.get("url", ""))


# Al tocar una foto de la galería se abre en grande dentro del Dashboard, con botón para guardarla.
VISOR_FOTOS_JS = """
<script>
(function () {
  if (window.__saimecVisorFotos) return;
  window.__saimecVisorFotos = true;
  function cerrar() {
    var v = document.getElementById('saimec-visor-foto');
    if (v) v.remove();
    document.removeEventListener('keydown', teclas);
  }
  function teclas(ev) { if (ev.key === 'Escape') cerrar(); }
  function boton(texto, clase) {
    var b = document.createElement('a');
    b.className = 'vf-boton ' + clase; b.textContent = texto; return b;
  }
  document.addEventListener('click', function (ev) {
    var a = ev.target.closest('a.galeria-item[data-grande]');
    if (!a) return;
    ev.preventDefault();
    cerrar();
    var fondo = document.createElement('div');
    fondo.id = 'saimec-visor-foto';
    fondo.className = 'vf-fondo';
    var caja = document.createElement('div'); caja.className = 'vf-caja';
    var img = document.createElement('img');
    img.src = a.dataset.grande; img.alt = a.dataset.titulo || '';
    img.referrerPolicy = 'no-referrer';
    var pie = document.createElement('div'); pie.className = 'vf-pie';
    var t = document.createElement('div'); t.className = 'vf-titulo';
    t.textContent = a.dataset.titulo || '';
    var s = document.createElement('small'); s.textContent = a.dataset.detalle || ''; t.appendChild(s);
    var acciones = document.createElement('div'); acciones.className = 'vf-acciones';
    var guardar = boton('Guardar', 'vf-guardar');
    guardar.href = a.dataset.descarga; guardar.target = '_blank'; guardar.rel = 'noopener';
    guardar.setAttribute('download', a.dataset.titulo || 'foto');
    var cerrarB = boton('Cerrar', 'vf-cerrar'); cerrarB.href = '#';
    cerrarB.addEventListener('click', function (e) { e.preventDefault(); cerrar(); });
    acciones.appendChild(guardar); acciones.appendChild(cerrarB);
    pie.appendChild(t); pie.appendChild(acciones);
    caja.appendChild(img); caja.appendChild(pie); fondo.appendChild(caja);
    fondo.addEventListener('click', function (e) { if (e.target === fondo) cerrar(); });
    document.body.appendChild(fondo);
    document.addEventListener('keydown', teclas);
  }, true);
})();
</script>
"""


def _galeria(df: pd.DataFrame, usuarios: pd.DataFrame) -> None:
    imgs = [f for f in df.to_dict("records") if es_imagen(f)]
    if imgs:
        st.html(VISOR_FOTOS_JS, unsafe_allow_javascript=True)
        html_("<div class='galeria'>" + "".join(
            f"<a class='galeria-item' href='{esc(f['url'])}' target='_blank' rel='noopener' "
            f"data-grande='{esc(url_grande(f))}' data-descarga='{esc(url_descarga(f))}' "
            f"data-titulo='{esc(f['titulo'])}' "
            f"data-detalle='{esc(nombre_de(usuarios, f['usuario']))} · {esc(f['fecha'][:10])}'>"
            f"<img src='{esc(url_imagen(f))}' alt='{esc(f['titulo'])}' loading='lazy' "
            f"referrerpolicy='no-referrer'>"
            f"<span>{esc(f['titulo'])}<small>{esc(nombre_de(usuarios, f['usuario']))} · "
            f"{esc(f['fecha'][:10])}</small></span></a>" for f in imgs) + "</div>")
    otros = df[~df.apply(lambda r: es_imagen(r.to_dict()), axis=1)] if not df.empty else df
    if not otros.empty:
        st.dataframe(pd.DataFrame({
            "Fecha": otros["fecha"], "Título": otros["titulo"],
            "Subió": otros["usuario"].map(lambda x: nombre_de(usuarios, x)),
            "Descripción": otros["descripcion"], "Abrir": otros["url"]}),
            hide_index=True, width="stretch",
            column_config={"Abrir": st.column_config.LinkColumn("Abrir", display_text="Abrir")})


def _eliminar(df: pd.DataFrame, clave: str) -> None:
    u = auth.usuario_actual()
    propios = df if auth.puede("archivos.eliminar_todos") else df[df["usuario"] == u["usuario"]]
    if propios.empty:
        return
    with st.expander("Eliminar un archivo"):
        op = opciones_de(propios["id"], propios["fecha"].str[:10] + " · " + propios["titulo"])
        aid = st.selectbox("Archivo", list(op), format_func=op.get, key=f"del_{clave}")
        st.caption("Se quita del dashboard y se manda a la papelera de Drive (30 días para recuperarlo).")
        if st.button("Eliminar", key=f"btn_del_{clave}"):
            fila = propios[propios["id"] == aid].iloc[0]
            try:
                drive.mandar_a_papelera(fila["drive_id"])
            except drive.ErrorDrive as e:     # si se quitara la fila, nadie encontraría el archivo
                st.error(f"No se eliminó «{fila['titulo']}»: {e}")
                return
            db.eliminar_archivo(aid, u["usuario"])
            st.rerun()


def _barras_mes(df: pd.DataFrame, por: str, colores: dict | None = None) -> None:
    if df.empty:
        g.vacio("Sin archivos todavía.")
        return
    meses = g.ejes_meses(6)
    d = g.por_mes(df, "fecha", 6)
    x = [g.etiqueta_mes(m) for m in meses]
    fig = go.Figure()
    for i, (valor, grupo) in enumerate(d.groupby(por)):
        serie = grupo.groupby("mes").size().reindex(meses, fill_value=0)
        fig.add_bar(x=x, y=serie, name=str(valor),
                    marker_color=(colores or {}).get(valor, g.PALETA[i % len(g.PALETA)]))
    fig.update_layout(barmode="stack")
    fig.update_yaxes(dtick=1)
    g.mostrar(fig, alto=280)


def _barras_horizontales(serie: pd.Series, unidad: str) -> None:
    if serie.empty:
        g.vacio("Sin datos todavía.")
        return
    serie = serie.sort_values().tail(12)
    fig = go.Figure(go.Bar(y=serie.index, x=serie.values, orientation="h", marker_color=g.ROJO,
                           text=serie.values, textposition="outside",
                           hovertemplate="<b>%{y}</b><br>%{x} " + unidad + "<extra></extra>"))
    fig.update_yaxes(showgrid=False)
    fig.update_xaxes(dtick=1)
    g.mostrar(fig, alto=max(240, 38 * len(serie) + 60), leyenda=False)


# ---------------------------------------------------------------------------
# Evidencias de trabajo
# ---------------------------------------------------------------------------
def guardar_evidencia(titulo: str, descripcion: str, proyecto_id: str, evento_id: str,
                      subidos: list, enlace: str, usuario: str) -> int:
    """Guarda la evidencia de un trabajo registrado en Actividad. Sube los archivos a la
    carpeta Evidencias de Drive (o guarda el enlace pegado). Devuelve cuántos guardó.
    No escribe en la bitácora: el trabajo ya quedó registrado ahí."""
    base = {"seccion": SECCION_EVIDENCIA, "descripcion": descripcion, "proyecto_id": proyecto_id,
            "evento_id": evento_id, "carpeta_id": ""}
    if enlace:
        db.registrar_archivo({**base, "titulo": titulo, "nombre_archivo": "", "tipo_mime": "",
                              "drive_id": "", "url": enlace}, usuario, bitacora=False)
    for i, f in enumerate(subidos, start=1):
        res = subidas.guardar(f, drive.CARPETA_EVIDENCIAS)
        db.registrar_archivo({**base, "titulo": titulo if len(subidos) == 1 else f"{titulo} ({i})",
                              "nombre_archivo": f.name, "tipo_mime": res["mime"],
                              "drive_id": res["drive_id"], "url": res["url"]}, usuario,
                             bitacora=False)
    return len(subidos) + (1 if enlace else 0)


def galeria_evidencias() -> None:
    """Pestaña Evidencias de Actividad: gráficas, filtros y galería. Las evidencias se suben
    al registrar un trabajo (pestaña Registrar trabajo)."""
    u = auth.usuario_actual()
    df = _archivos(SECCION_EVIDENCIA)
    usuarios = db.leer_df("Usuarios")
    proy = db.leer_df("Proyectos")
    nombres_proy = opciones_de(proy["id"], proy["nombre"])
    st.caption("Fotos y documentos que se suben al registrar un trabajo. Para agregar una, "
               "ve a **Registrar trabajo**.")

    c1, c2 = st.columns([1.4, 1])
    with c1, tarjeta("ev_mes"):
        g.titulo("Evidencias por mes", "por proyecto")
        _barras_mes(df.assign(proyecto=df["proyecto_id"].map(nombres_proy).fillna("Sin proyecto")),
                    "proyecto")
    with c2, tarjeta("ev_persona"):
        g.titulo("Evidencias por persona")
        _barras_horizontales(df["usuario"].map(lambda x: nombre_de(usuarios, x)).value_counts(),
                             "evidencia(s)")

    st.markdown("### Evidencias subidas")
    c1, c2 = st.columns(2)
    op_u = {"": "Todos"} | opciones_de(usuarios["usuario"], usuarios["nombre"])
    quien = c1.selectbox("Persona", list(op_u), format_func=op_u.get, key="ev_f_u")
    op_fp = {"*": "Todos"} | {"": "Sin proyecto"} | nombres_proy
    filtro_p = c2.selectbox("Proyecto", list(op_fp), format_func=op_fp.get, key="ev_f_p")
    vista = df
    if quien:
        vista = vista[vista["usuario"] == quien]
    if filtro_p != "*":
        vista = vista[vista["proyecto_id"] == filtro_p]
    if vista.empty:
        g.vacio("No hay evidencias con esos filtros.", alto=120)
    else:
        _galeria(vista, usuarios)
    _eliminar(df, "evidencia")
    if not auth.puede("archivos.eliminar_todos") and df[df["usuario"] == u["usuario"]].empty:
        st.caption("Todavía no has subido evidencias.")


# ---------------------------------------------------------------------------
# Fotos de eventos
# ---------------------------------------------------------------------------
def mostrar_fotos() -> None:
    encabezado("Fotos de eventos", "Galería de cada evento del calendario. Cada evento tiene su "
                                   "propia carpeta en Drive.")
    df = _archivos(SECCION_FOTO)
    usuarios = db.leer_df("Usuarios")
    eventos = db.leer_df("Calendario").sort_values("fecha", ascending=False)
    if auth.puede("calendario.gestionar"):
        from vistas.inicio import gestionar_eventos
        gestionar_eventos(auth.usuario_actual()["usuario"], "Crear evento",
                          abierto=eventos.empty)
    if eventos.empty:
        g.vacio("Todavía no hay eventos. " + ("Crea uno arriba para subir sus fotos."
                if auth.puede("calendario.gestionar") else
                "Pide a un Admin o Líder que lo agende."), alto=140)
        return
    nombres_evt = dict(zip(eventos["id"], eventos["fecha"] + " · " + eventos["titulo"]))

    op_evt = opciones_de(nombres_evt, nombres_evt.values())
    eid = st.selectbox("Evento", list(op_evt), format_func=op_evt.get, key="fot_evt")
    with st.expander("Subir fotos de este evento"):
        _formulario_subida("foto", SECCION_FOTO, TIPOS_IMAGEN,
                           lambda: drive.carpeta_seccion(drive.CARPETA_FOTOS, nombres_evt[eid]),
                           {"evento_id": eid}, titulo_por_defecto=nombres_evt[eid].split(" · ", 1)[-1])

    del_evento = df[df["evento_id"] == eid]
    if del_evento.empty:
        g.vacio("Este evento todavía no tiene fotos.", alto=120)
    else:
        _galeria(del_evento, usuarios)

    c1, c2 = st.columns(2)
    with c1, tarjeta("fot_evento"):
        g.titulo("Fotos por evento")
        _barras_horizontales(df["evento_id"].map(lambda x: nombres_evt.get(x, "Evento borrado"))
                             .value_counts(), "foto(s)")
    with c2, tarjeta("fot_mes"):
        g.titulo("Fotos subidas por mes")
        _barras_mes(df.assign(todas="Fotos"), "todas", {"Fotos": g.NEGRO})
    _eliminar(df, "foto")


# ---------------------------------------------------------------------------
# Documentos con carpetas
# ---------------------------------------------------------------------------
def mostrar_documentos() -> None:
    u = auth.usuario_actual()
    encabezado("Documentos", "Archivos de la asociación organizados en carpetas.")
    df = _archivos(SECCION_DOCUMENTO)
    usuarios = db.leer_df("Usuarios")
    carpetas = db.leer_df("Carpetas").sort_values("nombre")

    if auth.puede("archivos.carpetas"):
        with st.expander("Crear carpeta"):
            with st.form("nueva_carpeta", clear_on_submit=True):
                nombre = st.text_input("Nombre de la carpeta *", max_chars=80,
                                       placeholder="ej. Actas de asamblea")
                if st.form_submit_button("Crear carpeta", type="primary"):
                    nombre = nombre.strip()
                    if not nombre:
                        st.warning("Escribe un nombre.")
                    elif nombre.lower() in carpetas["nombre"].str.lower().tolist():
                        st.warning("Ya existe una carpeta con ese nombre.")
                    else:
                        try:
                            did = (drive.crear_carpeta(nombre, drive.carpeta_seccion(
                                drive.CARPETA_DOCUMENTOS)) if drive.configurado() else "")
                        except drive.ErrorDrive as e:
                            st.error(str(e))
                            return
                        db.crear_carpeta(nombre, did, u["usuario"])
                        st.toast(f"Carpeta '{nombre}' creada")
                        st.rerun()

    if carpetas.empty:
        g.vacio("Aún no hay carpetas. Un Admin, Líder o la mesa directiva puede crear la primera.",
                alto=140)
        return

    # Cada carpeta es un botón; la abierta se resalta. Al crear otra, aparece su botón.
    conteo = df["carpeta_id"].value_counts()
    op = dict(zip(carpetas["id"], carpetas["nombre"]))
    if st.session_state.get("doc_carpeta") not in op:
        st.session_state["doc_carpeta"] = next(iter(op))
    cid = st.session_state["doc_carpeta"]
    st.caption("Toca una carpeta para abrirla.")
    por_fila = 4
    lista = carpetas.to_dict("records")
    for i in range(0, len(lista), por_fila):
        cols = st.columns(por_fila)
        for col, c in zip(cols, lista[i:i + por_fila]):
            abierta = c["id"] == cid
            n = int(conteo.get(c["id"], 0))
            with col.container(key=f"carpeta_{'abierta' if abierta else 'cerrada'}_{c['id']}"):
                if st.button(f"**{c['nombre']}**  \n{n} archivo{'s' if n != 1 else ''}",
                             key=f"btn_carpeta_{c['id']}", width="stretch",
                             icon=":material/folder_open:" if abierta else ":material/folder:"):
                    st.session_state["doc_carpeta"] = c["id"]
                    st.rerun()
    fila = carpetas[carpetas["id"] == cid].iloc[0]
    html_(f"<div class='carpeta-abierta-titulo'>Carpeta abierta: <b>{esc(fila['nombre'])}</b></div>")
    if fila["drive_id"]:
        st.link_button("Ver carpeta en Google Drive", drive.url_carpeta(fila["drive_id"]))

    def _carpeta_drive() -> str:
        if fila["drive_id"]:
            return fila["drive_id"]
        return drive.carpeta_seccion(drive.CARPETA_DOCUMENTOS, fila["nombre"])

    with st.expander(f"Subir documento a «{fila['nombre']}»"):
        _formulario_subida("documento", SECCION_DOCUMENTO, TIPOS_DOCUMENTO + TIPOS_IMAGEN,
                           _carpeta_drive, {"carpeta_id": cid})

    en_carpeta = df[df["carpeta_id"] == cid]
    if en_carpeta.empty:
        g.vacio("Esta carpeta está vacía.", alto=110)
    else:
        _galeria(en_carpeta, usuarios)
        with tarjeta("doc_visor"):
            g.titulo("Ver documento", "elige un archivo para ver su contenido")
            ops = opciones_de(en_carpeta["id"], en_carpeta["titulo"] + " · " +
                              en_carpeta["fecha"].str[:10])
            aid = st.selectbox("Archivo", list(ops), format_func=ops.get, key=f"doc_ver_{cid}")
            vista_previa(en_carpeta[en_carpeta["id"] == aid].iloc[0].to_dict())

    with tarjeta("doc_carpetas"):
        g.titulo("Documentos por carpeta")
        _barras_horizontales(df["carpeta_id"].map(op).dropna().value_counts(), "documento(s)")
    _eliminar(df, "documento")
