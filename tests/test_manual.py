"""
Pruebas del apartado Manual de usuario en MODO DEMO para los 3 roles.
Ejecuta desde la carpeta del proyecto:  python -m pytest tests -q
"""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
MANUAL = ":material/menu_book: Manual de usuario"
USUARIOS = ":material/admin_panel_settings: Usuarios"


@pytest.fixture(autouse=True)
def _sin_secretos(monkeypatch):
    if (Path(APP).parent / ".streamlit" / "secrets.toml").exists():
        pytest.skip("Hay un secrets.toml local: estas pruebas solo corren en modo demo.")
    monkeypatch.chdir(Path(APP).parent)


def _entrar(usuario: str, password: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    next(w for w in at.text_input if w.label == "Usuario").input(usuario)
    next(w for w in at.text_input if w.label == "Contraseña").input(password)
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    assert not at.exception
    return at


@pytest.mark.parametrize("usuario,password,rol", [
    ("admin", "admin123", "Admin"),
    ("lider", "lider123", "Líder de Proyecto"),
    ("miembro", "miembro123", "Miembro"),
])
def test_manual_carga_para_cada_rol(usuario, password, rol):
    at = _entrar(usuario, password)
    menu = at.sidebar.radio[0]
    assert MANUAL in menu.options
    assert (USUARIOS in menu.options) == (rol == "Admin")

    menu.set_value(MANUAL).run()
    assert not at.exception
    etiquetas = [e.label for e in at.expander]
    assert "Inicio" in etiquetas and "Finanzas" in etiquetas
    assert ("Usuarios (Admin y mesa directiva)" in etiquetas) == (rol == "Admin")
    textos = " ".join(m.value for m in at.markdown)
    assert "manual-tabla" in textos          # tabla de permisos generada
    assert f"Tu rol: {rol}" in textos
