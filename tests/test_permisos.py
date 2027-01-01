"""
Matriz de permisos. Está escrita a mano a propósito: si alguien cambia un permiso en
`auth.py`, tiene que cambiarlo también aquí y queda a la vista en la revisión.
"""
from __future__ import annotations

import pytest

import auth
from esquema import (DIRECTIVA_APROBADA, DIRECTIVA_SOLICITADA, ROL_ADMIN, ROL_LIDER,
                     ROL_MIEMBRO)

MIEMBRO = {"postits.crear", "inventario.prestar", "finanzas.registrar_egreso", "archivos.subir",
           "reportes.enviar"}
LIDER = MIEMBRO | {"proyectos.crear", "avisos.publicar", "archivos.carpetas",
                   "discord.recordatorio", "calendario.gestionar", "actividad.ver_todos"}
DIRECTIVA = LIDER | {"proyectos.eliminar", "proyectos.editar_todos", "proyectos.presupuesto",
                     "postits.moderar", "inventario.gestionar", "finanzas.ver",
                     "finanzas.registrar_ingreso", "finanzas.eliminar", "avisos.eliminar_todos",
                     "archivos.eliminar_todos"}
ADMIN = DIRECTIVA | {"usuarios.gestionar", "reportes.gestionar"}


@pytest.fixture
def entrar(monkeypatch):
    def _entrar(rol: str | None, directiva: str = "", usuario: str = "ana") -> None:
        sesion = {} if rol is None else {
            "usuario": {"usuario": usuario, "rol": rol, "directiva": directiva}}
        monkeypatch.setattr(auth.st, "session_state", sesion)
    return _entrar


def _permitidos() -> set[str]:
    return {p for p in ADMIN | set(auth.PERMISOS) | auth.PERMISOS_DIRECTIVA if auth.puede(p)}


@pytest.mark.parametrize("rol,directiva,esperados", [
    (ROL_ADMIN, "", ADMIN),
    (ROL_LIDER, "", LIDER),
    (ROL_MIEMBRO, "", MIEMBRO),
    (ROL_LIDER, DIRECTIVA_APROBADA, DIRECTIVA),
    (ROL_MIEMBRO, DIRECTIVA_APROBADA, DIRECTIVA),
    (ROL_MIEMBRO, DIRECTIVA_SOLICITADA, MIEMBRO),      # pedirlo no da acceso
    ("Rol inventado", "", set()),
    (None, "", set()),                                 # sin sesión
])
def test_matriz_de_permisos(entrar, rol, directiva, esperados):
    entrar(rol, directiva)
    assert _permitidos() == esperados


def test_un_permiso_que_no_existe_se_niega(entrar):
    entrar(ROL_ADMIN)
    assert not auth.puede("finanzas.borrar_todo_el_dinero")


@pytest.mark.parametrize("rol,directiva,propio,ajeno", [
    (ROL_ADMIN, "", True, True),
    (ROL_LIDER, "", True, False),
    (ROL_MIEMBRO, "", False, False),                   # figurar como líder no basta
    (ROL_MIEMBRO, DIRECTIVA_APROBADA, True, True),
    (None, "", False, False),
])
def test_quien_puede_editar_un_proyecto(entrar, rol, directiva, propio, ajeno):
    entrar(rol, directiva)
    assert auth.puede_editar_proyecto({"lider": "ana"}) is propio
    assert auth.puede_editar_proyecto({"lider": "beto"}) is ajeno
