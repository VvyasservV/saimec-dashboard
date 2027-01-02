"""
Pruebas de `SheetsBackend` contra una hoja falsa: lo mismo que corre en producción,
sin red ni credenciales.
"""
from __future__ import annotations

import datetime as dt

import gspread
import pytest
from google.oauth2.service_account import Credentials
from hoja_falsa import HojaFalsa, LibroFalso

import database as db
from esquema import ESQUEMA

EVENTOS = ESQUEMA["Calendario"]


@pytest.fixture
def esperas(monkeypatch) -> list[float]:
    """Guarda cuánto habría esperado la app entre reintentos, sin esperar de verdad."""
    lista: list[float] = []
    monkeypatch.setattr(db.time, "sleep", lista.append)
    return lista


def _conectar(monkeypatch, libro: LibroFalso) -> db.SheetsBackend:
    class Cliente:
        def set_timeout(self, segundos: float) -> None:
            assert 0 < segundos <= 30

        def open_by_key(self, clave: str) -> LibroFalso:
            assert clave == "id-de-prueba"
            return libro

    monkeypatch.setattr(Credentials, "from_service_account_info", lambda info, scopes: object())
    monkeypatch.setattr(gspread, "authorize", lambda credenciales: Cliente())
    return db.SheetsBackend({}, "id-de-prueba")


def _evento(n: int, **cambios) -> dict:
    return {**dict.fromkeys(EVENTOS, ""), "id": f"EVT-{n}", "titulo": f"Evento {n}", **cambios}


def _calendario(n: int = 3) -> HojaFalsa:
    return HojaFalsa([EVENTOS] + [list(_evento(i).values()) for i in range(1, n + 1)],
                     cols=len(EVENTOS))


@pytest.fixture
def hoja() -> HojaFalsa:
    return _calendario()


@pytest.fixture
def backend(monkeypatch, hoja, esperas) -> db.SheetsBackend:
    return _conectar(monkeypatch, LibroFalso({"Calendario": hoja}))


def _ids(backend) -> list[str]:
    return [f["id"] for f in backend.leer("Calendario")]


# ---- Leer -----------------------------------------------------------------
def test_leer_devuelve_un_diccionario_por_fila(backend):
    assert backend.leer("Calendario")[0] == _evento(1)


def test_leer_ignora_filas_vacias_y_completa_las_cortas(backend, hoja):
    hoja.filas.insert(2, ["", " "])
    hoja.filas.append(["EVT-9"])
    filas = backend.leer("Calendario")
    assert [f["id"] for f in filas] == ["EVT-1", "EVT-2", "EVT-3", "EVT-9"]
    assert filas[-1]["titulo"] == ""


def test_leer_una_pestana_sin_nada(monkeypatch, esperas):
    assert _conectar(monkeypatch, LibroFalso({"Calendario": HojaFalsa()})).leer("Calendario") == []


# ---- Agregar --------------------------------------------------------------
def test_agregar_respeta_el_orden_real_de_las_columnas(monkeypatch, esperas):
    """Si alguien reacomoda columnas en Google, cada dato cae en la suya."""
    hoja = HojaFalsa([list(reversed(EVENTOS))], cols=len(EVENTOS))
    backend = _conectar(monkeypatch, LibroFalso({"Calendario": hoja}))
    backend.agregar("Calendario", _evento(7, lugar="Lab"))
    assert hoja.filas[1][list(reversed(EVENTOS)).index("lugar")] == "Lab"
    assert backend.leer("Calendario") == [_evento(7, lugar="Lab")]


def test_agregar_convierte_los_valores_que_sheets_no_entiende(backend):
    backend.agregar("Calendario", {"id": "EVT-4", "fecha": dt.date(2026, 12, 1), "hora": None,
                                   "titulo": True, "columna_que_no_existe": "x"})
    assert backend.leer("Calendario")[-1] == _evento(4, fecha="2026-12-01", titulo="TRUE")


def test_agregar_varios_usa_una_sola_llamada(backend, hoja):
    backend.agregar_varios("Calendario", [_evento(4), _evento(5)])
    assert _ids(backend) == [f"EVT-{i}" for i in range(1, 6)]
    assert hoja.llamadas.count("append_rows") == 1


# ---- Actualizar y eliminar ------------------------------------------------
def test_actualizar_solo_cambia_la_fila_y_las_columnas_pedidas(backend):
    assert backend.actualizar("Calendario", "id", "EVT-2", {"lugar": "Lab", "no_existe": "x"})
    assert backend.leer("Calendario") == [_evento(1), _evento(2, lugar="Lab"), _evento(3)]


