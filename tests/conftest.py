from __future__ import annotations

from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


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
