"""Google lento, caído o sin permiso: nada queda a medias ni repetido y el mensaje se entiende."""
from __future__ import annotations

import uuid

import pytest
import requests
from conftest import RAIZ
from google.auth.exceptions import RefreshError, TransportError
from hoja_falsa import HojaFalsa, LibroFalso
from streamlit.testing.v1 import AppTest
from test_concurrencia import _item, _leer, libro  # noqa: F401
from test_sheets_backend import _calendario, _conectar, _evento, _ids, backend, esperas, hoja  # noqa: F401

import database as db
from esquema import ESQUEMA, ESTADO_PRESTADO, LLAVES

SIN_RED = requests.exceptions.ConnectionError("sin red")


# ---- Reintentos -------------------------------------------------------------
@pytest.mark.parametrize("error", [503, 500, requests.exceptions.ReadTimeout("lento"), SIN_RED])
@pytest.mark.parametrize("metodo, guardar", [
    ("append_row", lambda b: b.agregar("Calendario", _evento(4))),
    ("append_rows", lambda b: b.agregar_varios("Calendario", [_evento(4), _evento(5)]))])
def test_si_google_guardo_pero_respondio_error_no_se_repite(backend, hoja, error, metodo, guardar):  # noqa: F811
    hoja.guardar_y_fallar(metodo, error)
    guardar(backend)
    ids = _ids(backend)
    assert "EVT-4" in ids and len(ids) == len(set(ids))


def test_si_google_no_guardo_se_vuelve_a_intentar(backend, hoja):  # noqa: F811
    hoja.fallar("append_row", 503, 429)
    backend.agregar("Calendario", _evento(4))
    assert _ids(backend).count("EVT-4") == 1


def test_las_horas_trabajadas_tampoco_se_repiten(libro, esperas):  # noqa: F811
    libro.hojas["Actividad"].guardar_y_fallar("append_row", 503)
    db.registrar_trabajo("ana", "Soldé la tarjeta", 2)
    assert [f["horas"] for f in _leer("Actividad")] == [2]


@pytest.mark.parametrize("guardo", [True, False])
def test_dos_registros_iguales_en_el_mismo_segundo_se_guardan_los_dos(libro, esperas, monkeypatch, guardo):  # noqa: F811
    """Al reintentar, el registro anterior no se confunde con el que se está guardando."""
    monkeypatch.setattr(db, "ahora_txt", lambda **_: "2027-01-01 12:00:00")
    db.registrar_trabajo("ana", "Revisión", 1)
    hoja_act = libro.hojas["Actividad"]  # noqa: F811
    (hoja_act.guardar_y_fallar if guardo else hoja_act.fallar)("append_row", 503)
    db.registrar_trabajo("ana", "Revisión", 1)
    filas = _leer("Actividad")
    assert len(filas) == 2 and len({f["id"] for f in filas}) == 2


def test_dos_registros_con_id_parecido_se_guardan_los_dos(libro, esperas, monkeypatch):  # noqa: F811
    """El ID va completo: recortado, dos registros podrían coincidir y el segundo se daría por guardado."""
    ids = iter([uuid.UUID(f"abcdef12-0000-4000-8000-00000000000{n}") for n in (1, 2)])
    monkeypatch.setattr(db.uuid, "uuid4", lambda: next(ids))
    db.registrar_trabajo("ana", "Soldé la tarjeta", 2)
    libro.hojas["Actividad"].fallar("append_row", 503)
    db.registrar_trabajo("ana", "Programé el PID", 3)
    assert [f["horas"] for f in _leer("Actividad")] == [2, 3]


def test_cada_pestana_tiene_una_columna_que_identifica_la_fila():
    """Sin ella, al reintentar no se puede saber si la fila ya se guardó."""
    assert {h: LLAVES.get(h) in columnas for h, columnas in ESQUEMA.items()} == dict.fromkeys(ESQUEMA, True)


