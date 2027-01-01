"""Privacidad y acceso: cuentas por aprobar, bloqueo de intentos y datos que no deben salir."""
from __future__ import annotations

import io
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
