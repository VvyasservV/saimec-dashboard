from __future__ import annotations

import logging
import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
os.environ["SAIMEC_DEMO"] = "1"      # las pruebas usan los datos de ejemplo


class _Errores(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.vistos: list[str] = []

    def emit(self, record):
        self.vistos.append(self.format(record))


@pytest.fixture(autouse=True)
def _sin_errores_ocultos(request):
    """La app no muestra el detalle de un error no previsto: aquí sí hace fallar la prueba."""
    escucha = _Errores()
    registro = logging.getLogger("saimec.errores")
    registro.addHandler(escucha)
    yield
    registro.removeHandler(escucha)
    if "error_esperado" not in request.keywords:
        assert not escucha.vistos, escucha.vistos[0]


def pytest_configure(config):
    config.addinivalue_line("markers", "error_esperado: la prueba provoca un error no previsto")


@pytest.fixture
def demo_limpio(monkeypatch):
    """La prueba empieza con los datos de ejemplo recién cargados y no deja cambios a otras."""
    import streamlit as st

    if (RAIZ / ".streamlit" / "secrets.toml").exists():
        pytest.skip("Hay un secrets.toml local: estas pruebas solo corren en modo demo.")
    monkeypatch.chdir(RAIZ)
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()
    st.cache_data.clear()