def test_actualizar_o_eliminar_algo_que_no_existe_no_toca_nada(backend, hoja):
    assert backend.actualizar("Calendario", "id", "EVT-99", {"lugar": "Lab"}) is False
    assert backend.eliminar("Calendario", "id", "EVT-99") is False
    assert not {"batch_update", "delete_rows"} & set(hoja.llamadas)


def test_eliminar_borra_solo_esa_fila(backend):
    assert backend.eliminar("Calendario", "id", "EVT-2")
    assert _ids(backend) == ["EVT-1", "EVT-3"]


def test_eliminar_varios_no_se_recorre_al_borrar(backend):
    """Borrar de arriba hacia abajo movería los números de fila."""
    assert backend.eliminar_varios("Calendario", "id", {"EVT-1", "EVT-2"}) == 2
    assert _ids(backend) == ["EVT-3"]


def test_vaciar_conserva_los_encabezados(backend, hoja):
    backend.aplicar([("vaciar", "Calendario")])
    assert backend.leer("Calendario") == []
    assert hoja.filas[0] == EVENTOS
    backend.agregar("Calendario", _evento(1))
    assert _ids(backend) == ["EVT-1"]


# ---- Estructura -----------------------------------------------------------
def test_crea_la_pestana_que_falta(monkeypatch, esperas):
    libro = LibroFalso()
    backend = _conectar(monkeypatch, libro)
    backend.agregar("Calendario", _evento(1))
    assert libro.hojas["Calendario"].filas[0] == EVENTOS
    assert libro.hojas["Calendario"].congeladas == 1
    assert _ids(backend) == ["EVT-1"]


def test_agrega_las_columnas_nuevas_sin_mover_las_que_ya_estaban(monkeypatch, esperas):
    viejas = ["id", "titulo", "apunte propio"]
    hoja = HojaFalsa([viejas, ["EVT-1", "Evento 1", "no borrar"]], cols=len(viejas))
    backend = _conectar(monkeypatch, LibroFalso({"Calendario": hoja}))
    assert backend.actualizar("Calendario", "id", "EVT-1", {"lugar": "Lab"})
    assert hoja.filas[0][:3] == viejas
    assert set(EVENTOS) <= set(hoja.filas[0])
    fila = backend.leer("Calendario")[0]
    assert (fila["apunte propio"], fila["lugar"]) == ("no borrar", "Lab")


# ---- Reintentos -----------------------------------------------------------
@pytest.mark.parametrize("codigo", [429, 500, 502, 503])
def test_reintenta_cuando_google_esta_ocupado(backend, hoja, esperas, codigo):
    hoja.fallar("get_all_values", codigo, codigo)
    assert len(backend.leer("Calendario")) == 3
    assert len(esperas) == 2


def test_se_rinde_despues_de_cuatro_reintentos(backend, hoja, esperas):
    hoja.fallar("get_all_values", *[429] * 9)
    with pytest.raises(db.ErrorDatos, match="Intenta en un minuto"):
        backend.leer("Calendario")
    assert hoja.llamadas.count("get_all_values") == 5
    assert all(maximo / 2 <= e <= maximo for e, maximo in zip(esperas, [1, 2, 4, 8], strict=True))


def test_no_reintenta_si_falta_permiso(backend, hoja, esperas):
    hoja.fallar("get_all_values", 403)
    with pytest.raises(db.ErrorDatos, match="permiso"):
        backend.leer("Calendario")
    assert esperas == []


# ---- Un préstamo completo sobre Sheets -------------------------------------
def test_prestar_y_devolver_sobre_sheets(monkeypatch, esperas):
    libro = LibroFalso()
    backend = _conectar(monkeypatch, libro)
    backend.agregar("Inventario", {"id": "INV-0001", "nombre": "Cautín", "cantidad": 1,
                                   "estado": "Disponible"})
    monkeypatch.setattr(db, "obtener_backend", lambda: backend)
    db.invalidar_cache()
    try:
        assert db.prestar_item("inv-0001", "ana")[0]
        assert backend.leer("Inventario")[0]["prestado_a"] == "ana"
        ok, mensaje = db.prestar_item("INV-0001", "beto")
        assert not ok and "ana" in mensaje
        assert db.devolver_item("INV-0001", "ana")[0]
        assert backend.leer("Inventario")[0]["estado"] == "Disponible"
        assert [p["estado"] for p in backend.leer("Prestamos")] == ["Devuelto"]
    finally:
        db.invalidar_cache()
