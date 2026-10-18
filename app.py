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

st.set_page_config(page_title="SAIMEC · Dashboard", page_icon=":material/bolt:", layout="wide",
                   initial_sidebar_state="expanded")

import auth  # noqa: E402  (después de set_page_config)
import database as db  # noqa: E402
from componentes import avatar, cargar_css, esc, html_, recorte  # noqa: E402
from vistas import actividad, finanzas, inicio, inventario, manual, miembros, proyectos, usuarios  # noqa: E402

cargar_css()

# ---------------------------------------------------------------------------
# 1. Login
# ---------------------------------------------------------------------------
if not auth.usuario_actual():
    auth.pantalla_login()
    st.stop()

u = auth.usuario_actual()

# ---------------------------------------------------------------------------
# 2. Menú según rol
# ---------------------------------------------------------------------------
# Íconos Material (no emojis): toman el color y estilo del tema desde styles.css
PAGINAS = {
    ":material/home: Inicio": inicio.mostrar,
    ":material/rocket_launch: Proyectos": proyectos.mostrar,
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
    html_(f"<div class='side-logo'>{recorte('SAI MEC')}<small>Gestión interna</small></div>")
    html_(f"<div class='side-usuario'>{avatar(u.get('foto_url', ''), u['nombre'], 'avatar avatar-chico')}"
          f"<div><b>{esc(u['nombre'])}</b><br><small>{esc(u['rol'])}</small></div></div>")
    html_("<div class='side-seccion'>Menú</div>")
    pagina = st.radio("Menú", list(PAGINAS), key="pagina", label_visibility="collapsed")
    st.divider()
    if st.button("Actualizar datos", width="stretch",
                 help="Vuelve a leer Google Sheets (la caché se refresca sola cada minuto)."):
        db.invalidar_cache()
        st.rerun()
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
