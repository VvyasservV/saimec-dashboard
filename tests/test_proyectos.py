"""
Pruebas de la página Proyectos en modo demo.
Ejecuta:  python -m pytest tests -q
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from config import hoy

APP = str(Path(__file__).resolve().parents[1] / "app.py")
CUENTAS = [("admin", "admin123"), ("lider", "lider123"), ("miembro", "miembro123")]


@pytest.fixture(autouse=True)
def _demo_limpio(monkeypatch):
    """Cada prueba empieza con los datos de ejemplo recién cargados."""
    import streamlit as st

    if (Path(APP).parent / ".streamlit" / "secrets.toml").exists():
        pytest.skip("Hay un secrets.toml local: estas pruebas solo corren en modo demo.")
    monkeypatch.chdir(Path(APP).parent)
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()
    st.cache_data.clear()


def _abrir_proyectos(usuario: str, password: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    next(w for w in at.text_input if w.label == "Usuario").input(usuario)
    next(w for w in at.text_input if w.label == "Contraseña").input(password)
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    at.session_state["pagina"] = ":material/rocket_launch: Proyectos"
    return at.run()


def _vencidos(at: AppTest) -> int:
    html = "".join(str(m.value) for m in at.markdown)
    return int(re.search(r"Vencidos</div><div class='metrica-valor'>(\d+)<", html).group(1))


def _crear(nombre: str, limite: str) -> str:
    import database as db

    return db.crear_proyecto({"nombre": nombre, "descripcion": "", "estado": "En Desarrollo",
                              "progreso": 0, "lider": "lider", "equipo": "",
                              "fecha_inicio": hoy().isoformat(), "fecha_limite": limite,
                              "presupuesto": 0}, "admin")


def test_crear_un_proyecto_sin_fecha_limite_desde_el_formulario():
    at = _abrir_proyectos("admin", "admin123")
    next(w for w in at.text_input if w.label == "Nombre del proyecto *").input("Sin prisa")
    next(b for b in at.button if b.label == "Guardar proyecto").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Sin prisa" in str(m.value) and "Sin fecha límite" in str(m.value)
               for m in at.markdown)


@pytest.mark.parametrize("usuario,password", CUENTAS)
def test_un_proyecto_sin_fecha_limite_no_rompe_la_pagina(usuario, password):
    _crear("Sin prisa", "")
    at = _abrir_proyectos(usuario, password)
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("dias,texto", [(-1, "Vencido hace 1 días"), (0, "Faltan 0 días")])
def test_solo_cuenta_como_vencido_el_que_ya_paso(dias, texto):
    antes = _vencidos(_abrir_proyectos("admin", "admin123"))
    _crear("Sin prisa", "")
    _crear("Con fecha", (hoy() + dt.timedelta(days=dias)).isoformat())
    at = _abrir_proyectos("admin", "admin123")
    assert not at.exception, [e.value for e in at.exception]
    assert any(texto in str(m.value) for m in at.markdown)
    assert _vencidos(at) - antes == (1 if dias < 0 else 0)
