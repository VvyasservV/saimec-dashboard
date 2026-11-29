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
import streamlit as st

from pathlib import Path  # noqa: E402

_ICONO = Path(__file__).with_name("assets") / "logo_negro.png"
st.set_page_config(page_title="SAIMEC · Dashboard",
                   page_icon=str(_ICONO) if _ICONO.exists() else ":material/bolt:",
                   layout="wide", initial_sidebar_state="expanded")

import auth  # noqa: E402  (después de set_page_config)
import database as db  # noqa: E402
from componentes import (avatar, cargar_css, esc, hacer_instalable, html_, logo,  # noqa: E402
                         recorte)
from vistas import (actividad, archivos, avisos, finanzas, horarios, inicio,  # noqa: E402
                    inventario, manual, miembros, proyectos, usuarios)


def _tema_streamlit_oscuro() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001
        return False


def _guardar_modo() -> None:
    elegido = "oscuro" if st.session_state["modo_oscuro"] else "claro"
    st.session_state["modo_elegido"] = elegido
    st.query_params["modo"] = elegido


# Modo oscuro: lo elegido con el interruptor (se guarda en la URL) o, si nadie eligió,
# el tema del celular o la computadora. El cambio visual lo hace el navegador al instante
# (componentes.MODO_JS); aquí solo se decide para las gráficas.
if "modo_elegido" not in st.session_state:
    param = st.query_params.get("modo")
    st.session_state["modo_elegido"] = param if param in ("oscuro", "claro") else "auto"
if st.session_state["modo_elegido"] == "auto":
    st.session_state["modo_oscuro"] = _tema_streamlit_oscuro()
else:
    st.session_state["modo_oscuro"] = st.session_state["modo_elegido"] == "oscuro"
cargar_css()
hacer_instalable()

# ---------------------------------------------------------------------------
# 1. Login
# ---------------------------------------------------------------------------
if not auth.usuario_actual() and not auth.restaurar_sesion():
    auth.pantalla_login()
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
    rol_txt = u["rol"] + (" · Mesa directiva" if auth.es_directiva(u) else "")
    html_(f"<div class='side-usuario'>{avatar(u.get('foto_url', ''), u['nombre'], 'avatar avatar-chico')}"
          f"<div><b>{esc(u['nombre'])}</b><br><small>{esc(rol_txt)}</small></div></div>")
    html_("<div class='side-seccion'>Menú</div>")
    pagina = st.radio("Menú", list(PAGINAS), key="pagina", label_visibility="collapsed")
    st.divider()
    if st.button("Actualizar datos", width="stretch",
                 help="Vuelve a leer Google Sheets (la caché se refresca sola cada minuto)."):
        db.invalidar_cache()
        st.rerun()
    st.toggle("Modo oscuro", key="modo_oscuro", on_change=_guardar_modo)
    if st.button("Cerrar sesión", width="stretch"):
        auth.cerrar_sesion()
    if db.modo_demo():
        st.warning("Modo demo: los datos son de ejemplo y se borran al reiniciar.")

# ---------------------------------------------------------------------------
# 3. Vista elegida (errores de Google se muestran sin tumbar toda la app)
# ---------------------------------------------------------------------------
try:
    PAGINAS[pagina]()
except Exception as e:  # noqa: BLE001
    nombre = type(e).__name__
    if "APIError" in nombre or "429" in str(e):
        st.error("Google Sheets está ocupado o rechazó la petición. Espera unos segundos y "
                 "presiona **Actualizar datos**.")
    elif "WorksheetNotFound" in nombre:
        st.error(f"Falta una pestaña en el Google Sheet: **{e}**. Corre "
                 "`python inicializar_hojas.py` para crearlas.")
    else:
        raise
