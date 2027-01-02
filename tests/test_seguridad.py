"""Privacidad y acceso: cuentas por aprobar, bloqueo de intentos y datos que no deben salir."""
from __future__ import annotations

import io
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest
import requests
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
CLAVE = "secreta123"

pytestmark = pytest.mark.usefixtures("demo_limpio")


def _app(pase: str = "") -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    if pase:
        at.query_params["s"] = pase
    return at.run()


def _campo(at, etiqueta):
    return next(w for w in at.text_input if w.label == etiqueta)


def _boton(at, etiqueta=None, key=None):
    return next(b for b in at.button if (b.key == key if key else b.label == etiqueta))


def _login(usuario, password) -> AppTest:
    at = _app()
    _campo(at, "Usuario").input(usuario)
    _campo(at, "Contraseña").input(password)
    _boton(at, "Entrar").click()
    return at.run()


def _pase(at) -> str:
    pase = at.query_params["s"]
    return pase[0] if isinstance(pase, list) else pase


def _dentro(at) -> bool:
    return "usuario" in at.session_state


def _ir(at, icono_y_nombre) -> AppTest:
    at.session_state["pagina"] = icono_y_nombre
    return at.run()


USUARIOS = ":material/admin_panel_settings: Usuarios"
PERFIL = ":material/person: Mi perfil"
MIEMBROS = ":material/groups: Miembros"
ACTIVIDAD = ":material/monitoring: Actividad"


def _avisos(at) -> str:
    return "\n".join(str(e.value) for g in (at.error, at.warning, at.info, at.success) for e in g)


def _todo(at) -> str:
    return "\n".join(str(getattr(e, "value", "")) for e in at.main)


def _registrar(usuario="nueva.persona", **extra) -> AppTest:
    at = _app()
    for etiqueta, valor in {"Nombre completo *": "Nueva Persona", "Usuario *": usuario,
                            "Contraseña *": CLAVE, "Repite la contraseña *": CLAVE, **extra}.items():
        _campo(at, etiqueta).input(valor)
    _boton(at, "Crear cuenta").click()
    return at.run()


# ---- Cuentas por aprobar ---------------------------------------------------
def test_una_cuenta_nueva_espera_la_aprobacion():
    import database as db
    at = _registrar()
    assert not _dentro(at) and "s" not in at.query_params
    assert "Un Admin debe aprobarla" in _avisos(at)
    assert db.obtener_usuario("nueva.persona")["activo"] == "PENDIENTE"

    at = _login("nueva.persona", CLAVE)
    assert not _dentro(at)
    assert "pendiente" in _avisos(at)
    assert "pendiente" not in _avisos(_login("nueva.persona", "equivocada"))


def test_el_registro_avisa_que_hay_una_cuenta_por_aprobar(monkeypatch):
    import notificaciones
    enviados = []
    monkeypatch.setattr(notificaciones, "notificar", lambda *a, **k: enviados.append(a) or True)
    _registrar()
    assert any("nueva.persona" in a[1] and "apruebe" in a[1] for a in enviados)


def test_el_admin_aprueba_la_cuenta():
    import database as db
    _registrar()
    at = _ir(_login("admin", "admin123"), USUARIOS)
    _boton(at, key="cta_ok_nueva.persona").click().run()
    assert db.obtener_usuario("nueva.persona")["activo"] == "TRUE"
    assert _dentro(_login("nueva.persona", CLAVE))


def test_el_admin_rechaza_la_cuenta():
    import database as db
    _registrar()
    at = _ir(_login("admin", "admin123"), USUARIOS)
    _boton(at, key="cta_no_nueva.persona").click().run()
    assert db.obtener_usuario("nueva.persona")["activo"] == "FALSE"
    assert not _dentro(_login("nueva.persona", CLAVE))


def test_editar_una_cuenta_pendiente_no_la_rechaza_ni_la_aprueba():
    import database as db
    _registrar()
    at = _ir(_login("admin", "admin123"), USUARIOS)
    next(s for s in at.selectbox if s.key == "adm_sel").select("nueva.persona").run()
    _campo(at, "Cargo en SAIMEC").input("Vocal")
    next(w for w in at.text_input if w.label == "Cargo en SAIMEC"
         and w.key != "nuevo_rs").input("Vocal")
    _boton(at, "Guardar").click().run()
    fila = db.obtener_usuario("nueva.persona")
    assert (fila["activo"], fila["rol_saimec"]) == ("PENDIENTE", "Vocal")


