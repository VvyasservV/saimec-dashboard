"""
Pantallas de carga (modo demo): qué se ve mientras se leen los datos.
Ejecuta:  python -m pytest tests -q
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_nuevos import _entrar, _ir

import carga
import database as db

pytestmark = pytest.mark.usefixtures("demo_limpio")

RAIZ = Path(__file__).resolve().parents[1]
ADMIN = ("admin", "admin123")
SECCIONES = ["Inicio", "Avisos", "Proyectos", "Fotos de eventos", "Documentos", "Horarios", "Miembros",
             "Inventario", "Finanzas", "Actividad", "Mi perfil", "Usuarios", "Reportes",
             "Manual de usuario"]


@pytest.fixture
def pasos(monkeypatch):
    """Anota en orden cuándo aparece y se quita la pantalla de carga y qué se lee."""
    vistos: list[str] = []
    mostrar, quitar, leer = carga.Carga.mostrar, carga.Carga.quitar, db.MemoriaBackend.leer

    def _mostrar(self, forma, *a, **kw):
        vistos.append(f"mostrar {forma}")
        return mostrar(self, forma, *a, **kw)

    def _quitar(self):
        vistos.append("quitar")
        return quitar(self)

    def _leer(self, nombre):
        vistos.append(f"leer {nombre}")
        return leer(self, nombre)

    monkeypatch.setattr(carga.Carga, "mostrar", _mostrar)
    monkeypatch.setattr(carga.Carga, "quitar", _quitar)
    monkeypatch.setattr(db.MemoriaBackend, "leer", _leer)
    return vistos


def _olvidar(at, pasos):
    """Como si hubiera pasado más de un minuto: hay que volver a leer la hoja."""
    db.invalidar_cache()
    pasos.clear()
    return at


def _hay_skeleton(at) -> bool:
    return any("class='esqueleto" in m.value for m in at.markdown)


def _oculta_la_anterior(at) -> bool:
    return any(m.value.startswith("<span class='esq-cambio'") for m in at.markdown)


# ---- Cuándo aparece ----------------------------------------------------------
@pytest.mark.parametrize("seccion", [s for s in SECCIONES if set(carga.SECCIONES[s].pestanas) - {"Usuarios"}])
def test_al_cambiar_de_seccion_se_ve_mientras_lee_y_luego_se_quita(seccion, pasos):
    at = _entrar(*ADMIN)
    _ir(at, "Manual de usuario")
    _ir(_olvidar(at, pasos), seccion)
    assert not at.exception
    assert _oculta_la_anterior(at)
    # El usuario de la sesión se relee antes de saber qué sección toca
    desde = pasos.index(f"mostrar {seccion}")
    assert not [p for p in pasos[:desde] if p.startswith("leer") and p != "leer Usuarios"]
    # Todo lo que usa la sección se leyó con la pantalla de carga puesta
    hasta = pasos.index("quitar", desde) if "quitar" in pasos[desde:] else len(pasos)
    assert not [p for p in pasos[hasta:] if p.startswith("leer")]
    assert not _hay_skeleton(at)


@pytest.mark.parametrize("cuenta,exacto", [(ADMIN, True), (("miembro", "miembro123"), False)])
def test_cada_seccion_declara_las_pestanas_que_lee(cuenta, exacto, pasos, monkeypatch):
    monkeypatch.setattr(carga, "por_leer", lambda seccion: [])
    at = _entrar(*cuenta)
    for seccion in SECCIONES:
        if seccion == "Usuarios" and not exacto:
            continue
        _ir(_olvidar(at, pasos), seccion)
        leidas = {p.removeprefix("leer ") for p in pasos if p.startswith("leer")} - {"Usuarios"}
        declaradas = set(carga.SECCIONES[seccion].pestanas) - {"Usuarios"}
        assert leidas <= declaradas, seccion
        assert leidas == declaradas or not exacto, seccion


def test_si_los_datos_ya_estan_en_memoria_no_aparece(pasos):
    at = _entrar(*ADMIN)
    _ir(at, "Inventario")
    _ir(at, "Manual de usuario")
    pasos.clear()
    _ir(at, "Inventario")
    assert not [p for p in pasos if p.startswith(("mostrar", "leer"))]
    assert _oculta_la_anterior(at)
    assert not _oculta_la_anterior(at.run())       # ya no hay sección anterior


def test_en_la_misma_seccion_no_tapa_lo_que_se_esta_viendo(pasos):
    at = _entrar(*ADMIN)
    _ir(at, "Inventario")
    _olvidar(at, pasos).run()
    assert "leer Inventario" in pasos
    assert not [p for p in pasos if p.startswith("mostrar")]


def test_actualizar_datos_si_muestra_la_carga(pasos):
    at = _entrar(*ADMIN)
    _ir(at, "Inventario")
    pasos.clear()
    next(b for b in at.button if b.label == "Actualizar datos").click()
    at.run()
    assert "mostrar Inventario" in pasos
    assert not _hay_skeleton(at)


def test_al_abrir_la_app_se_ve_el_acceso_mientras_conecta(pasos):
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()
    assert pasos[0] == "mostrar Acceso"
    assert not at.exception and not _hay_skeleton(at)
    pasos.clear()
    at.run()
    assert not [p for p in pasos if p.startswith("mostrar")]


@pytest.mark.error_esperado
def test_si_falla_la_lectura_se_quita_y_se_explica(pasos, monkeypatch):
    at = _entrar(*ADMIN)
    _ir(at, "Manual de usuario")
    _olvidar(at, pasos)
    leer = db.MemoriaBackend.leer

    def falla(self, nombre):
        if nombre == "Inventario":
            raise db.ErrorDatos("Google no responde.")
        return leer(self, nombre)

    monkeypatch.setattr(db.MemoriaBackend, "leer", falla)
    _ir(at, "Inventario")
    assert [e.value for e in at.error] == ["Google no responde."]
    assert not _hay_skeleton(at)
    # Al volver a intentarlo aparece otra vez: la sección todavía no se ha visto
    monkeypatch.setattr(db.MemoriaBackend, "leer", leer)
    pasos.clear()
    at.run()
    assert "mostrar Inventario" in pasos
    assert not at.error


# ---- Qué se sabe de la memoria ----------------------------------------------
def test_en_memoria_sigue_a_la_cache(monkeypatch):
    assert not db.en_memoria("Inventario")
    db.leer_df("Inventario")
    assert db.en_memoria("Inventario") and not db.en_memoria("Avisos")
    db.invalidar_cache("Inventario")
    assert not db.en_memoria("Inventario")
    db.leer_df("Inventario")
    db.invalidar_cache()
    assert not db.en_memoria("Inventario")
    db.leer_df("Inventario")
    ahora = db.time.monotonic()
    monkeypatch.setattr(db.time, "monotonic", lambda: ahora + db.TTL_CACHE + 1)
    assert not db.en_memoria("Inventario")


# ---- Cómo se ve --------------------------------------------------------------
@pytest.mark.parametrize("forma", [*SECCIONES, "Acceso"])
def test_la_silueta_se_anuncia_una_vez_y_no_se_lee_pieza_por_pieza(forma):
    html = carga.silueta(forma)
    assert html.count("role='status'") == 1
    assert "Cargando" in html
    dibujo = html[html.index("aria-hidden='true'"):]
    assert not re.sub(r"<[^>]+>", "", dibujo.split(">", 1)[1]).strip()
    assert html.count("<div") == html.count("</div>")


def test_cada_seccion_del_menu_tiene_su_silueta():
    at = _entrar(*ADMIN)
    menu = [o.split(": ", 1)[1] for o in at.sidebar.radio(key="pagina").options]
    assert set(menu) <= set(carga.SECCIONES)
    assert len({carga.silueta(s) for s in menu}) > 8       # no es la misma para todas


def test_quien_pide_menos_movimiento_no_ve_el_brillo():
    css = (RAIZ / "styles.css").read_text(encoding="utf-8")
    bloque = css[css.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".esq" in bloque[:400] and "animation: none" in bloque[:400]
