"""
auth.py
=======
Inicio de sesión (bcrypt) y control de permisos por rol (RBAC).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import re
import time

import bcrypt
import streamlit as st

import database as db
from config import _secretos, secreto
from esquema import DIRECTIVA_APROBADA, DIRECTIVA_SOLICITADA, ROL_ADMIN, ROL_LIDER, ROL_MIEMBRO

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
    # Finanzas: solo Admin y mesa directiva APROBADA ven saldos y movimientos.
    # Cualquiera puede reportar un gasto que hizo, sin ver los de los demás.
    "finanzas.ver": {ROL_ADMIN},
    "finanzas.registrar_egreso": TODOS,
    "finanzas.registrar_ingreso": {ROL_ADMIN},
    "finanzas.eliminar": {ROL_ADMIN},
    # Avisos, horarios y archivos
    "avisos.publicar": {ROL_ADMIN, ROL_LIDER},
    "avisos.eliminar_todos": {ROL_ADMIN},
    "archivos.subir": TODOS,
    "archivos.carpetas": {ROL_ADMIN, ROL_LIDER},
    "archivos.eliminar_todos": {ROL_ADMIN},
    "discord.recordatorio": {ROL_ADMIN, ROL_LIDER},
    # Calendario
    "calendario.gestionar": {ROL_ADMIN, ROL_LIDER},
    # Actividad
    "actividad.ver_todos": {ROL_ADMIN, ROL_LIDER},
    # Usuarios
    "usuarios.gestionar": {ROL_ADMIN},
    # Reportes de problemas, bugs y sugerencias: todos envían, el Admin los atiende
    "reportes.enviar": TODOS,
    "reportes.gestionar": {ROL_ADMIN},
}

# Permisos que se suman cuando el Admin aprueba a alguien como mesa directiva.
# Tiene casi todo lo del Admin, menos administrar usuarios y atender la bandeja de reportes.
PERMISOS_DIRECTIVA = {
    "proyectos.crear", "proyectos.eliminar", "proyectos.editar_todos", "proyectos.presupuesto",
    "postits.crear", "postits.moderar",
    "inventario.gestionar", "inventario.prestar",
    "finanzas.ver", "finanzas.registrar_egreso", "finanzas.registrar_ingreso", "finanzas.eliminar",
    "avisos.publicar", "avisos.eliminar_todos",
    "archivos.subir", "archivos.carpetas", "archivos.eliminar_todos",
    "discord.recordatorio", "calendario.gestionar", "actividad.ver_todos",
    "reportes.enviar",
}

MAX_INTENTOS = 5
BLOQUEO_SEG = 60
MAX_BYTES_CONTRASENA = 72
MAX_REGISTROS_SESION = 1
PATRON_USUARIO = re.compile(r"^[a-z0-9._-]{3,30}$")
PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DURACION_SESION = 30 * 24 * 3600      # la sesión aguanta recargar la página 30 días
PARAM_SESION = "s"


# ---------------------------------------------------------------------------
# Contraseñas
# ---------------------------------------------------------------------------
def error_contrasena(password: str) -> str | None:
    """Mensaje si la contraseña no sirve, o None. bcrypt acepta hasta 72 bytes."""
    if len(password) < 8:
        return "La contraseña debe tener al menos 8 caracteres."
    if len(password.encode("utf-8")) > MAX_BYTES_CONTRASENA:
        return ("La contraseña es demasiado larga: usa como máximo 72 caracteres. "
                "Los acentos, la ñ y los emojis ocupan más de uno.")
    return None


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


def es_directiva(u: dict | None = None) -> bool:
    """True si el Admin ya aprobó a la persona como mesa directiva."""
    u = u if u is not None else usuario_actual()
    return bool(u) and str(u.get("directiva", "")).strip() == DIRECTIVA_APROBADA


def puede(permiso: str) -> bool:
    u = usuario_actual()
    if not u:
        return False
    if u.get("rol") in PERMISOS.get(permiso, set()):
        return True
    return permiso in PERMISOS_DIRECTIVA and es_directiva(u)


def refrescar_sesion() -> bool:
    """Vuelve a leer la fila del usuario (caché de 1 min) para que un cambio de
    rol, una aprobación de mesa directiva o una desactivación se apliquen sin
    cerrar sesión. Devuelve False si la cuenta ya no existe o está inactiva."""
    u = usuario_actual()
    if not u:
        return False
    try:
        fila = db.obtener_usuario(u["usuario"])
    except Exception:  # noqa: BLE001  (p. ej. límite de Google): conserva la sesión
        return True
    if not fila or not db.es_verdadero(fila.get("activo", "TRUE")):
        return False
    fila = dict(fila)
    fila.pop("password_hash", None)
    st.session_state["usuario"] = fila
    return True


def puede_editar_proyecto(proyecto: dict) -> bool:
    """Admin edita cualquiera; un Líder solo los proyectos que lidera."""
    u = usuario_actual()
    if not u:
        return False
    if puede("proyectos.editar_todos"):
        return True
    return u["rol"] == ROL_LIDER and proyecto.get("lider") == u["usuario"]


# ---------------------------------------------------------------------------
# Sesión que sobrevive a recargar la página
# ---------------------------------------------------------------------------
# Streamlit borra st.session_state al recargar. Para no sacar al usuario, al entrar
# se pone en la URL un pase firmado (?s=...). Lleva el usuario y la fecha en que vence,
# firmado con HMAC usando una clave secreta del servidor y un pedazo del hash de la
# contraseña: si alguien lo altera, si vence o si la persona cambia su contraseña,
# deja de servir. Cerrar sesión lo quita de la URL.
def _clave_firma() -> bytes:
    propia = secreto("app", "clave_sesion")
    if propia:
        return str(propia).encode()
    secretos = _secretos()
    if secretos:          # deriva una clave de los secretos del despliegue (no se publican)
        return hashlib.sha256(json.dumps(secretos, sort_keys=True, default=str).encode()).digest()
    return b"saimec-modo-demo"


def _firma(usuario: str, vence: int, password_hash: str) -> str:
    msg = f"{usuario}|{vence}|{password_hash[-20:]}".encode()
    return hmac.new(_clave_firma(), msg, hashlib.sha256).hexdigest()[:40]


def crear_pase(usuario: str, password_hash: str, ahora_: float | None = None) -> str:
    vence = int((ahora_ or time.time()) + DURACION_SESION)
    cuerpo = base64.urlsafe_b64encode(f"{usuario}|{vence}".encode()).decode().rstrip("=")
    return f"{cuerpo}.{_firma(usuario, vence, password_hash)}"


def leer_pase(pase: str, ahora_: float | None = None) -> dict | None:
    """Devuelve la fila del usuario si el pase es válido; si no, None."""
    try:
        cuerpo, firma = str(pase).split(".", 1)
        relleno = "=" * (-len(cuerpo) % 4)
        usuario, vence = base64.urlsafe_b64decode(cuerpo + relleno).decode().split("|")
        vence = int(vence)
    except Exception:  # noqa: BLE001
        return None
    if vence < (ahora_ or time.time()):
        return None
    fila = db.obtener_usuario(usuario)
    if not fila or not db.es_verdadero(fila.get("activo", "TRUE")):
        return None
    esperada = _firma(fila["usuario"], vence, str(fila.get("password_hash", "")))
    if not hmac.compare_digest(firma, esperada):
        return None
    return fila


def restaurar_sesion() -> bool:
    """Si la URL trae un pase válido, vuelve a abrir la sesión sin pedir contraseña."""
    pase = st.query_params.get(PARAM_SESION)
    if not pase:
        return False
    fila = leer_pase(pase)
    if not fila:
        del st.query_params[PARAM_SESION]
        return False
    fila = dict(fila)
    fila.pop("password_hash", None)
    st.session_state["usuario"] = fila
    return True


def cerrar_sesion() -> None:
    for clave in list(st.session_state.keys()):
        del st.session_state[clave]
    if PARAM_SESION in st.query_params:
        del st.query_params[PARAM_SESION]
    st.rerun()


def pantalla_login() -> None:
    """Pantalla de acceso con dos pestañas: iniciar sesión y crear cuenta."""
    from componentes import logo, recorte
    st.markdown(f"<div class='login-marca'>{logo('negro', 'login-escudo')}{recorte('SAI MEC')}"
                "<div class='login-sub'>Dashboard de gestión interna</div></div>",
                unsafe_allow_html=True)

    _, centro, _ = st.columns([1, 1.1, 1])
    with centro:
        entrar, registrarse = st.tabs(["Iniciar sesión", "Crear cuenta"])
        with entrar:
            _formulario_login()
        with registrarse:
            _formulario_registro()


@st.fragment(run_every=1)
def _cuenta_regresiva(clave: str) -> None:
    """Muestra los segundos que faltan y se redibuja cada segundo.
    Antes el mensaje se pintaba una sola vez y se quedaba congelado; ahora el
    fragmento se actualiza solo y, al llegar a cero, recarga la app para volver
    a mostrar el formulario."""
    restante = math.ceil(st.session_state.get(clave, 0) - time.time())
    if restante <= 0:
        st.session_state.pop(clave, None)
        st.rerun(scope="app")
    st.error(f"Demasiados intentos. Podrás intentarlo de nuevo en {restante} s.")


def _formulario_login() -> None:
    if time.time() < st.session_state.get("bloqueado_hasta", 0):
        _cuenta_regresiva("bloqueado_hasta")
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
    error = motivo_rechazo(fila, password)
    if error is None:
        _iniciar_sesion(fila)

    intentos = st.session_state.get("intentos", 0) + 1
    st.session_state["intentos"] = intentos
    if intentos >= MAX_INTENTOS:
        st.session_state["bloqueado_hasta"] = time.time() + BLOQUEO_SEG
        st.session_state["intentos"] = 0
        st.rerun()
    quedan = MAX_INTENTOS - intentos
    st.error(f"{error} Te quedan {quedan} intento{'s' if quedan != 1 else ''}.")


def motivo_rechazo(fila: dict | None, password: str) -> str | None:
    """Dice exactamente qué falló al iniciar sesión (None = todo bien)."""
    if not fila:
        return "Ese usuario no existe. Revisa cómo lo escribiste."
    if not verificar(password, fila.get("password_hash", "")):
        return "La contraseña es incorrecta."
    if not db.es_verdadero(fila.get("activo", "TRUE")):
        return "Tu cuenta está desactivada. Pídele a un Admin que la active."
    return None


def _iniciar_sesion(fila: dict) -> None:
    fila = dict(fila)
    st.query_params[PARAM_SESION] = crear_pase(fila["usuario"], str(fila.get("password_hash", "")))
    fila.pop("password_hash", None)       # nunca guardes el hash en sesión
    st.session_state["usuario"] = fila
    st.session_state.pop("intentos", None)
    st.rerun()


def validar_registro(datos: dict, password: str, repetir: str) -> str | None:
    """Devuelve el mensaje de error, o None si los datos son válidos."""
    if not datos["nombre"]:
        return "Escribe tu nombre completo."
    if not PATRON_USUARIO.match(datos["usuario"]):
        return "Usuario inválido: 3 a 30 caracteres, solo minúsculas, números, '.', '_' o '-'."
    if datos["email"] and not PATRON_EMAIL.match(datos["email"]):
        return "El correo no tiene un formato válido (ej. ana@correo.com)."
    if error := error_contrasena(password):
        return error
    if password != repetir:
        return "Las contraseñas no coinciden."
    db.invalidar_cache("Usuarios")            # lectura fresca para no duplicar usuarios
    if db.obtener_usuario(datos["usuario"]):
        return "Ese usuario ya existe. Elige otro."
    return None


def registrar_cuenta(datos: dict, password: str) -> dict:
    """Crea la cuenta. El rol SIEMPRE es Miembro, sin importar lo que llegue en `datos`."""
    fila = {"usuario": datos["usuario"], "nombre": datos["nombre"], "email": datos["email"],
            "telefono": datos.get("telefono", ""), "carrera": datos.get("carrera", ""),
            "foto_url": datos.get("foto_url", ""), "rol_saimec": "",
            "rol": ROL_MIEMBRO, "activo": True, "password_hash": hashear(password),
            # Solo se puede PEDIR; nunca se crea ya aprobada
            "directiva": DIRECTIVA_SOLICITADA if datos.get("directiva") else ""}
    db.crear_usuario(fila, fila["usuario"], descripcion="Se registró por su cuenta (Miembro)")
    if fila["directiva"]:
        db.solicitud_directiva_creada(fila["usuario"], fila["nombre"])
    return fila


def _formulario_registro() -> None:
    """Auto-registro: la cuenta SIEMPRE se crea con rol Miembro; un Admin cambia el rol
    después en Usuarios. Si en secrets existe [app] codigo_registro, se pide ese código."""
    from config import secreto

    if st.session_state.get("registros", 0) >= MAX_REGISTROS_SESION:
        st.warning("Ya creaste una cuenta desde este navegador. Inicia sesión con ella.")
        return
    if time.time() < st.session_state.get("registro_bloqueado_hasta", 0):
        _cuenta_regresiva("registro_bloqueado_hasta")
        return

    codigo_requerido = str(secreto("app", "codigo_registro", "") or "").strip()
    st.caption("Tu cuenta se crea con rol **Miembro**. Si necesitas otro rol, pídeselo a un Admin.")
    with st.form("registro"):
        nombre = st.text_input("Nombre completo *", placeholder="ej. Ana López García")
        c1, c2 = st.columns(2)
        usuario = c1.text_input("Usuario *", placeholder="ana.lopez",
                                help="3 a 30 caracteres: minúsculas, números, punto, guion o guion bajo.")
        email = c2.text_input("Correo", placeholder="ana@correo.com")
        c3, c4 = st.columns(2)
        carrera = c3.text_input("Carrera / especialidad", placeholder="ej. Ing. Mecatrónica")
        telefono = c4.text_input("Teléfono / WhatsApp", placeholder="5215512345678")
        import subidas
        foto = subidas.campo_foto("Foto de perfil (opcional, desde tu celular o computadora)",
                                  "", "registro_foto")
        c5, c6 = st.columns(2)
        password = c5.text_input("Contraseña *", type="password", help="Mínimo 8 caracteres.")
        repetir = c6.text_input("Repite la contraseña *", type="password")
        pide_directiva = st.checkbox(
            "Soy de la mesa directiva",
            help="Tu solicitud queda pendiente: verás finanzas cuando un Admin la apruebe.")
        codigo = (st.text_input("Código de registro *", type="password",
                                help="Te lo da la mesa directiva de SAIMEC.")
                  if codigo_requerido else "")
        enviar = st.form_submit_button("Crear cuenta", width="stretch", type="primary")

    if not enviar:
        return
    datos = {"usuario": re.sub(r"\s+", "", usuario).lower(), "nombre": nombre.strip(),
             "email": email.strip(), "carrera": carrera.strip(),
             "telefono": re.sub(r"\D", "", telefono), "foto_url": "",
             "directiva": DIRECTIVA_SOLICITADA if pide_directiva else ""}
    if codigo_requerido and codigo.strip() != codigo_requerido:
        error = "El código de registro no es correcto."
    else:
        error = validar_registro(datos, password, repetir)
    if error:
        intentos = st.session_state.get("registro_intentos", 0) + 1
        st.session_state["registro_intentos"] = intentos
        if intentos >= MAX_INTENTOS:
            st.session_state["registro_bloqueado_hasta"] = time.time() + BLOQUEO_SEG
            st.session_state["registro_intentos"] = 0
        st.error(error)
        return

    import drive
    import subidas
    try:
        datos["foto_url"] = subidas.foto_final(foto, "", drive.CARPETA_PERFILES)
    except subidas.ErrorSubida as e:
        st.error(f"{e} Puedes crear la cuenta sin foto y subirla después en Mi perfil.")
        return
    fila = registrar_cuenta(datos, password)
    st.session_state["registros"] = st.session_state.get("registros", 0) + 1
    st.session_state.pop("registro_intentos", None)
    st.toast("Cuenta creada. ¡Bienvenido a SAIMEC!")
    _iniciar_sesion(db.obtener_usuario(fila["usuario"]) or {**fila, "activo": "TRUE"})