# ---- Teléfono --------------------------------------------------------------
def test_el_telefono_solo_sale_si_la_persona_lo_permite():
    import database as db
    db.actualizar_usuario("carlos.v", {"telefono": "5215599990001", "mostrar_telefono": ""}, "admin")
    assert "5215599990001" not in _todo(_ir(_login("miembro", "miembro123"), MIEMBROS))
    db.actualizar_usuario("carlos.v", {"mostrar_telefono": True}, "admin")
    assert "5215599990001" in _todo(_ir(_login("miembro", "miembro123"), MIEMBROS))


def test_al_registrarse_el_telefono_queda_oculto_salvo_que_lo_marque():
    import database as db
    _registrar("persona.uno", **{"Teléfono / WhatsApp": "5215599990002"})
    assert not db.es_verdadero(db.obtener_usuario("persona.uno")["mostrar_telefono"])
    at = _app()
    next(c for c in at.checkbox if c.label == "Mostrar mi teléfono a los miembros").check()
    for etiqueta, valor in {"Nombre completo *": "Dos", "Usuario *": "persona.dos",
                            "Contraseña *": CLAVE, "Repite la contraseña *": CLAVE}.items():
        _campo(at, etiqueta).input(valor)
    _boton(at, "Crear cuenta").click().run()
    assert db.es_verdadero(db.obtener_usuario("persona.dos")["mostrar_telefono"])


def test_cada_quien_decide_en_su_perfil():
    import database as db
    db.actualizar_usuario("miembro", {"mostrar_telefono": ""}, "admin")
    at = _ir(_login("miembro", "miembro123"), PERFIL)
    casilla = next(c for c in at.checkbox if c.label == "Mostrar mi teléfono a los miembros")
    assert casilla.value is False
    casilla.check()
    _boton(at, "Guardar cambios").click().run()
    assert db.es_verdadero(db.obtener_usuario("miembro")["mostrar_telefono"])


# ---- Bloqueo por intentos --------------------------------------------------
def test_el_bloqueo_sigue_en_una_sesion_nueva():
    for _ in range(5):
        _login("admin", "equivocada")
    at = _login("admin", "admin123")
    assert not _dentro(at)
    assert "Demasiados intentos" in _avisos(at)
    assert _dentro(_login("miembro", "miembro123"))      # no bloquea a los demás


def test_el_mensaje_no_dice_si_el_usuario_existe():
    existe, no_existe = _login("admin", "equivocada"), _login("nadie.existe", "equivocada")
    assert _avisos(existe) == _avisos(no_existe)
    assert "Usuario o contraseña incorrectos" in _avisos(existe)


def test_un_usuario_que_no_existe_tambien_revisa_la_contrasena(monkeypatch):
    import auth
    revisadas = []
    real = auth.bcrypt.checkpw
    monkeypatch.setattr(auth.bcrypt, "checkpw", lambda p, h: revisadas.append(h) or real(p, h))
    assert auth.motivo_rechazo(None, "loquesea") is not None
    # Un hash de verdad y con el mismo costo: si no, responder rápido delataría que no existe
    assert [h[:7] for h in revisadas] == [auth.hashear("x").encode()[:7]]


def test_la_espera_crece_y_tiene_tope():
    import auth
    t = 1000.0
    esperas = []
    for _ in range(8):
        for _ in range(auth.MAX_INTENTOS):
            assert auth.reservar_intento("ana", t) == 0
        espera = auth.reservar_intento("ana", t)
        esperas.append(espera)
        assert auth.reservar_intento("ANA ", t) == espera     # mismas mayúsculas y espacios
        t += espera
    assert esperas[:3] == [60, 120, 240]
    assert max(esperas) == auth.BLOQUEO_MAX_SEG == esperas[-1]


def test_entrar_bien_borra_los_intentos():
    import auth
    for _ in range(4):
        auth.reservar_intento("admin")
    assert _dentro(_login("admin", "admin123"))
    assert all(auth.reservar_intento("admin") == 0 for _ in range(auth.MAX_INTENTOS))


