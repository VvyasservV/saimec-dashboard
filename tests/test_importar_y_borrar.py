"""Importar un Excel sin duplicar y borrar todo solo después de descargar un respaldo."""
from __future__ import annotations

import io
from types import SimpleNamespace

import openpyxl
import pytest
from streamlit.testing.v1 import AppTest
from test_nuevos import _entrar, _ir

import database as db


def _pagina_importar():
    import streamlit as st

    from vistas import inventario
    inventario._importar({"usuario": "admin"}, "Taller SAIMEC", ["Taller SAIMEC", "Lab"])
    st.write("fin")


def _excel(*nombres: str) -> bytes:
    libro_x = openpyxl.Workbook()
    for fila in [("Descripción", "Cantidad"), *((n, 1) for n in nombres)]:
        libro_x.active.append(fila)
    buf = io.BytesIO()
    libro_x.save(buf)
    return buf.getvalue()


def _boton_importar(at):
    return next(b for b in at.button if b.label.startswith("Importar"))


@pytest.fixture
def subir_excel(demo_limpio, monkeypatch):
    import streamlit as st
    tipos = []

    def con(*nombres):
        contenido = _excel(*nombres)      # una sola vez: el .xlsx lleva la hora en que se creó

        def uploader(*_a, type, **_kw):
            tipos.extend(type)
            return SimpleNamespace(getvalue=lambda: contenido)
        monkeypatch.setattr(st, "file_uploader", uploader)
        return AppTest.from_function(_pagina_importar, default_timeout=30).run()
    con.tipos = tipos
    return con


def test_importar_dos_veces_el_mismo_excel_no_duplica(subir_excel, monkeypatch):
    import streamlit as st
    antes = len(db.leer_df("Inventario"))
    real = db.importar_items

    def con_marca(*a):           # si un doble clic reinicia la página aquí, el botón ya está apagado
        assert list(st.session_state["inv_importados"].values()) == [""]
        return real(*a)
    monkeypatch.setattr(db, "importar_items", con_marca)
    at = subir_excel("Broca azul", "Broca roja")
    _boton_importar(at).click()
    at.run()
    assert _boton_importar(at).disabled and at.success
    assert len(db.leer_df("Inventario")) == antes + 2
    assert set(subir_excel.tipos) == {"xlsx"}


def test_si_falla_la_importacion_se_puede_repetir(subir_excel, monkeypatch):
    at = subir_excel("Broca azul")
    real = db.importar_items

    def falla(*_a):
        raise db.ErrorDatos("Google no responde")
    monkeypatch.setattr(db, "importar_items", falla)
    _boton_importar(at).click()
    at.run()
    assert at.error and not _boton_importar(at).disabled
    monkeypatch.setattr(db, "importar_items", real)
    _boton_importar(at).click()
    at.run()
    assert at.success


def test_importar_avisa_de_lo_que_ya_existe(subir_excel):
    db.crear_item({"nombre": "Broca Azul", "cantidad": 1, "estado": "Disponible", "inventario": "Taller SAIMEC"}, "admin")
    at = subir_excel("broca azul ", "Broca roja")
    aviso = " ".join(w.value for w in at.warning)
    assert "broca azul" in aviso.lower() and "roja" not in aviso


# ---- Respaldo antes de borrar todo ---------------------------------------------------
def test_borrar_todo_pide_respaldo_y_el_nombre_de_la_asociacion(demo_limpio):
    at = _ir(_entrar("admin", "admin123"), "Usuarios")

    def borrar():
        return next(b for b in at.button if b.label == "Borrar todo")

    def escribir(texto):
        next(w for w in at.text_input if "SAIMEC para confirmar" in w.label).input(texto)
        at.run()
    escribir("SAIMEC")
    assert borrar().disabled                       # falta el respaldo
    next(b for b in at.button if b.label == "Preparar respaldo").click()
    at.run()
    assert not at.exception and borrar().disabled  # preparado, pero sin descargar
    at.session_state["respaldo_descargado"] = True
    escribir("BORRAR")
    assert borrar().disabled
    escribir("saimec")
    assert not borrar().disabled
    borrar().click()
    at.run()
    assert list(db.leer_df("Usuarios")["usuario"]) == ["admin"]
    assert borrar().disabled                       # otro borrado pide otro respaldo


def test_el_respaldo_trae_todo_menos_las_contrasenas(demo_limpio):
    import exportar_powerbi
    foto = "data:image/jpeg;base64," + "A" * 40_000
    db.actualizar_usuario("miembro", {"nombre": "=1+1", "carrera": "Meca\x0btrónica",
                                      "foto_url": foto}, "admin")
    crudo = exportar_powerbi.generar_respaldo()
    libro_x = openpyxl.load_workbook(io.BytesIO(crudo))
    assert set(libro_x.sheetnames) == {"Leeme", *db.ESQUEMA}
    hojas = {n: list(libro_x[n].iter_rows(values_only=True)) for n in db.ESQUEMA}
    for nombre, filas in hojas.items():
        assert len(filas) == 1 + len(db.obtener_backend().leer(nombre)), nombre
    assert "password_hash" not in hojas["Usuarios"][0]
    fila = dict(zip(hojas["Usuarios"][0], next(f for f in hojas["Usuarios"] if f[0] == "miembro")))
    assert fila["nombre"] == "=1+1" and fila["carrera"] == "Mecatrónica"
    assert fila["foto_url"] + fila["foto_url (2)"] == foto       # Excel corta en 32,767 letras
    assert not any(c.data_type == "f" for h in libro_x for f in h.iter_rows() for c in f)
