"""
auth.py
=======
Inicio de sesión (bcrypt) y control de permisos por rol (RBAC).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import math
import re
import threading
import time

import bcrypt
import streamlit as st

import database as db
from config import secreto
from esquema import (CUENTA_PENDIENTE, DIRECTIVA_APROBADA, DIRECTIVA_SOLICITADA, ROL_ADMIN,
                     ROL_LIDER, ROL_MIEMBRO)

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
BLOQUEO_SEG = 60                      # primera espera; se duplica con cada bloqueo seguido
BLOQUEO_MAX_SEG = 15 * 60             # con tope, para que nadie deje fuera a otra persona
OLVIDAR_INTENTOS_SEG = 3600
# Hash de una contraseña al azar que nadie conoce. Se compara cuando el usuario no
# existe, para que la respuesta tarde lo mismo que con una contraseña equivocada.
HASH_SIN_CUENTA = "$2b$12$/NgefmMY.taGdCrk5qVmIOmYQ7HdcAvgE4.INUkcdAAUtOUrPbrI6"
MAX_BYTES_CONTRASENA = 72
MAX_REGISTROS_SESION = 1
PATRON_USUARIO = re.compile(r"^[a-z0-9._-]{3,30}$")
PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DURACION_SESION = 30 * 24 * 3600      # la sesión aguanta recargar la página 30 días
PARAM_SESION = "s"
ETIQUETA_TELEFONO = "Mostrar mi teléfono a los miembros"
AYUDA_TELEFONO = ("Si la dejas apagada, tu número solo lo ven los Admin. Puedes cambiarlo cuando "
                  "quieras en Mi perfil.")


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
    if st.session_state.get("huella_clave") != _huella(fila):    # le cambiaron la contraseña
        return False
    _abrir_sesion(fila)
    return True


def _huella(fila: dict) -> str:
    """Resumen corto del hash: sirve para notar que cambió sin guardar el hash en la sesión."""
    return hashlib.sha256(str(fila.get("password_hash", "")).encode()).hexdigest()[:16]


def _abrir_sesion(fila: dict) -> None:
    st.session_state["huella_clave"] = _huella(fila)
    st.session_state["usuario"] = {k: v for k, v in fila.items() if k != "password_hash"}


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
    # Sin clave propia se deriva solo de la llave de Google: cambiar otro secreto no saca a nadie
    llave = (db._credenciales() or {}).get("private_key")
    if llave:
        return hashlib.sha256(f"saimec-sesion|{llave}".encode()).digest()
    if db.modo_demo():
        return b"saimec-modo-demo"
    raise db.ErrorConfiguracion("Falta una llave para firmar las sesiones")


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
    _abrir_sesion(fila)
    return True


def renovar_sesion() -> None:
    """Tras cambiar tu propia contraseña: el pase anterior ya no sirve, así que pone otro."""
    fila = db.obtener_usuario(usuario_actual()["usuario"])
    _abrir_sesion(fila)
    st.query_params[PARAM_SESION] = crear_pase(fila["usuario"], str(fila["password_hash"]))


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


@st.cache_resource
def _intentos() -> dict[str, dict]:
    """Intentos de entrar por usuario. Lo comparten todas las sesiones."""
    return {}


@st.cache_resource
def _candado_intentos() -> threading.Lock:
    return threading.Lock()


def _llave_intentos(usuario: str) -> str:
    return usuario.strip().lower()[:64]


def reservar_intento(usuario: str, ahora_: float | None = None) -> int:
    """Cuenta un intento y devuelve 0, o los segundos que faltan si está bloqueado.

    Se cuenta ANTES de revisar la contraseña: así, muchos intentos a la vez no pasan
    del límite. Cada MAX_INTENTOS seguidos se bloquea, y la espera se duplica con tope."""
    t = time.time() if ahora_ is None else ahora_
    llave, todos = _llave_intentos(usuario), _intentos()
    with _candado_intentos():
        for k in [k for k, v in todos.items() if t - max(v["visto"], v["hasta"]) > OLVIDAR_INTENTOS_SEG]:
            del todos[k]
        dato = todos.setdefault(llave, {"n": 0, "hasta": 0.0, "visto": t})
        if t < dato["hasta"]:
            return math.ceil(dato["hasta"] - t)
        dato["n"] += 1
        dato["visto"] = t
        if dato["n"] % MAX_INTENTOS == 0:
            bloqueos = dato["n"] // MAX_INTENTOS
            dato["hasta"] = t + min(BLOQUEO_SEG * 2 ** min(bloqueos - 1, 10), BLOQUEO_MAX_SEG)
        return 0


def _olvidar_intentos(usuario: str) -> None:
    with _candado_intentos():
        _intentos().pop(_llave_intentos(usuario), None)


def _estado_intentos(usuario: str) -> tuple[int, float]:
    """(intentos que quedan antes del bloqueo, hasta cuándo está bloqueado)"""
    with _candado_intentos():
        dato = _intentos().get(_llave_intentos(usuario), {"n": 0, "hasta": 0.0})
        return MAX_INTENTOS - dato["n"] % MAX_INTENTOS, dato["hasta"]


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

    with st.spinner("Entrando…"):
        _intentar_entrar(usuario, password)


def _intentar_entrar(usuario: str, password: str) -> None:
    fila = db.obtener_usuario(usuario)
    if espera := reservar_intento(usuario):
        st.session_state["bloqueado_hasta"] = time.time() + espera
        st.rerun()
    error = motivo_rechazo(fila, password)
    if error != NO_COINCIDE:          # la contraseña era la suya
        _olvidar_intentos(usuario)
        if error is None:
            _iniciar_sesion(fila)
        st.warning(error)
        return

    quedan, hasta = _estado_intentos(usuario)
    if time.time() < hasta:
        st.session_state["bloqueado_hasta"] = hasta
        st.rerun()
    st.error(f"{error} Te quedan {quedan} intento{'s' if quedan != 1 else ''}.")


NO_COINCIDE = "Usuario o contraseña incorrectos."


def motivo_rechazo(fila: dict | None, password: str) -> str | None:
    """Por qué no puede entrar (None = todo bien). No dice si el usuario existe, y solo
    habla del estado de la cuenta a quien ya escribió bien su contraseña."""
    if not verificar(password, (fila or {}).get("password_hash") or HASH_SIN_CUENTA) or not fila:
        return NO_COINCIDE
    if str(fila.get("activo", "")).strip().upper() == CUENTA_PENDIENTE:
        return "Tu cuenta está pendiente. Un Admin debe aprobarla antes de que puedas entrar."
    if not db.es_verdadero(fila.get("activo", "TRUE")):
        return "Tu cuenta está desactivada. Pídele a un Admin que la active."
    return None


def _iniciar_sesion(fila: dict) -> None:
    st.query_params[PARAM_SESION] = crear_pase(fila["usuario"], str(fila.get("password_hash", "")))
    _abrir_sesion(fila)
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
    """Crea la cuenta sin acceso hasta que un Admin la apruebe. El rol SIEMPRE es Miembro,
    sin importar lo que llegue en `datos`."""
    fila = {"usuario": datos["usuario"], "nombre": datos["nombre"], "email": datos["email"],
            "telefono": datos.get("telefono", ""), "carrera": datos.get("carrera", ""),
            "foto_url": datos.get("foto_url", ""), "rol_saimec": "",
            "rol": ROL_MIEMBRO, "activo": CUENTA_PENDIENTE, "password_hash": hashear(password),
            "mostrar_telefono": bool(datos.get("mostrar_telefono")),
            # Solo se puede PEDIR; nunca se crea ya aprobada
            "directiva": DIRECTIVA_SOLICITADA if datos.get("directiva") else ""}
    db.crear_usuario(fila, fila["usuario"], descripcion="Se registró por su cuenta (Miembro)")
    db.notif.alerta_cuenta_pendiente(fila["nombre"], fila["usuario"])
    if fila["directiva"]:
        db.solicitud_directiva_creada(fila["usuario"], fila["nombre"])
    return fila


def _formulario_registro() -> None:
    """Auto-registro: la cuenta se crea con rol Miembro y espera a que un Admin la apruebe
    en Usuarios. Si en secrets existe [app] codigo_registro, se pide ese código."""
    from config import secreto

    if st.session_state.get("registros", 0) >= MAX_REGISTROS_SESION:
        st.success("Tu cuenta quedó registrada. Un Admin debe aprobarla: después podrás entrar "
                   "con tu usuario y contraseña.")
        return
    if time.time() < st.session_state.get("registro_bloqueado_hasta", 0):
        _cuenta_regresiva("registro_bloqueado_hasta")
        return

    codigo_requerido = str(secreto("app", "codigo_registro", "") or "").strip()
    st.caption("Un Admin revisa cada cuenta nueva antes de darle acceso. Entras con rol "
               "**Miembro**; si necesitas otro, pídeselo.")
    with st.form("registro"):
        nombre = st.text_input("Nombre completo *", placeholder="ej. Ana López García")
        c1, c2 = st.columns(2)
        usuario = c1.text_input("Usuario *", placeholder="ana.lopez",
                                help="3 a 30 caracteres: minúsculas, números, punto, guion o guion bajo.")
        email = c2.text_input("Correo", placeholder="ana@correo.com")
        c3, c4 = st.columns(2)
        carrera = c3.text_input("Carrera / especialidad", placeholder="ej. Ing. Mecatrónica")
        telefono = c4.text_input("Teléfono / WhatsApp", placeholder="5215512345678")
        mostrar_telefono = st.checkbox(ETIQUETA_TELEFONO, help=AYUDA_TELEFONO)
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
             "mostrar_telefono": mostrar_telefono,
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
    registrar_cuenta(datos, password)
    st.session_state["registros"] = st.session_state.get("registros", 0) + 1
    st.session_state.pop("registro_intentos", None)
    st.rerun()          # vuelve a dibujar la pestaña, ya con el aviso de espera
