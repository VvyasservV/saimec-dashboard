"""
Google Sheets en memoria para probar `SheetsBackend` sin red ni credenciales.

Cada llamada se compara con la firma real de gspread: si la app usa un parámetro que
la librería no acepta, la prueba falla aunque aquí no haga falta ese parámetro.
"""
from __future__ import annotations

import copy
import inspect
import itertools
import json
import time

import gspread
import requests
from gspread.exceptions import APIError, WorksheetNotFound
from gspread.utils import a1_to_rowcol


_dormir = time.sleep        # las pruebas suelen reemplazar time.sleep
_numeros = itertools.count(1)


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
        self._errores: dict[str, list] = {}
        self._errores_al_responder: dict[str, list] = {}
        self.latencia = 0.0

    def fallar(self, metodo: str, *errores: int | Exception) -> None:
        """Las siguientes llamadas a `metodo` fallan con estos códigos o excepciones, en orden."""
        self._errores[metodo] = list(errores)

    def guardar_y_fallar(self, metodo: str, *errores: int | Exception) -> None:
        """Igual que `fallar`, pero Google sí guarda el cambio antes de responder con error."""
        self._errores_al_responder[metodo] = list(errores)

    @staticmethod
    def _lanzar(pendientes: list | None) -> None:
        if pendientes:
            error = pendientes.pop(0)
            raise error_de_google(error) if isinstance(error, int) else error

    def _responder(self, metodo: str) -> None:
        self._lanzar(self._errores_al_responder.get(metodo))

    def _anotar(self, metodo: str, *args, **kwargs) -> None:
        inspect.signature(getattr(self._real, metodo)).bind(self, *args, **kwargs)
        self.llamadas.append(metodo)
        if self.latencia:
            _dormir(self.latencia)
        self._lanzar(self._errores.get(metodo))


class HojaFalsa(_ConRegistro):
    _real = gspread.Worksheet

    def __init__(self, filas: list[list] | None = None, rows: int = 500, cols: int = 26):
        super().__init__()
        self.filas = [list(f) for f in filas or []]
        self.row_count, self.col_count = rows, cols
        self.congeladas = 0
        self.id = next(_numeros)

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
        self._responder("append_row")

    def append_rows(self, filas: list[list], **kw) -> None:
        self._anotar("append_rows", filas, **kw)
        self._agregar(filas)
        self._responder("append_rows")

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
        self._responder("batch_update")

    def _escribir(self, rango: str, valores: list[list]) -> None:
        self._poner(*a1_to_rowcol(rango.split(":")[0]), valores)

    def _poner(self, fila: int, col: int, valores: list[list]) -> None:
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
        self._quitar(fila)
        self._responder("delete_rows")

    def _quitar(self, fila: int) -> None:
        if self.row_count - 1 <= self.congeladas:
            raise error_de_google(400)   # Sheets no deja borrar todas las filas no congeladas
        del self.filas[fila - 1]
        self.row_count -= 1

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

    def batch_update(self, body: dict) -> None:
        """`spreadsheets.batchUpdate`: si una parte falla, no se guarda ninguna."""
        self._anotar("batch_update", body)
        hojas = {h.id: h for h in self.hojas.values()}
        antes = {i: (copy.deepcopy(h.filas), h.row_count) for i, h in hojas.items()}
        try:
            for peticion in body["requests"]:
                (tipo, datos), = peticion.items()
                getattr(self, f"_{tipo}")(hojas, datos)
        except Exception:
            for i, h in hojas.items():
                h.filas, h.row_count = antes[i]
            raise
        self._responder("batch_update")

    @staticmethod
    def _valores(filas: list[dict]) -> list[list]:
        """Cada celda trae un solo tipo de valor, o ninguno si queda vacía."""
        def valor(celda: dict):
            dato = celda.get("userEnteredValue")
            if dato is None:
                return ""
            (tipo, v), = dato.items()
            assert isinstance(v, {"stringValue": str, "numberValue": (int, float)}[tipo])
            return v
        return [[valor(c) for c in f["values"]] for f in filas]

    def _appendCells(self, hojas: dict, d: dict) -> None:
        assert set(d) == {"sheetId", "rows", "fields"} and d["fields"] == "userEnteredValue"
        hojas[d["sheetId"]]._agregar(self._valores(d["rows"]))

    def _updateCells(self, hojas: dict, d: dict) -> None:
        assert d["fields"] == "userEnteredValue"
        if "range" in d:                           # sin "rows": borra lo que haya en el rango
            assert set(d) == {"range", "fields"}
            hoja, desde = hojas[d["range"]["sheetId"]], d["range"]["startRowIndex"]
            if desde >= hoja.row_count:
                raise error_de_google(400)
            hoja.filas[desde:] = [[""] * len(f) for f in hoja.filas[desde:]]
            return
        assert set(d) == {"start", "rows", "fields"}
        hojas[d["start"]["sheetId"]]._poner(d["start"]["rowIndex"] + 1,
                                            d["start"]["columnIndex"] + 1, self._valores(d["rows"]))

    def _deleteDimension(self, hojas: dict, d: dict) -> None:
        r = d["range"]
        assert r["dimension"] == "ROWS"
        for _ in range(r["endIndex"] - r["startIndex"]):
            hojas[r["sheetId"]]._quitar(r["startIndex"] + 1)