def test_la_bitacora_que_ya_existe_recibe_la_columna_sin_perder_filas(monkeypatch, esperas):  # noqa: F811
    vieja = ["fecha_hora", "usuario", "modulo", "descripcion", "horas", "tipo"]
    fila = ["2026-12-01 10:00:00", "ana", "Trabajo manual", "Revisión", 1, "Manual"]
    libro_viejo = LibroFalso()
    libro_viejo.hojas["Actividad"] = HojaFalsa([vieja, fila])
    b = _conectar(monkeypatch, libro_viejo)
    b.agregar("Actividad", {**dict(zip(vieja, fila)), "id": "ACT-1"})
    filas = b.leer("Actividad")
    assert list(filas[0]) == [*vieja, "id"]
    assert [f["id"] for f in filas] == ["", "ACT-1"] and filas[0]["descripcion"] == "Revisión"


def test_borrar_con_respuesta_perdida_no_borra_la_siguiente_fila(backend, hoja):  # noqa: F811
    hoja.guardar_y_fallar("delete_rows", 503)
    assert backend.eliminar("Calendario", "id", "EVT-2")
    assert _ids(backend) == ["EVT-1", "EVT-3"]


@pytest.mark.parametrize("accion", [
    lambda b: b.leer("Calendario"), lambda b: b.agregar("Calendario", _evento(9)),
    lambda b: b.actualizar("Calendario", "id", "EVT-1", {"lugar": "x"}),
    lambda b: b.eliminar("Calendario", "id", "EVT-1"),
    lambda b: b.aplicar([("borrar", "Calendario", {"EVT-1"})])])
def test_con_google_saturado_se_hacen_cinco_llamadas_como_maximo(monkeypatch, esperas, accion):  # noqa: F811
    hoja, libro = _calendario(), LibroFalso()  # noqa: F811
    libro.hojas["Calendario"] = hoja
    b = _conectar(monkeypatch, libro)
    for m in ("get_all_values", "row_values", "col_values", "append_row", "batch_update", "delete_rows"):
        hoja.fallar(m, *[429] * 200)
    libro.fallar("batch_update", *[429] * 200)
    libro.llamadas.clear()
    with pytest.raises(db.ErrorDatos, match="Intenta en un minuto"):
        accion(b)
    assert len(hoja.llamadas) + libro.llamadas.count("batch_update") <= 5


def test_no_insiste_mas_de_veinte_segundos(backend, hoja, esperas, monkeypatch):  # noqa: F811
    reloj = iter(range(0, 10_000, 15))           # cada petición tarda 15 s
    monkeypatch.setattr(db.time, "monotonic", lambda: next(reloj))
    hoja.fallar("get_all_values", *[SIN_RED] * 9)
    with pytest.raises(db.ErrorDatos):
        backend.leer("Calendario")
    assert hoja.llamadas.count("get_all_values") == 2


@pytest.mark.parametrize("error", [SIN_RED, requests.exceptions.ReadTimeout("lento"),
                                   TransportError("sin red")])
def test_una_lectura_sin_red_se_reintenta(backend, hoja, error):  # noqa: F811
    hoja.fallar("get_all_values", error)
    assert len(backend.leer("Calendario")) == 3


def test_si_no_se_sabe_si_se_guardo_pide_revisar(backend, hoja):  # noqa: F811
    hoja.fallar("append_row", *[503] * 9)
    with pytest.raises(db.ErrorDatos, match="antes de repetirlo"):
        backend.agregar("Calendario", _evento(4))


# ---- Todo o nada --------------------------------------------------------------
def _como_quedo() -> tuple:
    item, = _leer("Inventario")
    return item["estado"], item["prestado_a"], [p["estado"] for p in _leer("Prestamos")]


def test_prestar_y_devolver_no_quedan_a_medias(libro, esperas):  # noqa: F811
    iid = db.crear_item(_item(), "admin")
    libro.fallar("batch_update", 400)
    with pytest.raises(db.ErrorDatos):
        db.prestar_item(iid, "ana")
    assert _como_quedo() == ("Disponible", "", [])

    libro.guardar_y_fallar("batch_update", 503)          # guardó, pero la respuesta se perdió
    assert db.prestar_item(iid, "ana")[0]
    assert _como_quedo() == (ESTADO_PRESTADO, "ana", ["Activo"])

    libro.fallar("batch_update", 400)
    with pytest.raises(db.ErrorDatos):
        db.devolver_item(iid, "ana")
    assert _como_quedo() == (ESTADO_PRESTADO, "ana", ["Activo"])
    assert db.devolver_item(iid, "ana")[0]
    assert _como_quedo() == ("Disponible", "", ["Devuelto"])


