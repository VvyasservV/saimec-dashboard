"""
Google Sheets en memoria para probar `SheetsBackend` sin red ni credenciales.

Cada llamada se compara con la firma real de gspread: si la app usa un parámetro que
la librería no acepta, la prueba falla aunque aquí no haga falta ese parámetro.
"""
from __future__ import annotations

import inspect
import json
import re

import gspread
import requests
from gspread.exceptions import APIError, WorksheetNotFound
from gspread.utils import a1_to_rowcol


def error_de_google(codigo: int) -> APIError:
    r = requests.Response()
    r.status_code = codigo
    r._content = json.dumps({"error": {"code": codigo, "message": "simulado",
                                       "status": "SIMULADO"}}).encode()
    return APIError(r)


class _ConRegistro:
    """Anota las llamadas y lanza los errores que la prueba haya programado."""
    _real: type

    def __init__(self):
        self.llamadas: list[str] = []
        self._errores: dict[str, list[int]] = {}

    def fallar(self, metodo: str, *codigos: int) -> None:
        """Las siguientes llamadas a `metodo` responden con estos códigos, en orden."""
        self._errores[metodo] = list(codigos)

    def _anotar(self, metodo: str, *args, **kwargs) -> None:
        inspect.signature(getattr(self._real, metodo)).bind(self, *args, **kwargs)
        self.llamadas.append(metodo)
        if self._errores.get(metodo):
            raise error_de_google(self._errores[metodo].pop(0))


class HojaFalsa(_ConRegistro):
    _real = gspread.Worksheet

    def __init__(self, filas: list[list] | None = None, rows: int = 500, cols: int = 26):
        super().__init__()
        self.filas = [list(f) for f in filas or []]
        self.row_count, self.col_count = rows, cols
        self.congeladas = 0

    # ---- Lecturas ---------------------------------------------------------
    def get_all_values(self, **kw) -> list[list]:
        self._anotar("get_all_values", **kw)
        ancho = max((len(f) for f in self.filas), default=0)
        return [f + [""] * (ancho - len(f)) for f in self.filas]

    def row_values(self, fila: int) -> list[str]:
        self._anotar("row_values", fila)
        return self._sin_vacios_al_final(self.filas[fila - 1] if fila <= len(self.filas) else [])

    def col_values(self, col: int) -> list[str]:
        self._anotar("col_values", col)
        return self._sin_vacios_al_final([f[col - 1] if col <= len(f) else "" for f in self.filas])

    @staticmethod
    def _sin_vacios_al_final(valores: list) -> list[str]:
        valores = [str(v) for v in valores]
        while valores and valores[-1] == "":
            valores.pop()
        return valores

    # ---- Escrituras -------------------------------------------------------
    def append_row(self, valores: list, **kw) -> None:
        self._anotar("append_row", valores, **kw)
        self._agregar([valores])

    def append_rows(self, filas: list[list], **kw) -> None:
        self._anotar("append_rows", filas, **kw)
        self._agregar(filas)

    def _agregar(self, filas: list[list]) -> None:
        while self.filas and not any(str(c) for c in self.filas[-1]):
            self.filas.pop()
        self.filas += [list(f) for f in filas]
        self.row_count = max(self.row_count, len(self.filas))

    def update(self, valores: list[list], rango: str) -> None:
        self._anotar("update", valores, rango)
        self._escribir(rango, valores)

    def batch_update(self, datos: list[dict], **kw) -> None:
        self._anotar("batch_update", datos, **kw)
        for d in datos:
            self._escribir(d["range"], d["values"])

    def _escribir(self, rango: str, valores: list[list]) -> None:
        fila, col = a1_to_rowcol(rango.split(":")[0])
        for i, renglon in enumerate(valores):
            for j, v in enumerate(renglon):
                f, c = fila + i, col + j
                if f > self.row_count or c > self.col_count:
                    raise error_de_google(400)        # fuera de la cuadrícula
                while len(self.filas) < f:
                    self.filas.append([])
                destino = self.filas[f - 1]
                destino += [""] * (c - len(destino))
                destino[c - 1] = v

    def delete_rows(self, fila: int) -> None:
        self._anotar("delete_rows", fila)
        if self.row_count - 1 <= self.congeladas:
            raise error_de_google(400)   # Sheets no deja borrar todas las filas no congeladas
        del self.filas[fila - 1]
        self.row_count -= 1

    def batch_clear(self, rangos: list[str]) -> None:
        self._anotar("batch_clear", rangos)
        for r in rangos:
            (f1, c1), (f2, c2) = (a1_to_rowcol(x) for x in re.split(":", r))
            for f in self.filas[f1 - 1:f2]:
                for c in range(c1 - 1, min(c2, len(f))):
                    f[c] = ""

    def add_cols(self, n: int) -> None:
        self._anotar("add_cols", n)
        self.col_count += n

    def freeze(self, **kw) -> None:
        self._anotar("freeze", **kw)
        self.congeladas = kw.get("rows", 0)


class LibroFalso(_ConRegistro):
    _real = gspread.Spreadsheet

    def __init__(self, hojas: dict[str, HojaFalsa] | None = None):
        super().__init__()
        self.hojas = hojas or {}

    def worksheet(self, titulo: str) -> HojaFalsa:
        self._anotar("worksheet", titulo)
        if titulo not in self.hojas:
            raise WorksheetNotFound(titulo)
        return self.hojas[titulo]

    def add_worksheet(self, title: str, rows: int, cols: int) -> HojaFalsa:
        self._anotar("add_worksheet", title=title, rows=rows, cols=cols)
        self.hojas[title] = HojaFalsa(rows=rows, cols=cols)
        return self.hojas[title]
