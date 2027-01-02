"""Google Drive sin red, sin permiso o a medias."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
import requests
from google.auth.exceptions import RefreshError, TransportError
from test_nuevos import _entrar, _ir

import database as db
import drive

SIN_RED = requests.exceptions.ConnectionError("sin red")


class _SesionDrive:
    def __init__(self, responder):
        self.responder, self.envios = responder, 0

    def _pedir(self, *_a, **_kw):
        self.envios += 1
        return self.responder(self.envios)
    get = post = patch = put = _pedir


def _respuesta(codigo: int, datos: dict | None = None, **encabezados):
    return SimpleNamespace(status_code=codigo, headers=encabezados, content=b"{}", text="",
                           json=lambda: datos or {})


def _con_drive(monkeypatch, responder) -> _SesionDrive:
    sesion = _SesionDrive(responder)
    monkeypatch.setattr(drive, "_sesion", lambda: sesion)
    monkeypatch.setattr(drive, "configurado", lambda: True)
    monkeypatch.setattr(time, "sleep", lambda _s: None)
    return sesion


@pytest.mark.parametrize("error, texto", [
    (RefreshError("invalid_grant: Token has been expired or revoked."), "autorizar_drive.py"),
    (TransportError("sin red"), "Intenta en un minuto"), (SIN_RED, "Intenta en un minuto")])
@pytest.mark.parametrize("accion", [
    lambda: drive.subir(b"x", "a.txt", "text/plain", "C"), lambda: drive.mandar_a_papelera("A"),
    lambda: drive.crear_carpeta("Actas"), lambda: drive._buscar_carpeta("Actas", None)])
def test_drive_sin_permiso_o_sin_red_se_explica(monkeypatch, error, texto, accion):
    def falla(_n):
        raise error
    _con_drive(monkeypatch, falla)
    with pytest.raises(drive.ErrorDrive, match=texto):
        accion()


def test_una_subida_que_no_avanza_se_detiene(monkeypatch):
    sesion = _con_drive(monkeypatch, lambda n: _respuesta(200, Location="https://subir") if n == 1
                        else _respuesta(308) if n < 60 else pytest.fail("sigue enviando"))
    with pytest.raises(drive.ErrorDrive, match="no avanza"):
        drive.subir(b"x" * (6 * 1024 * 1024), "v.mp4", "video/mp4", "C")
    assert sesion.envios == 1 + 5


def test_una_subida_lenta_que_si_avanza_termina(monkeypatch):
    mb = 1024 * 1024

    def responder(n):
        if n == 1:
            return _respuesta(200, Location="https://subir")
        if n > 12:
            return _respuesta(200, {"id": "ABC"})
        return _respuesta(308) if n % 2 else _respuesta(308, Range=f"bytes=0-{n // 2 * mb - 1}")
    _con_drive(monkeypatch, responder)
    assert drive.subir(b"x" * (7 * mb), "v.mp4", "video/mp4", "C")["id"] == "ABC"


@pytest.mark.parametrize("codigo, queda", [(500, True), (200, False), (404, False)])
def test_el_archivo_solo_se_quita_si_drive_lo_mando_a_la_papelera(demo_limpio, monkeypatch, codigo, queda):
    """Con 404 el archivo ya no está en Drive: quitar la fila es lo correcto."""
    carpeta = db.crear_carpeta("Actas", "", "admin")
    aid = db.registrar_archivo({"seccion": "Documento", "titulo": "Acta", "carpeta_id": carpeta,
                                "url": "https://drive.google.com/x", "drive_id": "D1"}, "admin")
    at = _ir(_entrar("admin", "admin123"), "Documentos")
    _con_drive(monkeypatch, lambda _n: _respuesta(codigo))
    selector = next(s for s in at.selectbox if s.label == "Archivo")
    selector.select(aid)
    next(b for b in at.button if b.label == "Eliminar").click()
    at.run()
    assert not at.exception
    assert (aid in set(db.leer_df("Archivos")["id"])) is queda
    assert any("No se eliminó" in e.value for e in at.error) is queda
