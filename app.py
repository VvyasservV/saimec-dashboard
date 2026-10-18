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

st.set_page_config(page_title="SAIMEC · Dashboard", page_icon="⚙", layout="wide",
                   initial_sidebar_state="expanded")

import auth  # noqa: E402  (después de set_page_config)
import database as db  # noqa: E402
from componentes import avatar, cargar_css, esc, html_, recorte  # noqa: E402
from vistas import actividad, finanzas, inicio, inventario, miembros, proyectos, usuarios  # noqa: E402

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
PAGINAS = {
    "🏠 Inicio": inicio.mostrar,
    "🚀 Proyectos": proyectos.mostrar,
    "👥 Miembros": miembros.mostrar,
    "📦 Inventario": inventario.mostrar,
    "💰 Finanzas": finanzas.mostrar,
    "🚦 Actividad": actividad.mostrar,
    "🙍 Mi perfil": usuarios.mostrar_perfil,
}
if auth.puede("usuarios.gestionar"):
    PAGINAS["🛡️ Usuarios"] = usuarios.mostrar_admin

# Un QR escaneado (?item=INV-0001) abre directamente Inventario
if st.query_params.get("item") and "pagina" not in st.session_state:
    st.session_state["pagina"] = "📦 Inventario"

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