def test_borrar_todo_borra_todo_o_nada(libro, esperas):  # noqa: F811
    for usuario in ("admin", "ana", "beto"):
        db.crear_usuario({"usuario": usuario, "nombre": usuario, "rol": "Miembro"}, "admin")
    iid = db.crear_item(_item(), "admin")
    db.prestar_item(iid, "ana")
    antes = {h: _leer(h) for h in libro.hojas}
    libro.fallar("batch_update", 400)
    with pytest.raises(db.ErrorDatos):
        db.borrar_todo("admin")
    assert {h: _leer(h) for h in libro.hojas} == antes
    db.borrar_todo("admin")
    assert [u["usuario"] for u in _leer("Usuarios")] == ["admin"]
    assert _como_quedo() == ("Disponible", "", [])
    assert len(_leer("Actividad")) == 1


def test_en_demo_los_cambios_juntos_tambien_son_todo_o_nada(demo_limpio):
    b = db.obtener_backend()
    antes = b.leer("Prestamos")
    with pytest.raises(db.ErrorDatos):
        b.aplicar([("agregar", "Prestamos", [{"id": "PRE-X"}]),
                   ("actualizar", "Inventario", {"INV-9999": {"estado": "Prestado"}})])
    assert b.leer("Prestamos") == antes


def test_si_falta_una_fila_no_se_guarda_el_resto(libro):  # noqa: F811
    with pytest.raises(db.ErrorDatos, match="ya no existe"):
        db.obtener_backend().aplicar([
            ("agregar", "Prestamos", [{"id": "PRE-X"}]),
            ("actualizar", "Inventario", {"INV-9999": {"estado": ESTADO_PRESTADO}})])
    assert _leer("Prestamos") == []


# ---- Mensajes -------------------------------------------------------------------
@pytest.mark.parametrize("error, texto", [
    (403, "permiso"), (503, "Intenta en un minuto"), (RefreshError("invalid_grant"), "cuenta de servicio")])
def test_cada_fallo_de_google_se_explica(monkeypatch, esperas, error, texto):  # noqa: F811
    hoja = _calendario()  # noqa: F811
    b = _conectar(monkeypatch, LibroFalso({"Calendario": hoja}))
    hoja.fallar("get_all_values", *[error] * 9)
    with pytest.raises(db.ErrorDatos, match=texto):
        b.leer("Calendario")


@pytest.mark.parametrize("error, texto", [(PermissionError(), "permiso"), (SIN_RED, "Intenta en un minuto")])
def test_si_no_se_puede_abrir_la_hoja_se_explica(monkeypatch, esperas, error, texto):  # noqa: F811
    import gspread
    _conectar(monkeypatch, LibroFalso())

    class Cliente:
        def set_timeout(self, _s):
            pass

        def open_by_key(self, _clave):
            raise error
    monkeypatch.setattr(gspread, "authorize", lambda _c: Cliente())
    with pytest.raises(db.ErrorDatos, match=texto):
        db.SheetsBackend({}, "id-de-prueba")


def test_el_login_explica_que_google_no_responde(demo_limpio, monkeypatch):
    def caido(_nombre):
        raise db.ErrorDatos("No pudimos conectar con Google. Intenta en un minuto.")
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()
    monkeypatch.setattr(db.obtener_backend(), "leer", caido)
    db.invalidar_cache()
    next(w for w in at.text_input if w.label == "Usuario").input("admin")
    next(w for w in at.text_input if w.label == "Contraseña").input("admin123")
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    assert not at.exception
    assert any("Intenta en un minuto" in e.value for e in at.error)
    assert next(w for w in at.text_input if w.label == "Usuario")      # el formulario sigue ahí
