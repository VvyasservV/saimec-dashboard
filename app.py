"""
app.py · Dashboard de gestión interna de SAIMEC
================================================
Ejecuta:  streamlit run app.py

Flujo:
  1. Carga el CSS personalizado.
  2. Si no hay sesión, muestra el login (auth.py) y se detiene.
  3. Dibuja la barra lateral con el menú filtrado según el rol.
  4. Llama a la vista elegida (carpeta vistas/).
"""
import logging
import uuid

import streamlit as st

from pathlib import Path  # noqa: E402

_ICONO = Path(__file__).with_name("assets") / "logo_negro.png"
st.set_page_config(page_title="SAIMEC",
                   page_icon=str(_ICONO) if _ICONO.exists() else ":material/bolt:",
                   layout="wide", initial_sidebar_state="expanded")

import auth  # noqa: E402  (después de set_page_config)
import alertas  # noqa: E402
import carga  # noqa: E402
import database as db  # noqa: E402
from componentes import (avatar, cargar_css, cerrar_menu_al_elegir, esc, hacer_instalable, html_, logo,  # noqa: E402
                         recorte)
from vistas import (actividad, archivos, avisos, finanzas, horarios, inicio,  # noqa: E402
                    inventario, manual, miembros, proyectos, reportes, usuarios)


def _tema_streamlit_oscuro() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001
        return False


OPCIONES_TEMA = {"Auto": "auto", "Claro": "claro", "Oscuro": "oscuro"}


def _guardar_modo(clave: str = "tema_eleccion") -> None:
    etiqueta = st.session_state.get(clave) or "Auto"
    st.session_state[clave] = etiqueta     # no deja el control sin opción marcada
    for otra in ("tema_eleccion", "tema_login"):    # mantiene iguales los dos selectores
        st.session_state[otra] = etiqueta
    elegido = OPCIONES_TEMA[etiqueta]
    st.session_state["modo_elegido"] = elegido
    if elegido == "auto":
        st.query_params.pop("modo", None)
    else:
        st.query_params["modo"] = elegido


# Tema: Auto (el del celular o la computadora), Claro u Oscuro. Lo elegido se guarda en la
# URL. El cambio visual lo hace el navegador al instante (componentes.MODO_JS); aquí solo
# se decide para las gráficas.
if "modo_elegido" not in st.session_state:
    param = st.query_params.get("modo")
    st.session_state["modo_elegido"] = param if param in ("oscuro", "claro") else "auto"
for _clave in ("tema_eleccion", "tema_login"):
    if _clave not in st.session_state:
        st.session_state[_clave] = next(k for k, v in OPCIONES_TEMA.items()
                                        if v == st.session_state["modo_elegido"])


def selector_tema(clave: str) -> None:
    st.segmented_control("Tema", list(OPCIONES_TEMA), key=clave, on_change=_guardar_modo,
                         args=(clave,), width="stretch",
                         help="Auto usa el modo claro u oscuro de tu celular o computadora.")
if st.session_state["modo_elegido"] == "auto":
    st.session_state["modo_oscuro"] = _tema_streamlit_oscuro()
else:
    st.session_state["modo_oscuro"] = st.session_state["modo_elegido"] == "oscuro"
cargar_css()
hacer_instalable()
pantalla = carga.Carga()
if not st.session_state.get("abierta"):      # primera vez: falta conectar con Google
    con_sesion = "Inventario" if st.query_params.get("item") else "Inicio"
    pantalla.mostrar(con_sesion if st.query_params.get("s") else "Acceso")


def mostrar_error(e: Exception) -> None:
    """Explica los errores conocidos. De los demás solo muestra un código; el detalle queda
    en el registro del servidor."""
    pantalla.quitar()
    if isinstance(e, db.ErrorConfiguracion):
        logging.getLogger("saimec").error("Configuración incompleta: %s", e)
        st.error("Falta configurar la app. Un Admin debe revisar los Secrets "
                 "(ver docs/02_configuracion.md).")
    elif isinstance(e, db.ErrorDatos):
        st.error(str(e))
    else:
        codigo = uuid.uuid4().hex[:6].upper()
        logging.getLogger("saimec.errores").error("Error no previsto %s", codigo, exc_info=e)
        st.error(f"Algo falló. Intenta de nuevo; si sigue, avisa a un Admin con el código "
                 f"**{codigo}**.")


try:
    db.obtener_backend()
except Exception as e:  # noqa: BLE001
    mostrar_error(e)
    st.stop()

# ---------------------------------------------------------------------------
# 1. Login
# ---------------------------------------------------------------------------
def _sin_sesion() -> bool:
    """Muestra el login si nadie ha entrado. Si Google no responde lo explica y conserva la
    página, para intentar de nuevo sin perder lo escrito."""
    try:
        if auth.usuario_actual() or auth.restaurar_sesion():
            return False
        pantalla.quitar()
        auth.pantalla_login()
    except Exception as e:  # noqa: BLE001
        mostrar_error(e)
    return True


