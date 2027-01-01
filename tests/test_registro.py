"""
Pruebas del auto-registro y del login, en MODO DEMO (sin secrets.toml).
Ejecuta desde la carpeta del proyecto:  python -m pytest tests -q
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


pytestmark = pytest.mark.usefixtures("demo_limpio")      # también olvida los intentos fallidos


def _app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def _campo(at: AppTest, etiqueta: str):
    return next(w for w in at.text_input if w.label == etiqueta)


def _registrar(at: AppTest, **valores) -> AppTest:
    datos = {"Nombre completo *": "Persona de Prueba", "Usuario *": "", "Correo": "",
             "Carrera / especialidad": "", "Teléfono / WhatsApp": "",
             "o pega un enlace": "",
             "Contraseña *": "secreta123", "Repite la contraseña *": "secreta123"}
    datos.update(valores)
    for etiqueta, valor in datos.items():
        _campo(at, etiqueta).input(valor)
    next(b for b in at.button if b.label == "Crear cuenta").click()
    return at.run()


def _nuevo_usuario() -> str:
    return f"prueba.{uuid.uuid4().hex[:6]}"


def test_registro_valido_crea_miembro_sin_acceso():
    import database as db
    at = _app()
    usuario = _nuevo_usuario()
    at = _registrar(at, **{"Usuario *": usuario.upper() + " ", "Correo": "a@b.com"})
    assert not at.exception
    assert "usuario" not in at.session_state     # falta que un Admin la apruebe
    fila = db.obtener_usuario(usuario)           # se normaliza a minúsculas y sin espacios
    assert (fila["rol"], fila["activo"], fila["email"]) == ("Miembro", "PENDIENTE", "a@b.com")


def test_rol_siempre_miembro_aunque_se_intente_otro():
    import auth
    import database as db

    at = _app()                                    # inicializa el backend demo
    assert not at.exception
    usuario = _nuevo_usuario()
    fila = auth.registrar_cuenta({"usuario": usuario, "nombre": "X", "email": "",
                                  "rol": "Admin"}, "secreta123")
    assert fila["rol"] == "Miembro"
    guardado = db.obtener_usuario(usuario)
    assert guardado is not None and guardado["rol"] == "Miembro"


def test_usuario_duplicado():
    at = _registrar(_app(), **{"Usuario *": "admin"})
    assert "usuario" not in at.session_state
    assert any("ya existe" in e.value for e in at.error)


def test_contrasena_corta():
    at = _registrar(_app(), **{"Usuario *": _nuevo_usuario(),
                               "Contraseña *": "corta", "Repite la contraseña *": "corta"})
    assert "usuario" not in at.session_state
    assert any("al menos 8" in e.value for e in at.error)


def test_contrasenas_distintas_y_correo_invalido():
    at = _registrar(_app(), **{"Usuario *": _nuevo_usuario(),
                               "Repite la contraseña *": "otracosa123"})
    assert any("no coinciden" in e.value for e in at.error)
    at = _registrar(_app(), **{"Usuario *": _nuevo_usuario(), "Correo": "no-es-correo"})
    assert any("correo" in e.value.lower() for e in at.error)


def test_login_normal_sigue_funcionando():
    at = _app()
    _campo(at, "Usuario").input("admin")
    _campo(at, "Contraseña").input("admin123")
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    assert not at.exception
    assert at.session_state["usuario"]["rol"] == "Admin"


def test_login_incorrecto():
    at = _app()
    _campo(at, "Usuario").input("admin")
    _campo(at, "Contraseña").input("equivocada")
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    assert "usuario" not in at.session_state
    assert any("Usuario o contraseña incorrectos" in e.value for e in at.error)


def test_login_usuario_inexistente_no_lo_revela():
    at = _app()
    _campo(at, "Usuario").input("nadie.existe")
    _campo(at, "Contraseña").input("loquesea123")
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    assert any("Usuario o contraseña incorrectos" in e.value for e in at.error)
    assert not any("no existe" in e.value for e in at.error)
