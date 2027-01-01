"""
Acciones normales que cambiaban o perdían datos sin avisar (modo demo).
Ejecuta:  python -m pytest tests -q
"""
from __future__ import annotations

import pytest
from test_nuevos import _entrar, _ir

import auth
import database as db
from config import hoy

pytestmark = pytest.mark.usefixtures("demo_limpio")

ADMIN = ("admin", "admin123")


def _boton(at, etiqueta: str, clave: str | None = None):
    return next(b for b in at.button if b.label == etiqueta and clave in (None, b.key))


def _campo(lista, etiqueta: str):
    return next(w for w in lista if w.label == etiqueta)


def _sin_excepcion(at):
    assert not at.exception, [e.value for e in at.exception]
    return at


def _proyecto(nombre: str = "Con inactivos", **cambios) -> str:
    return db.crear_proyecto({"nombre": nombre, "descripcion": "", "estado": "En Desarrollo",
                              "progreso": 0, "lider": "lider", "equipo": "miembro,sofia.r",
                              "fecha_inicio": "", "fecha_limite": "", "presupuesto": 0,
                              **cambios}, "admin")


def _leer(tabla: str, llave: str) -> dict:
    return db.leer_df(tabla).set_index("id").loc[llave].to_dict()


# ---- Editar un proyecto ------------------------------------------------------
def _editar(pid: str, cuenta=ADMIN):
    at = _entrar(*cuenta)
    at.session_state["proyecto_sel"] = pid
    return _ir(at, "Proyectos")


def test_guardar_sin_tocar_nada_no_escribe_nada():
    pid = _proyecto()
    for usuario in ("lider", "miembro"):
        db.actualizar_usuario(usuario, {"activo": False}, "admin")
    antes = _leer("Proyectos", pid)
    at = _editar(pid)
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid) == antes
    assert not db.leer_df("Actividad")["descripcion"].str.contains(f"Actualizó {pid}").any()


def test_las_personas_inactivas_se_distinguen_y_se_conservan_al_guardar_otra_cosa():
    pid = _proyecto()
    for usuario in ("lider", "miembro"):
        db.actualizar_usuario(usuario, {"activo": False}, "admin")
    at = _editar(pid)
    assert _campo([s for s in at.selectbox if s.form_id == f"editar_{pid}"],
                  "Líder").options[-1].endswith("(inactivo)")
    _campo(at.slider, "Progreso (%)").set_value(40)
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    p = _leer("Proyectos", pid)
    assert (p["progreso"], p["lider"], p["equipo"]) == (40, "lider", "miembro,sofia.r")


def test_si_se_quita_a_alguien_del_equipo_si_se_guarda():
    pid = _proyecto()
    at = _editar(pid)
    equipo = next(m for m in at.multiselect if m.label == "Equipo" and m.form_id == f"editar_{pid}")
    equipo.unselect(equipo.value[0])
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid)["equipo"] == "sofia.r"


def test_un_proyecto_sin_lider_no_recibe_uno_por_accidente():
    pid = _proyecto(lider="")
    at = _editar(pid)
    _campo(at.slider, "Progreso (%)").set_value(40)
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid)["lider"] == ""


# ---- Moderar Post-its -------------------------------------------------------------
@pytest.mark.parametrize("cuenta,todas", [(ADMIN, True), (("sofia.r", "sofia123"), True),
                                          (("miembro", "miembro123"), False)])
def test_quien_puede_quitar_postits_de_otros(cuenta, todas):
    at = _editar("PRY-0001", cuenta)
    notas = db.leer_df("Post_its")
    notas = notas[notas["proyecto_id"] == "PRY-0001"]
    esperadas = notas if todas else notas[notas["autor"] == cuenta[0]]
    assert 0 < len(esperadas) and len(notas) > 1
    assert len(_campo(at.selectbox, "Post-it").options) == len(esperadas)