def test_muchos_intentos_a_la_vez_no_pasan_del_limite():
    import auth
    salida, permitidos = threading.Barrier(20), []

    def probar():
        salida.wait()
        if auth.reservar_intento("admin") == 0:
            permitidos.append(1)
    hilos = [threading.Thread(target=probar) for _ in range(20)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert len(permitidos) == auth.MAX_INTENTOS


def test_los_intentos_viejos_se_olvidan():
    import auth
    for i in range(50):
        auth.reservar_intento(f"u{i}", 1000.0)
    auth.reservar_intento("otro", 1000.0 + auth.OLVIDAR_INTENTOS_SEG + 1)
    assert set(auth._intentos()) == {"otro"}


# ---- Cambio de contraseña --------------------------------------------------
def test_restablecer_la_contrasena_cierra_las_sesiones_abiertas():
    import auth
    import database as db
    at = _login("miembro", "miembro123")
    assert _dentro(at.run())
    db.actualizar_usuario("miembro", {"password_hash": auth.hashear("otraclave123")}, "admin")
    assert not _dentro(at.run())


def test_cambiar_tu_contrasena_no_te_saca():
    at = _ir(_login("miembro", "miembro123"), PERFIL)
    viejo = _pase(at)
    _campo(at, "Contraseña actual").input("miembro123")
    _campo(at, "Nueva contraseña (mínimo 8 caracteres)").input("otraclave123")
    _campo(at, "Repite la nueva contraseña").input("otraclave123")
    _boton(at, "Cambiar contraseña").click().run()
    assert "Contraseña actualizada" in _avisos(at)
    assert _dentro(at.run())
    assert _dentro(_app(_pase(at)))
    assert not _dentro(_app(viejo))


def test_el_admin_restablece_la_suya_y_sigue_dentro():
    at = _ir(_login("admin", "admin123"), USUARIOS)
    next(w for w in at.text_input if w.label.startswith("Restablecer contraseña")).input("otraclave123")
    _boton(at, "Guardar").click().run()
    assert _dentro(at.run())
    assert _dentro(_login("admin", "otraclave123"))


def test_la_sesion_no_guarda_el_hash():
    at = _login("miembro", "miembro123")
    assert "password_hash" not in at.session_state["usuario"]
    assert "$2b$" not in f"{at.session_state['usuario']} {at.session_state['huella_clave']}"


# ---- Finanzas --------------------------------------------------------------
GASTO = {"tipo": "Ingreso", "monto": 98765, "concepto": "Patrocinio reservado",
         "fecha": "2026-12-01", "categoria": "Patrocinio"}


def _bitacora(usuario, password) -> str:
    at = _ir(_login(usuario, password), ACTIVIDAD)
    return "\n".join(d.value.to_csv() for d in at.dataframe)


def test_la_bitacora_no_guarda_montos_ni_conceptos():
    import database as db
    mid = db.registrar_movimiento(GASTO, "sofia.r")
    texto = _bitacora("admin", "admin123")
    assert mid in texto
    assert "98,765" not in texto and "Patrocinio reservado" not in texto


def test_la_bitacora_no_muestra_el_identificador_interno():
    at = _ir(_login("admin", "admin123"), ACTIVIDAD)
    tablas = [t.value for t in at.dataframe if "fecha_hora" in t.value.columns]
    assert tablas and all("id" not in t.columns for t in tablas)


def test_un_lider_no_ve_los_movimientos_que_ya_estaban_en_la_bitacora():
    import database as db
    db.registrar_actividad("sofia.r", "Finanzas", "Ingreso $98,765.00 · Patrocinio reservado")
    db.registrar_actividad("lider", "Finanzas", "Egreso $10.00 · Gasto propio")
    lider = _bitacora("lider", "lider123")
    assert "Patrocinio reservado" not in lider and "Gasto propio" in lider
    assert "Patrocinio reservado" in _bitacora("sofia.r", "sofia123")


def _canales(monkeypatch, **claves):
    import config
    import database as db
    import notificaciones
    enviados = []
    monkeypatch.setattr(config, "_secretos", lambda: {"notificaciones": claves})
    monkeypatch.setattr(db, "modo_demo", lambda: False)
    monkeypatch.setattr(notificaciones.requests, "post", lambda url, json, timeout: (
        enviados.append((url, str(json))) or SimpleNamespace(status_code=204, ok=True)))
    return enviados


def test_el_canal_general_no_recibe_montos(monkeypatch):
    import database as db
    enviados = _canales(monkeypatch, discord_webhook_url="https://general",
                        telegram_bot_token="t", telegram_chat_id="1")
    db.registrar_movimiento(GASTO, "sofia.r")
    assert {u for u, _ in enviados} == {"https://general", "https://api.telegram.org/bott/sendMessage"}
    assert not any("98,765" in t or "Patrocinio reservado" in t for _, t in enviados)


def test_el_canal_de_finanzas_recibe_el_detalle_y_el_general_nada(monkeypatch):
    import database as db
    enviados = _canales(monkeypatch, discord_webhook_url="https://general",
                        discord_webhook_finanzas="https://finanzas")
    db.registrar_movimiento(GASTO, "sofia.r")
    assert [u for u, _ in enviados] == ["https://finanzas"]
    assert "98,765" in enviados[0][1] and "Patrocinio reservado" in enviados[0][1]


# ---- Configuración ---------------------------------------------------------
def test_sin_secretos_no_abre_en_modo_demo(monkeypatch):
    monkeypatch.delenv("SAIMEC_DEMO")
    at = _app()
    assert "Falta configurar" in _avisos(at)
    assert "admin123" not in _avisos(at) and not at.text_input


def test_el_modo_demo_no_manda_mensajes_ni_sube_archivos(monkeypatch):
    import config
    import drive
    import notificaciones
    monkeypatch.setattr(config, "_secretos", lambda: {
        "notificaciones": {"discord_webhook_url": "https://general",
                           "discord_webhook_finanzas": "https://finanzas"},
        "drive": {"client_id": "a", "client_secret": "b", "refresh_token": "c"}})
    monkeypatch.setattr(notificaciones.requests, "post",
                        lambda *a, **k: pytest.fail("mandó un mensaje en modo demo"))
    assert notificaciones.hay_canal() is False
    assert notificaciones.notificar("a", "b") is False
    notificaciones.alerta_nuevo_gasto("Egreso", "x", 1, "", "ana", "MOV-1")
    assert drive.configurado() is False


def test_la_cuenta_de_servicio_solo_pide_la_hoja():
    import database as db
    assert db.SCOPES == ["https://www.googleapis.com/auth/spreadsheets"]


def test_cambiar_otro_secreto_no_cierra_las_sesiones(monkeypatch):
    import auth
    import config
    base = {"gcp_service_account": {"private_key": "llave"}, "app": {"ttl_cache": 60}}
    firmas = []
    for secretos in (base, {**base, "app": {"ttl_cache": 5}},
                     {"gcp_service_account": {"private_key": "otra"}},
                     {**base, "app": {"clave_sesion": "propia"}}):
        monkeypatch.setattr(config, "_secretos", lambda s=secretos: s)
        firmas.append(auth._clave_firma())
    assert firmas[0] == firmas[1]
    assert len(set(firmas)) == 3
    assert b"llave" not in firmas[0]


def test_sin_llave_no_firma_con_una_clave_conocida(monkeypatch):
    import auth
    import database as db
    monkeypatch.setattr(db, "modo_demo", lambda: False)
    with pytest.raises(db.ErrorConfiguracion):
        auth._clave_firma()


# ---- Fugas ------------------------------------------------------------------
@pytest.mark.error_esperado
def test_un_error_no_previsto_solo_muestra_un_codigo(monkeypatch, caplog):
    from vistas import inicio

    def falla():
        raise RuntimeError("dato interno")
    at = _login("miembro", "miembro123")
    monkeypatch.setattr(inicio, "mostrar", falla)
    at.run()
    assert "dato interno" not in _todo(at) and not at.exception
    codigo = _avisos(at).split("código **")[1][:6]
    assert any(codigo in r.getMessage() and r.exc_info for r in caplog.records)


def test_streamlit_no_muestra_detalles_de_errores():
    import tomllib
    with open(".streamlit/config.toml", "rb") as f:
        assert tomllib.load(f)["client"]["showErrorDetails"] == "none"


def test_el_excel_no_lleva_formulas():
    import database as db
    import exportar_powerbi
    db.actualizar_usuario("carlos.v", {"nombre": '=HYPERLINK("https://malo","clic")'}, "admin")
    libro = openpyxl.load_workbook(io.BytesIO(exportar_powerbi.generar_excel()))
    celdas = [c for h in libro for f in h.iter_rows() for c in f]
    assert not [c.coordinate for c in celdas if c.data_type == "f"]
    assert any(str(c.value).startswith("=HYPERLINK") for c in celdas)


@pytest.mark.parametrize("claves", [
    {"discord_webhook_url": "https://discord.com/api/webhooks/1/TOKEN-SECRETO"},
    {"telegram_bot_token": "TOKEN-SECRETO", "telegram_chat_id": "1"}])
def test_el_registro_de_errores_no_lleva_la_direccion(monkeypatch, caplog, claves):
    import notificaciones
    _canales(monkeypatch, **claves)

    def sin_red(url, **kw):
        raise requests.ConnectionError(f"no se pudo abrir {url}")
    monkeypatch.setattr(notificaciones.requests, "post", sin_red)
    assert notificaciones.notificar("a", "b") is False
    assert "ConnectionError" in caplog.text and "TOKEN-SECRETO" not in caplog.text


def test_el_tiempo_de_bloqueo_se_muestra_y_se_libera():
    import auth
    for _ in range(5):
        at = _login("admin", "equivocada")
    assert "Podrás intentarlo de nuevo" in _avisos(at)
    auth._intentos()["admin"]["hasta"] = time.time() - 1
    at.session_state["bloqueado_hasta"] = time.time() - 1
    at.run()
    assert any(b.label == "Entrar" for b in at.button)
