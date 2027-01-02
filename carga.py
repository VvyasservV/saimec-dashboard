"""
carga.py
========
Pantallas de carga (skeletons): la silueta de cada sección mientras se leen sus datos.

Streamlit deja en pantalla lo anterior hasta que la sección nueva termina. Con Google eso toma
unos segundos en los que parece que no pasa nada, así que al cambiar de sección `app.py` muestra
la silueta, lee las pestañas de esa sección y luego la dibuja de una vez. Si los datos ya están
en memoria no aparece, y dentro de la misma sección tampoco: taparía lo que se está viendo.
"""
from __future__ import annotations

from typing import NamedTuple

import streamlit as st

import database as db
from componentes import esc, logo, recorte


# ---------------------------------------------------------------------------
# Piezas. Usan las mismas rejillas de styles.css que las reales, para que nada
# brinque al llegar los datos ni en el celular.
# ---------------------------------------------------------------------------
def _bloque(ancho: str, alto: str = "1rem", clase: str = "") -> str:
    return f"<div class='esq {clase}' style='width:{ancho};height:{alto}'></div>"


def _encabezado(escudo: bool = False) -> str:
    insignia = _bloque("84px", "84px") if escudo else ""
    return (f"<div class='encabezado'><div class='encabezado-izq'>{insignia}<div>"
            f"{_bloque('14rem', '2.9rem', 'esq-titulo')}{_bloque('min(26rem, 70vw)', '1.9rem', 'esq-sub')}"
            "</div></div></div>")


def _metricas(cuantas: int = 4) -> str:
    una = f"<div class='esq-panel esq-metrica'>{_bloque('55%')}{_bloque('40%', '2rem')}{_bloque('70%', '.7rem')}</div>"
    return f"<div class='grid-metricas'>{una * cuantas}</div>"


def _graficas(alto: str = "17rem") -> str:
    una = f"<div class='esq-panel'>{_bloque('45%', '1.5rem')}{_bloque('100%', alto)}</div>"
    return f"<div class='esq-dos'>{una * 2}</div>"


def _barra() -> str:
    return _bloque("100%", "2.7rem", "esq-barra")


def _pestanas(cuantas: int = 2) -> str:
    return f"<div class='esq-fila'>{_bloque('9rem', '2.3rem') * cuantas}</div>"


def _avisos(cuantos: int = 2) -> str:
    return f"<div class='esq-panel'>{_bloque('45%', '1.5rem')}{_bloque('80%')}{_bloque('35%', '.7rem')}</div>" * cuantos


def _tarjetas(rejilla: str, alto: str, cuantas: int = 6) -> str:
    una = f"<div class='esq-panel'>{_bloque('100%', alto)}{_bloque('75%')}{_bloque('45%', '.7rem')}</div>"
    return f"<div class='{rejilla}'>{una * cuantas}</div>"


def _campos(filas: int = 1, columnas: int = 2) -> str:
    uno = f"<div>{_bloque('40%', '.8rem')}{_bloque('100%', '2.5rem')}</div>"
    return f"<div class='esq-campos' style='--columnas:{columnas}'>{uno * (filas * columnas)}</div>"


def _tabla(filas: int = 8) -> str:
    return f"<div class='esq-panel'>{_bloque('100%', '1.6rem') * filas}</div>"


# ---------------------------------------------------------------------------
# Secciones del menú: qué pestañas del Sheet leen y cómo se ven
# ---------------------------------------------------------------------------
class Seccion(NamedTuple):
    pestanas: tuple[str, ...]
    piezas: tuple[str, ...]


