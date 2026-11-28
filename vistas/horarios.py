"""Horarios: cada miembro marca sus horas libres y se ve cuándo coinciden más."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import auth
import database as db
import graficas as g
from componentes import encabezado, nombre_de, tarjeta
from esquema import DIAS_SEMANA, HORAS_DIA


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
        nota = st.text_input("Nota (opcional)", nota_actual,
                             placeholder="ej. Los viernes solo puedo en línea", max_chars=200)
        if st.form_submit_button("Guardar mi horario", type="primary"):
            db.guardar_horario(u["usuario"], tabla_a_bloques(editada), nota.strip())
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
    st.caption(f"{len(horarios)} de {total_activos} miembros activos han registrado su horario.")
    m = matriz_coincidencias(horarios)

    c1, c2 = st.columns([1.6, 1])
    with c1, tarjeta("hor_mapa"):
        g.titulo("Cuándo coinciden más", "personas libres por hora")
        fig = go.Figure(go.Heatmap(
            z=m.values, x=DIAS_SEMANA, y=[etiqueta_hora(h) for h in HORAS_DIA],
            colorscale=[[0, "#FFFFFF"], [0.5, "#F08A92"], [1, g.ROJO]], xgap=3, ygap=3,
            text=m.values, texttemplate="%{text}", showscale=False,
            hovertemplate="%{x} %{y}<br>%{z} persona(s) libre(s)<extra></extra>"))
        fig.update_yaxes(autorange="reversed", showgrid=False)
        g.mostrar(fig, alto=38 * len(HORAS_DIA) + 40, leyenda=False)
    with c2, tarjeta("hor_horas"):
        g.titulo("Horas libres por persona", "a la semana")
        d = horarios.assign(horas=horarios["bloques"].map(lambda t: len(bloques_de(t))),
                            nombre=horarios["usuario"].map(lambda x: nombre_de(usuarios, x)))
        d = d.sort_values("horas")
        fig = go.Figure(go.Bar(y=d["nombre"], x=d["horas"], orientation="h", marker_color=g.NEGRO,
                               text=d["horas"], textposition="outside",
                               hovertemplate="<b>%{y}</b><br>%{x} h<extra></extra>"))
        fig.update_yaxes(showgrid=False)
        g.mostrar(fig, alto=max(240, 40 * len(d) + 60), leyenda=False)

    st.markdown("#### ¿Quién está libre?")
    c1, c2 = st.columns(2)
    dia = c1.selectbox("Día", DIAS_SEMANA, key="hor_dia")
    hora = c2.selectbox("Hora", HORAS_DIA, format_func=etiqueta_hora, key="hor_hora")
    libres = horarios[horarios["bloques"].map(lambda t: bloque(dia, hora) in bloques_de(t))]
    if libres.empty:
        st.info("Nadie marcó esa hora como libre.")
    else:
        st.dataframe(pd.DataFrame({
            "Nombre": libres["usuario"].map(lambda x: nombre_de(usuarios, x)),
            "Nota": libres["nota"]}), hide_index=True, width="stretch")

    top = m.stack().sort_values(ascending=False).head(3)
    top = top[top > 0]
    if not top.empty:
        mejores = ", ".join(f"{d} {etiqueta_hora(h)} ({n})" for (h, d), n in top.items())
        st.success(f"Mejores horarios para reunirse: {mejores}.")
