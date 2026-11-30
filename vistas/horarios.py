"""Horarios: cada miembro marca sus horas libres y se ve cuándo coinciden más."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import auth
import database as db
import graficas as g
from componentes import avatar, encabezado, esc, html_, tarjeta
from config import hoy
from esquema import DIAS_SEMANA, HORAS_DIA


DIAS_NOMBRE = {"Lun": "Lunes", "Mar": "Martes", "Mié": "Miércoles", "Jue": "Jueves",
               "Vie": "Viernes", "Sáb": "Sábado", "Dom": "Domingo"}


# Colores bien distintos entre sí para que cada miembro se reconozca en el mapa
PALETA_MIEMBROS = ["#00B4D8", "#1F6FEB", "#2E9E4F", "#E07800", "#8E44AD", "#00A3A3", "#D63384",
                   "#6B4F2A", "#111111", "#C9A100", "#5C6BC0", "#7CB342"]


def color_por_defecto(usuario: str) -> str:
    import zlib
    return PALETA_MIEMBROS[zlib.crc32(usuario.encode()) % len(PALETA_MIEMBROS)]


def colores_de(horarios: pd.DataFrame) -> dict[str, str]:
    """Color de cada persona: el que eligió o uno de la paleta."""
    def valido(c) -> bool:
        return isinstance(c, str) and c.startswith("#") and len(c) == 7
    return {r["usuario"]: (r["color"] if valido(r.get("color")) else color_por_defecto(r["usuario"]))
            for r in horarios.to_dict("records")}


def texto_sobre(color: str) -> str:
    """Negro o blanco, lo que se lea mejor encima del color."""
    try:
        r, g_, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError):
        return "#FFFFFF"
    return "#111111" if (0.299 * r + 0.587 * g_ + 0.114 * b) > 160 else "#FFFFFF"


def cara(usuario: str, nombre: str, foto: str, color: str, clase: str = "avatar avatar-mini") -> str:
    return (f"<span class='hor-c' style='--c:{esc(color)};--t:{texto_sobre(color)}'>"
            f"{avatar(foto, nombre, clase)}</span>")


def etiqueta_hora(h: int) -> str:
    return f"{h:02d}:00-{h + 1:02d}:00"


def bloques_de(texto: str) -> set[str]:
    return {b.strip() for b in str(texto or "").split(",") if b.strip()}


def bloque(dia: str, hora: int) -> str:
    return f"{dia}-{hora:02d}"


def tabla_a_bloques(tabla: pd.DataFrame) -> list[str]:
    return [bloque(dia, h) for h, fila in zip(HORAS_DIA, tabla.itertuples(index=False))
            for dia, marcado in zip(DIAS_SEMANA, fila) if marcado]


def matriz_coincidencias(horarios: pd.DataFrame) -> pd.DataFrame:
    """Filas = horas, columnas = días, valor = cuántas personas están libres."""
    m = pd.DataFrame(0, index=HORAS_DIA, columns=DIAS_SEMANA)
    for texto in horarios["bloques"]:
        for b in bloques_de(texto):
            dia, _, hora = b.partition("-")
            if dia in DIAS_SEMANA and hora.isdigit() and int(hora) in HORAS_DIA:
                m.loc[int(hora), dia] += 1
    return m


def mostrar() -> None:
    u = auth.usuario_actual()
    encabezado("Horarios", "Marca las horas en las que puedes trabajar en la asociación. "
                           "Así es más fácil organizar reuniones y turnos.")
    horarios = db.leer_df("Horarios")
    usuarios = db.leer_df("Usuarios")
    activos = usuarios[usuarios["activo"].map(db.es_verdadero)]
    horarios = horarios[horarios["usuario"].isin(activos["usuario"])]

    tab_mio, tab_equipo = st.tabs(["Mi disponibilidad", "Disponibilidad del equipo"])
    with tab_mio:
        _mi_horario(u, horarios)
    with tab_equipo:
        _equipo(horarios, usuarios, len(activos))


def _mi_horario(u: dict, horarios: pd.DataFrame) -> None:
    fila = horarios[horarios["usuario"] == u["usuario"]]
    mios = bloques_de(fila.iloc[0]["bloques"]) if not fila.empty else set()
    nota_actual = fila.iloc[0]["nota"] if not fila.empty else ""
    st.caption("Palomea cada hora en la que estás libre y presiona **Guardar mi horario**.")
    tabla = pd.DataFrame({dia: [bloque(dia, h) in mios for h in HORAS_DIA] for dia in DIAS_SEMANA},
                         index=[etiqueta_hora(h) for h in HORAS_DIA])
    with st.form("mi_horario"):
        editada = st.data_editor(
            tabla, width="stretch", height=38 * len(HORAS_DIA) + 40,
            column_config={d: st.column_config.CheckboxColumn(d, width="small") for d in DIAS_SEMANA},
            key="editor_horario")
        c1, c2 = st.columns([3, 1])
        nota = c1.text_input("Nota (opcional)", nota_actual,
                             placeholder="ej. Los viernes solo puedo en línea", max_chars=200)
        color_actual = (fila.iloc[0]["color"] if not fila.empty else "") or \
            color_por_defecto(u["usuario"])
        color = c2.color_picker("Mi color", color_actual,
                                help="Con este color te verán en la disponibilidad del equipo.")
        if st.form_submit_button("Guardar mi horario", type="primary"):
            db.guardar_horario(u["usuario"], tabla_a_bloques(editada), nota.strip(), color)
            st.toast("Horario guardado")
            st.rerun()
    if not fila.empty:
        st.caption(f"Última actualización: {fila.iloc[0]['actualizado']} · "
                   f"{len(mios)} h libres a la semana")


def _equipo(horarios: pd.DataFrame, usuarios: pd.DataFrame, total_activos: int) -> None:
    if horarios.empty:
        g.vacio("Nadie ha registrado su horario todavía. Empieza tú en Mi disponibilidad.",
                alto=160)
        return
    m = matriz_coincidencias(horarios)
    quienes = libres_por_bloque(horarios, usuarios)
    fotos = dict(zip(usuarios["usuario"], usuarios["foto_url"]))
    colores = colores_de(horarios)
    nombres_ = dict(zip(usuarios["usuario"], usuarios["nombre"]))

    def cara_de(x: str, clase: str = "avatar avatar-mini") -> str:
        return cara(x, nombres_.get(x, x), fotos.get(x, ""), colores.get(x, "#111111"), clase)

    nombres = dict(zip(usuarios["usuario"], usuarios["nombre"]))

    st.caption(f"{len(horarios)} de {total_activos} miembros activos han registrado su horario.")

    # ---- Mejores horarios: podio --------------------------------------------
    top = mejores_bloques(m, 3)
    if top:
        html_("<div class='hor-podio'>" + "".join(
            _tarjeta_podio(i, dia, hora, n, quienes.get(bloque(dia, hora), []), cara_de,
                           len(horarios))
            for i, (dia, hora, n) in enumerate(top, start=1)) + "</div>")

    # ---- Mapa de la semana --------------------------------------------------
    c1, c2 = st.columns([1.7, 1])
    with c1, tarjeta("hor_mapa"):
        g.titulo("Semana del equipo", "personas libres por hora · pasa el cursor para ver quién")
        html_(mapa_semana(m, quienes, {(d, h) for d, h, _ in top}, nombres, colores))
    with c2, tarjeta("hor_personas"):
        g.titulo("Horas libres por persona", "a la semana, por día")
        html_(_lista_personas(horarios, cara_de, nombres, colores))

    # ---- ¿Quién está libre? ---------------------------------------------------
    st.markdown("#### ¿Quién está libre?")
    c1, c2 = st.columns(2)
    dia0, hora0 = (top[0][0], top[0][1]) if top else (DIAS_SEMANA[0], HORAS_DIA[0])
    dia = c1.selectbox("Día", DIAS_SEMANA, index=DIAS_SEMANA.index(dia0), key="hor_dia")
    hora = c2.selectbox("Hora", HORAS_DIA, index=list(HORAS_DIA).index(hora0),
                        format_func=etiqueta_hora, key="hor_hora")
    libres = horarios[horarios["bloques"].map(lambda t: bloque(dia, hora) in bloques_de(t))]
    if libres.empty:
        g.vacio(f"Nadie marcó {dia} {etiqueta_hora(hora)} como libre.", alto=110)
    else:
        html_(f"<div class='hor-libres-titulo'>{len(libres)} de {len(horarios)} personas libres el "
              f"{esc(dia)} de {etiqueta_hora(hora)}</div><div class='hor-libres'>" + "".join(
                  f"<div class='hor-persona' style='border-left-color:{esc(colores.get(r['usuario'], '#111'))}'>"
                  f"{cara_de(r['usuario'], 'avatar avatar-chico')}"
                  f"<span>{esc(nombres.get(r['usuario'], r['usuario']))}"
                  f"<small>{esc(r['nota']) or 'Sin nota'}</small></span></div>"
                  for r in libres.to_dict("records")) + "</div>")


# ---------------------------------------------------------------------------
# Piezas visuales
# ---------------------------------------------------------------------------
def libres_por_bloque(horarios: pd.DataFrame, usuarios: pd.DataFrame) -> dict[str, list[str]]:
    """{'Lun-16': ['ana', 'luis'], ...} con los usuarios libres en cada bloque."""
    res: dict[str, list[str]] = {}
    for r in horarios.to_dict("records"):
        for b in bloques_de(r["bloques"]):
            res.setdefault(b, []).append(r["usuario"])
    return res


def mejores_bloques(m: pd.DataFrame, n: int = 3) -> list[tuple[str, int, int]]:
    """Los n bloques con más gente libre (día, hora, personas); empates: el más temprano."""
    filas = [(dia, hora, int(m.loc[hora, dia])) for dia in DIAS_SEMANA for hora in HORAS_DIA
             if m.loc[hora, dia] > 0]
    filas.sort(key=lambda x: (-x[2], DIAS_SEMANA.index(x[0]), x[1]))
    return filas[:n]


def _tarjeta_podio(lugar: int, dia: str, hora: int, n: int, usuarios: list[str], cara_de,
                   total: int) -> str:
    caras = "".join(cara_de(x) for x in usuarios[:6])
    mas = f"<span class='hor-mas'>+{len(usuarios) - 6}</span>" if len(usuarios) > 6 else ""
    etiqueta = "Mejor horario" if lugar == 1 else f"Opción {lugar}"
    return (f"<div class='hor-podio-card hor-lugar-{lugar}'>"
            f"<div class='hor-podio-etiqueta'>{etiqueta}</div>"
            f"<div class='hor-podio-cuando'>{esc(DIAS_NOMBRE.get(dia, dia))}"
            f"<b>{etiqueta_hora(hora)}</b></div>"
            f"<div class='hor-podio-n'>{n}<small> de {total} libres</small></div>"
            f"<div class='hor-caras'>{caras}{mas}</div></div>")


def mapa_semana(m: pd.DataFrame, quienes: dict[str, list[str]], destacados: set,
                nombres: dict | None = None, colores: dict | None = None) -> str:
    """Cuadrícula día × hora en HTML. Las celdas vacías quedan en blanco (sin ceros) y las
    mejores llevan contorno negro. Cada celda tiene una franja con el color de cada persona
    libre y, al pasar el cursor, una ventanita con sus nombres."""
    maximo = max(1, int(m.values.max()))
    filas = ["<div class='hor-mapa'><div></div>" +
             "".join(f"<div class='hor-dia{' hor-hoy' if i == hoy().weekday() else ''}'>{d}</div>"
                     for i, d in enumerate(DIAS_SEMANA))]
    for h in HORAS_DIA:
        celdas = [f"<div class='hor-hora'>{h:02d}:00</div>"]
        for d in DIAS_SEMANA:
            n = int(m.loc[h, d])
            if n == 0:
                celdas.append("<div class='hor-celda hor-vacia'></div>")
                continue
            nivel = min(5, 1 + int(4 * n / maximo))
            gente = quienes.get(bloque(d, h), [])
            col = lambda x: esc((colores or {}).get(x, "#111111"))            # noqa: E731
            nom = lambda x: esc((nombres or {}).get(x, x))                     # noqa: E731
            franjas = "".join(f"<i style='background:{col(x)}'></i>" for x in gente[:10])
            lista = "".join(f"<li><i style='background:{col(x)}'></i>{nom(x)}</li>" for x in gente)
            lado = " hor-tip-izq" if DIAS_SEMANA.index(d) >= 5 else ""
            clase = " hor-top" if (d, h) in destacados else ""
            celdas.append(
                f"<div class='hor-celda hor-n{nivel}{clase}'><b>{n}</b>"
                f"<span class='hor-franjas'>{franjas}</span>"
                f"<div class='hor-tip{lado}'><div class='hor-tip-titulo'>{DIAS_NOMBRE[d]} "
                f"{etiqueta_hora(h)}</div><div class='hor-tip-n'>{n} persona(s) libre(s)</div>"
                f"<ul>{lista}</ul></div></div>")
        filas.append("".join(celdas))
    return "".join(filas) + "</div><div class='hor-leyenda'><span>Menos</span>" + "".join(
        f"<i class='hor-n{k}'></i>" for k in range(1, 6)) + "<span>Más gente libre</span></div>"


def _lista_personas(horarios: pd.DataFrame, cara_de, nombres: dict, colores: dict) -> str:
    filas = []
    datos = [(r["usuario"], bloques_de(r["bloques"])) for r in horarios.to_dict("records")]
    datos.sort(key=lambda x: -len(x[1]))
    maximo = max(1, max(len(b) for _, b in datos))
    for usuario, bloques in datos:
        por_dia = {d: sum(1 for b in bloques if b.startswith(d + "-")) for d in DIAS_SEMANA}
        semana = "".join(f"<i class='hor-dot{' hor-dot-si' if por_dia[d] else ''}' "
                         f"title='{DIAS_NOMBRE[d]}: {por_dia[d]} h'>{d[:2]}</i>" for d in DIAS_SEMANA)
        nombre = nombres.get(usuario, usuario)
        filas.append(
            f"<div class='hor-fila' style='--c:{esc(colores.get(usuario, '#111'))}'>{cara_de(usuario)}"
            f"<div class='hor-fila-info'><b>{esc(nombre)}</b><div class='hor-semana'>{semana}</div>"
            f"<div class='hor-barra'><span style='width:{100 * len(bloques) / maximo:.0f}%'></span></div></div>"
            f"<div class='hor-total'>{len(bloques)}<small>h</small></div></div>")
    return "<div class='hor-lista'>" + "".join(filas) + "</div>"
