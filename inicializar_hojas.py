"""
inicializar_hojas.py
====================
Crea (o completa) todas las pestañas del Google Sheet con sus encabezados
exactos y da de alta al primer usuario Admin. Es seguro correrlo varias veces:
no borra datos, solo agrega lo que falte.

Uso:
    python inicializar_hojas.py --credenciales credentials.json \
        --sheet-id 1AbC...XyZ --admin admin --nombre "Nombre Apellido"

(La contraseña del Admin se pide de forma oculta en la terminal.)
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import os

import bcrypt
import gspread
from google.oauth2.service_account import Credentials

from esquema import ESQUEMA, ROL_ADMIN

SCOPES = ["https://www.googleapis.com/auth/spreadsheets",
          "https://www.googleapis.com/auth/drive"]


def main() -> None:
    ap = argparse.ArgumentParser(description="Inicializa el Google Sheet de SAIMEC")
    ap.add_argument("--credenciales", default="credentials.json")
    ap.add_argument("--sheet-id", required=True, help="ID que aparece en la URL del Sheet")
    ap.add_argument("--admin", default="admin", help="usuario del primer Admin")
    ap.add_argument("--nombre", default="Administrador SAIMEC")
    ap.add_argument("--password-env", default="",
                    help="nombre de una variable de entorno con la contraseña (evita la pregunta)")
    args = ap.parse_args()

    with open(args.credenciales, encoding="utf-8") as f:
        info = json.load(f)
    gc = gspread.authorize(Credentials.from_service_account_info(info, scopes=SCOPES))
    libro = gc.open_by_key(args.sheet_id)
    existentes = {ws.title: ws for ws in libro.worksheets()}

    for nombre, columnas in ESQUEMA.items():
        if nombre in existentes:
            ws = existentes[nombre]
            actuales = ws.row_values(1)
            faltan = [c for c in columnas if c not in actuales]
            if not actuales:
                ws.update([columnas], "A1")
                print(f"OK: {nombre}: encabezados escritos")
            elif faltan:
                # agrega las columnas que falten al final, sin mover las existentes
                inicio = len(actuales) + 1
                if ws.col_count < len(actuales) + len(faltan):
                    ws.add_cols(len(actuales) + len(faltan) - ws.col_count)
                ws.update([faltan], gspread.utils.rowcol_to_a1(1, inicio))
                print(f"OK: {nombre}: columnas agregadas {faltan}")
            else:
                print(f"• {nombre}: ya estaba completa")
        else:
            ws = libro.add_worksheet(title=nombre, rows=500, cols=len(columnas))
            ws.update([columnas], "A1")
            print(f"OK: {nombre}: pestaña creada")
        ws.freeze(rows=1)
        ws.format("1:1", {"textFormat": {"bold": True},
                          "backgroundColor": {"red": .85, "green": .9, "blue": 1}})

    # Borra la "Hoja 1"/"Sheet1" vacía que Google crea por defecto
    for titulo in ("Hoja 1", "Sheet1", "Hoja1"):
        if titulo in existentes and titulo not in ESQUEMA and len(libro.worksheets()) > 1:
            if not any(existentes[titulo].get_all_values()):
                libro.del_worksheet(existentes[titulo])
                print(f"OK: Se borró la pestaña vacía '{titulo}'")

    # Primer Admin
    usuarios = libro.worksheet("Usuarios")
    if args.admin in usuarios.col_values(1)[1:]:
        print(f"• El usuario '{args.admin}' ya existe; no se modificó.")
        return
    if args.password_env:
        password = os.environ.get(args.password_env, "")
        if len(password) < 8:
            raise SystemExit("Error: La contraseña de la variable de entorno tiene menos de 8 caracteres.")
    else:
        password = getpass.getpass(f"Contraseña para '{args.admin}' (mínimo 8 caracteres): ")
        if len(password) < 8 or password != getpass.getpass("Repítela: "):
            raise SystemExit("Error: Contraseña inválida o no coincide.")
    enc = usuarios.row_values(1)
    fila = {"usuario": args.admin, "nombre": args.nombre, "rol": ROL_ADMIN, "activo": "TRUE",
            "password_hash": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
            "fecha_alta": dt.date.today().isoformat()}
    usuarios.append_row([fila.get(c, "") for c in enc], value_input_option="RAW",
                        table_range="A1")
    print(f"OK: Admin '{args.admin}' creado. ¡Ya puedes entrar al dashboard!")


if __name__ == "__main__":
    main()
