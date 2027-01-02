"""
Dos personas guardando a la vez. Corre sobre la hoja falsa con la demora de una petición
real, para que sin turnos los hilos se crucen.
"""
from __future__ import annotations

import threading

import pytest
from hoja_falsa import HojaFalsa, LibroFalso
from test_sheets_backend import _calendario, _conectar

import database as db
from esquema import ESQUEMA

VUELTAS = range(20)


@pytest.fixture
def libro(monkeypatch) -> LibroFalso:
    hojas = {n: HojaFalsa([c], cols=len(c)) for n, c in ESQUEMA.items()}
    libro = LibroFalso(hojas)
    backend = _conectar(monkeypatch, libro)
    monkeypatch.setattr(db, "obtener_backend", lambda: backend)
    db.invalidar_cache()
    yield libro
    db.invalidar_cache()


def _a_la_vez(libro: LibroFalso, *acciones) -> list:
    """Corre cada acción en su hilo, todas desde la misma salida, y devuelve sus resultados."""
    for h in libro.hojas.values():
        h.latencia = 0.002
    salida, resultados = threading.Barrier(len(acciones)), [None] * len(acciones)

    def correr(i, accion):
        salida.wait()
        try:
            resultados[i] = accion()
        except Exception as e:  # noqa: BLE001  se revisa en la prueba
            resultados[i] = e
    hilos = [threading.Thread(target=correr, args=x) for x in enumerate(acciones)]
    [h.start() for h in hilos]
    [h.join(20) for h in hilos]
    return resultados


def _proyecto(nombre: str) -> dict:
    return {"nombre": nombre, "estado": "En Desarrollo", "progreso": 0, "lider": "ana", "equipo": ""}


def _item(nombre: str = "Cautín") -> dict:
    return {"nombre": nombre, "cantidad": 1, "estado": "Disponible"}


def _leer(hoja: str) -> list[dict]:
    return db.obtener_backend().leer(hoja)


@pytest.mark.parametrize("_", VUELTAS)
def test_dos_altas_a_la_vez_no_repiten_id(libro, _):
    ids = _a_la_vez(libro, lambda: db.crear_proyecto(_proyecto("A"), "ana"),
                    lambda: db.crear_proyecto(_proyecto("B"), "beto"),
                    lambda: db.crear_item(_item(), "ana"),
                    lambda: db.importar_items([_item("Pinza"), _item("Lima")], "beto"))
    assert sorted(ids[:2]) == ["PRY-0001", "PRY-0002"]
    assert sorted([ids[2], *ids[3]]) == ["INV-0001", "INV-0002", "INV-0003"]


@pytest.mark.parametrize("_", VUELTAS)
def test_una_pieza_solo_se_presta_una_vez(libro, _):
    iid = db.crear_item(_item(), "admin")
    resultados = _a_la_vez(libro, lambda: db.prestar_item(iid, "ana"),
                           lambda: db.prestar_item(iid, "beto"))
    assert sorted(ok for ok, _msg in resultados) == [False, True]
    ganador = "ana" if resultados[0][0] else "beto"
    assert [(p["usuario"], p["estado"]) for p in _leer("Prestamos")] == [(ganador, "Activo")]
    assert _leer("Inventario")[0]["prestado_a"] == ganador


@pytest.mark.parametrize("_", VUELTAS)
def test_dos_solicitudes_al_mismo_proyecto_quedan_las_dos(libro, _):
    pid = db.crear_proyecto(_proyecto("A"), "lider")
    assert _a_la_vez(libro, lambda: db.solicitar_unirse(pid, "beto"),
                     lambda: db.solicitar_unirse(pid, "carla")) == [True, True]
    assert set(_leer("Proyectos")[0]["solicitudes"].split(",")) == {"beto", "carla"}


@pytest.mark.parametrize("_", VUELTAS)
def test_un_usuario_no_se_registra_dos_veces(libro, _):
    datos = {"nombre": "Ana", "rol": "Miembro"}
    resultados = _a_la_vez(libro, lambda: db.crear_usuario({**datos, "usuario": "ana"}, "ana"),
                           lambda: db.crear_usuario({**datos, "usuario": "Ana"}, "ana"))
    assert [f["usuario"] for f in _leer("Usuarios")] == ["ana"]
    assert sum(isinstance(r, db.ErrorDatos) and "ya existe" in str(r) for r in resultados) == 1


def test_borrar_una_fila_no_desvia_el_cambio_de_otra(monkeypatch):
    """Entre buscar la fila 3 y escribir en ella, otra persona borra la 2."""
    hoja = _calendario()
    backend = _conectar(monkeypatch, LibroFalso({"Calendario": hoja}))
    otra = threading.Thread(target=backend.eliminar, args=("Calendario", "id", "EVT-1"))
    real = hoja.col_values

    def y_alguien_borra(col):
        valores = real(col)
        if threading.current_thread() is not otra and not otra.ident:
            otra.start()
            otra.join(0.2)
        return valores
    monkeypatch.setattr(hoja, "col_values", y_alguien_borra)
    backend.actualizar("Calendario", "id", "EVT-2", {"lugar": "Lab"})
    otra.join(5)
    assert {f["id"]: f["lugar"] for f in backend.leer("Calendario")} == {"EVT-2": "Lab", "EVT-3": ""}


def test_devolver_con_la_pagina_vieja_no_quita_el_prestamo_de_otra_persona(libro):
    iid = db.crear_item(_item(), "admin")
    db.prestar_item(iid, "ana")
    db.devolver_item(iid, "ana", por="admin")
    db.prestar_item(iid, "beto")
    ok, mensaje = db.devolver_item(iid, "ana")
    assert not ok and "beto" in mensaje
    assert _leer("Inventario")[0]["prestado_a"] == "beto"


def test_editar_algo_que_ya_borraron_avisa(libro):
    pid = db.crear_proyecto(_proyecto("A"), "ana")
    db.eliminar_proyecto(pid, "admin")
    with pytest.raises(db.ErrorDatos, match="ya no existe"):
        db.actualizar_proyecto(pid, {"progreso": 50}, "ana")
    with pytest.raises(db.ErrorDatos, match="ya no existe"):
        db.solicitar_unirse(pid, "beto")


def test_no_se_espera_sin_fin_a_que_otra_persona_termine(libro, monkeypatch):
    monkeypatch.setattr(db, "ESPERA_TURNO", 0.05)
    dentro, soltar = threading.Event(), threading.Event()

    def ocupar():
        with db.turno_para_guardar():
            dentro.set()
            soltar.wait(5)
    hilo = threading.Thread(target=ocupar)
    hilo.start()
    dentro.wait(5)
    try:
        with pytest.raises(db.ErrorDatos, match="guardando"):
            db.crear_item(_item(), "ana")
    finally:
        soltar.set()
        hilo.join(5)
    assert _leer("Inventario") == []