SECCIONES: dict[str, Seccion] = {
    "Inicio": Seccion(("Usuarios", "Proyectos", "Gastos", "Inventario", "Avisos", "Calendario"),
                      (_encabezado(escudo=True), _avisos(2), _metricas(), _graficas())),
    "Avisos": Seccion(("Usuarios", "Proyectos", "Avisos"), (_encabezado(), _barra(), _avisos(3))),
    "Proyectos": Seccion(("Usuarios", "Proyectos", "Post_its"),
                         (_encabezado(), _metricas(), _graficas(), _barra())),
    "Fotos de eventos": Seccion(("Usuarios", "Archivos", "Calendario"),
                                (_encabezado(), _barra(), _campos(1, 1), _tarjetas("galeria", "9rem"))),
    "Documentos": Seccion(("Usuarios", "Archivos", "Carpetas"),
                          (_encabezado(), _barra(), _pestanas(3), _tarjetas("galeria", "9rem", 4))),
    "Horarios": Seccion(("Usuarios", "Horarios"), (_encabezado(), _pestanas(), _tabla(12))),
    "Miembros": Seccion(("Usuarios", "Proyectos"),
                        (_encabezado(), _campos(1, 3), _tarjetas("grid-miembros", "13rem"))),
    "Inventario": Seccion(("Usuarios", "Inventario", "Prestamos"),
                          (_encabezado(), _pestanas(3), _metricas(), _graficas(), _tarjetas("inv-grid", "6rem"))),
    "Finanzas": Seccion(("Usuarios", "Gastos", "Proyectos"),
                        (_encabezado(), _metricas(), _barra(), _graficas())),
    "Actividad": Seccion(("Usuarios", "Actividad", "Proyectos", "Calendario", "Archivos"),
                         (_encabezado(), _pestanas(5), _metricas(3), _tarjetas("grid-semaforo", "2rem"))),
    "Mi perfil": Seccion(("Usuarios",),
                         (_encabezado(), _bloque("116px", "116px"), _campos(3))),
    "Usuarios": Seccion(("Usuarios", "Actividad", "Avisos", "Horarios", "Carpetas", "Archivos"),
                        (_encabezado(), _barra(), _barra(), _tabla())),
    "Reportes": Seccion(("Usuarios", "Reportes"), (_encabezado(), _pestanas(3), _metricas(), _avisos(3))),
    "Manual de usuario": Seccion((), (_encabezado(), _pestanas(4), _tabla())),
}
_ACCESO = ("<div class='esq-acceso'>", _pestanas(), "<div class='esq-panel'>", _campos(2, 1),
           _bloque("100%", "2.7rem"), "</div></div>")


def silueta(forma: str) -> str:
    """HTML de la pantalla de carga de una sección, o de la de entrada («Acceso»)."""
    if forma == "Acceso":
        # El escudo y el nombre no dependen de los datos: salen desde el principio
        marca = f"<div class='login-marca'>{logo('negro', 'login-escudo')}{recorte('SAI MEC')}</div>"
        aviso, clase, piezas = "Cargando SAIMEC…", "esq-aviso", _ACCESO
    else:
        marca, aviso, clase = "", f"Cargando {forma}…", "esq-oculto"
        piezas = SECCIONES[forma].piezas
    return (f"<div class='esqueleto'>{marca}<div class='{clase}' role='status'>{esc(aviso)}</div>"
            f"<div class='esq-dibujo' aria-hidden='true'>{''.join(piezas)}</div></div>")


class Carga:
    """El lugar de la página donde se pone y se quita la pantalla de carga."""

    def __init__(self) -> None:
        self._hueco = st.empty()

    def mostrar(self, forma: str) -> None:
        self._hueco.markdown(silueta(forma), unsafe_allow_html=True)

    def quitar(self) -> None:
        self._hueco.empty()

    def cambiar(self) -> None:
        """Quita la silueta para dibujar otra sección. Deja una marca que oculta lo que quede
        de la anterior, que si no asoma un instante (styles.css)."""
        self.quitar()
        self._hueco.markdown("<span class='esq-cambio'></span>", unsafe_allow_html=True)


def por_leer(seccion: str) -> list[str]:
    """Pestañas de la sección que todavía hay que pedirle a Google."""
    return [p for p in SECCIONES[seccion].pestanas if not db.en_memoria(p)]