sin_sesion = _sin_sesion()
st.session_state["abierta"] = True
if sin_sesion:
    _, _centro, _ = st.columns([1, 1.1, 1])
    with _centro:
        selector_tema("tema_login")
    st.stop()

# Relee la fila del usuario: aplica cambios de rol o de mesa directiva sin
# cerrar sesión, y saca a quien fue desactivado.
if not auth.refrescar_sesion():
    auth.cerrar_sesion()
u = auth.usuario_actual()

# ---------------------------------------------------------------------------
# 2. Menú según rol
# ---------------------------------------------------------------------------
# Íconos Material (no emojis): toman el color y estilo del tema desde styles.css
PAGINAS = {
    ":material/home: Inicio": inicio.mostrar,
    ":material/campaign: Avisos": avisos.mostrar,
    ":material/rocket_launch: Proyectos": proyectos.mostrar,
    ":material/photo_library: Fotos de eventos": archivos.mostrar_fotos,
    ":material/folder: Documentos": archivos.mostrar_documentos,
    ":material/schedule: Horarios": horarios.mostrar,
    ":material/groups: Miembros": miembros.mostrar,
    ":material/inventory_2: Inventario": inventario.mostrar,
    ":material/payments: Finanzas": finanzas.mostrar,
    ":material/monitoring: Actividad": actividad.mostrar,
    ":material/person: Mi perfil": usuarios.mostrar_perfil,
}
if auth.puede("usuarios.gestionar"):
    PAGINAS[":material/admin_panel_settings: Usuarios"] = usuarios.mostrar_admin
PAGINAS[":material/feedback: Reportes"] = reportes.mostrar
PAGINAS[":material/menu_book: Manual de usuario"] = manual.mostrar

# Si la página guardada en sesión ya no existe (p. ej. tras cambiar los nombres), vuelve a Inicio
if st.session_state.get("pagina") not in PAGINAS:
    st.session_state.pop("pagina", None)

# Un QR escaneado (?item=INV-0001) abre directamente Inventario
if st.query_params.get("item") and "pagina" not in st.session_state:
    st.session_state["pagina"] = ":material/inventory_2: Inventario"

with st.sidebar:
    html_(f"<div class='side-logo'>{logo('blanco', 'side-escudo')}{recorte('SAI MEC')}"
          "<small>Gestión interna</small></div>")
    # Debajo del nombre: el rol (la mesa directiva sale como tal) y, si tiene, su cargo
    if auth.es_directiva(u):
        rol_txt = "Mesa directiva" if u["rol"] == "Miembro" else f"{u['rol']} · Mesa directiva"
    else:
        rol_txt = u["rol"]
    cargo = str(u.get("rol_saimec", "") or "").strip()
    cargo_html = f"<br><span class='side-cargo'>{esc(cargo)}</span>" if cargo else ""
    html_(f"<div class='side-usuario'>{avatar(u.get('foto_url', ''), u['nombre'], 'avatar avatar-chico')}"
          f"<div><b>{esc(u['nombre'])}</b><br><small>{esc(rol_txt)}</small>{cargo_html}</div></div>")
    html_("<div class='side-seccion'>Menú</div>")
    pagina = st.radio("Menú", list(PAGINAS), key="pagina", label_visibility="collapsed")
    cerrar_menu_al_elegir()
    st.divider()
    if st.button("Actualizar datos", width="stretch",
                 help="Vuelve a leer Google Sheets (la caché se refresca sola cada minuto)."):
        db.invalidar_cache()
        st.session_state.pop("seccion_vista", None)      # vuelve a mostrar la carga
        st.rerun()
    selector_tema("tema_eleccion")
    if st.button("Cerrar sesión", width="stretch"):
        auth.cerrar_sesion()
    if db.modo_demo():
        st.warning("Modo demo: los datos son de ejemplo y se borran al reiniciar.")

# Al entrar a una sección cuyos datos hay que pedir a Google se ve su silueta. Sin cambiar de
# sección no: taparía lo que la persona está viendo.
seccion = pagina.split(": ", 1)[1]
es_nueva = st.session_state.get("seccion_vista") != seccion
faltan = carga.por_leer(seccion) if es_nueva else []
if faltan:
    pantalla.mostrar(seccion)
else:
    pantalla.quitar()

# Alertas nuevas (agotados, proyectos por vencer o vencidos) a Discord, una sola vez cada una.
# Se revisa como mucho cada 10 minutos y nunca detiene la página.
alertas.revisar()

# ---------------------------------------------------------------------------
# 3. Vista elegida (errores de Google se muestran sin tumbar toda la app)
# ---------------------------------------------------------------------------
try:
    for pestana in faltan:
        db.leer_df(pestana)
    if es_nueva:
        pantalla.cambiar()
    st.session_state["seccion_vista"] = seccion
    PAGINAS[pagina]()
except Exception as e:  # noqa: BLE001
    mostrar_error(e)
