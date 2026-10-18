"""
auth.py
=======
Inicio de sesión (bcrypt) y control de permisos por rol (RBAC).
"""
from __future__ import annotations

import time

import bcrypt
import streamlit as st

import database as db
from esquema import ROL_ADMIN, ROL_LIDER, ROL_MIEMBRO

TODOS = {ROL_ADMIN, ROL_LIDER, ROL_MIEMBRO}

# Mapa de permisos: acción -> roles que pueden realizarla
PERMISOS: dict[str, set[str]] = {
    # Proyectos
    "proyectos.crear": {ROL_ADMIN, ROL_LIDER},
    "proyectos.eliminar": {ROL_ADMIN},
    "proyectos.editar_todos": {ROL_ADMIN},        # el Líder solo edita los suyos
    "proyectos.presupuesto": {ROL_ADMIN},
    "postits.crear": TODOS,
    "postits.moderar": {ROL_ADMIN},               # borrar post-its ajenos
    # Inventario
    "inventario.gestionar": {ROL_ADMIN},          # agregar / borrar / editar
    "inventario.prestar": TODOS,
    "inventario.ver_prestamos_todos": {ROL_ADMIN, ROL_LIDER},
    # Finanzas
    "finanzas.registrar_egreso": TODOS,
    "finanzas.registrar_ingreso": {ROL_ADMIN},
    "finanzas.eliminar": {ROL_ADMIN},
    # Calendario
    "calendario.gestionar": {ROL_ADMIN, ROL_LIDER},
    # Actividad
    "actividad.ver_todos": {ROL_ADMIN, ROL_LIDER},
    # Usuarios
    "usuarios.gestionar": {ROL_ADMIN},
}

MAX_INTENTOS = 5
BLOQUEO_SEG = 60


# ---------------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------------
def hashear(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verificar(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):  # hash vacío o con formato inválido
        return False


# ---------------------------------------------------------------------------
# Sesión
# ---------------------------------------------------------------------------
def usuario_actual() -> dict | None:
    return st.session_state.get("usuario")


def puede(permiso: str) -> bool:
    u = usuario_actual()
    return bool(u) and u.get("rol") in PERMISOS.get(permiso, set())


def puede_editar_proyecto(proyecto: dict) -> bool:
    """Admin edita cualquiera; un Líder solo los proyectos que lidera."""
    u = usuario_actual()
    if not u:
        return False
    if puede("proyectos.editar_todos"):
        return True
    return u["rol"] == ROL_LIDER and proyecto.get("lider") == u["usuario"]


def cerrar_sesion() -> None:
    for clave in list(st.session_state.keys()):
        del st.session_state[clave]
    st.rerun()


def pantalla_login() -> None:
    """Dibuja el formulario de acceso y, si es correcto, guarda al usuario en sesión."""
    from componentes import recorte
    st.markdown(f"<div class='login-marca'>{recorte('SAI MEC')}"
                "<div class='login-sub'>Dashboard de gestión interna</div></div>",
                unsafe_allow_html=True)

    _, centro, _ = st.columns([1, 1.1, 1])
    with centro:
        bloqueado_hasta = st.session_state.get("bloqueado_hasta", 0)
        if time.time() < bloqueado_hasta:
            st.error(f"Demasiados intentos. Espera {int(bloqueado_hasta - time.time())} s.")
            return

        with st.form("login"):
            usuario = st.text_input("Usuario", placeholder="ej. ana.lopez")
            password = st.text_input("Contraseña", type="password")
            entrar = st.form_submit_button("Entrar", width="stretch", type="primary")

        if db.modo_demo():
            st.info("**Modo demo** (sin Google Sheets). Prueba con "
                    "`admin / admin123`, `lider / lider123` o `miembro / miembro123`.")

        if not entrar:
            return
        if not usuario or not password:
            st.warning("Escribe tu usuario y contraseña.")
            return

        fila = db.obtener_usuario(usuario)
        if fila and db.es_verdadero(fila.get("activo", "TRUE")) and \
                verificar(password, fila.get("password_hash", "")):
            fila.pop("password_hash", None)       # nunca guardes el hash en sesión
            st.session_state["usuario"] = fila
            st.session_state.pop("intentos", None)
            st.rerun()

        intentos = st.session_state.get("intentos", 0) + 1
        st.session_state["intentos"] = intentos
        if intentos >= MAX_INTENTOS:
            st.session_state["bloqueado_hasta"] = time.time() + BLOQUEO_SEG
            st.session_state["intentos"] = 0
        # Mensaje genérico: no revela si el usuario existe
        st.error("Usuario o contraseña incorrectos, o cuenta desactivada.")
