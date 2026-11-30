"""
graficas.py
===========
Estilo único para todas las gráficas (Plotly) y estados vacíos.
Todas las vistas usan estas funciones para que las gráficas se vean igual.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import database as db
from componentes import esc, html_
from config import hoy

# Paleta: azul petróleo, azul eléctrico y dorado; colores planos, sin degradados.
# (Los nombres ROJO/NEGRO se conservan: ROJO es el color de acento, NEGRO el principal.)
ROJO, NEGRO, GRIS, GRIS_CLARO = "#00B4D8", "#1B2A4A", "#7A8699", "#D3D9E2"
PALETA = [NEGRO, ROJO, "#C9971C", "#0077A3", GRIS, GRIS_CLARO]
FUENTE = "Oswald, 'Arial Narrow', sans-serif"

COLOR_ESTADO_PROYECTO = {"Planeación": GRIS_CLARO, "En Desarrollo": ROJO,
                         "Pruebas": GRIS, "Finalizado": NEGRO,
                         "Cancelado": "#C9971C"}
COLOR_ESTADO_INV = {"Disponible": NEGRO, "En uso (Prestado)": GRIS,
                    "Agotado/Dañado": "#B3261E"}

MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

_CONFIG = {"displayModeBar": False, "locale": "es"}
CLARO = "#DCE6F2"      # sustituye al azul petróleo en modo oscuro (sobre fondo oscuro no se vería)


def _oscuro() -> bool:
    return bool(st.session_state.get("modo_oscuro"))


def _tinta() -> str:
    return CLARO if _oscuro() else NEGRO


def _aclarar(fig: go.Figure) -> None:
    """En modo oscuro cambia el azul petróleo de barras, líneas y bordes por un tono claro."""
    cambia = lambda c: CLARO if isinstance(c, str) and c.upper() == NEGRO else c        # noqa: E731
    for t in fig.data:
        m = getattr(t, "marker", None)
        if m is not None:
            datos = m.to_plotly_json()
            for campo in ("color", "colors"):        # las donas usan "colors"
                if campo not in datos:
                    continue
                valor = datos[campo]
                m[campo] = ([cambia(c) for c in valor] if isinstance(valor, (list, tuple))
                            else cambia(valor))
            if "line" in datos and m.line.color is not None:
                m.line.color = "#16233D" if t.type == "pie" else cambia(m.line.color)
        if getattr(t, "line", None) is not None and getattr(t.line, "color", None) is not None:
            t.line.color = cambia(t.line.color)


def estilo(fig: go.Figure, alto: int = 300, leyenda: bool = True) -> go.Figure:
    fig.update_layout(
        height=alto, margin=dict(t=8, b=8, l=8, r=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FUENTE, size=13, color=_tinta()),
        colorway=PALETA, showlegend=leyenda,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                    title_text="", font=dict(size=11)),
        hoverlabel=dict(bgcolor=NEGRO, font_color="#FFFFFF", bordercolor=ROJO,
                        font_family=FUENTE),
        bargap=0.3,
    )
    fig.update_xaxes(automargin=True, showgrid=False, zeroline=False, showline=True, linecolor=_tinta(), linewidth=2,
                     tickfont=dict(size=12), title_text="")
    fig.update_yaxes(automargin=True, gridcolor="rgba(220,230,242,.14)" if _oscuro() else "rgba(17,17,17,.10)",
                     griddash="dot", zeroline=False,
                     tickfont=dict(size=12), title_text="")
    fig.update_traces(marker_line_color=NEGRO, marker_line_width=1.5, selector=dict(type="bar"))
    if _oscuro():
        _aclarar(fig)
    return fig


def mostrar(fig: go.Figure, alto: int = 300, leyenda: bool = True) -> None:
    st.plotly_chart(estilo(fig, alto, leyenda), width="stretch", config=_CONFIG, theme=None)


def vacio(mensaje: str, alto: int = 220) -> None:
    html_(f"<div class='vacio' style='min-height:{alto}px'><div class='vacio-icono'></div>"
          f"<div>{esc(mensaje)}</div></div>")


def titulo(texto: str, detalle: str = "") -> None:
    extra = f"<span>{esc(detalle)}</span>" if detalle else ""
    html_(f"<div class='graf-titulo'><b>{esc(texto)}</b>{extra}</div>")


# ---------------------------------------------------------------------------
# Tipos de gráfica reutilizables
# ---------------------------------------------------------------------------
def dona(etiquetas, valores, colores: dict | None = None, centro: str = "",
         sub: str = "", alto: int = 280) -> None:
    etiquetas, valores = list(etiquetas), list(valores)
    marker = {"colors": [(colores or {}).get(e, PALETA[i % len(PALETA)])
                         for i, e in enumerate(etiquetas)],
              "line": {"color": NEGRO, "width": 2.5}}
    fig = go.Figure(go.Pie(labels=etiquetas, values=valores, hole=0.62, marker=marker,
                           sort=False, textinfo="none",
                           hovertemplate="<b>%{label}</b><br>%{value} · %{percent}<extra></extra>"))
    if centro:
        fig.add_annotation(text=f"<span style='font-family:Anton,Impact,sans-serif;font-size:30px;color:{_tinta()}'>{centro}</span>"
                                f"<br><span style='font-size:11px;letter-spacing:2px'>{sub.upper()}</span>",
                           showarrow=False, x=0.5, y=0.5)
    estilo(fig, alto).update_layout(
        legend=dict(orientation="v", yanchor="middle", y=0.5, x=1.0, xanchor="left"))
    st.plotly_chart(fig, width="stretch", config=_CONFIG, theme=None)


def por_mes(df: pd.DataFrame, columna_fecha: str, meses: int = 6) -> pd.DataFrame:
    """Agrega una columna 'mes' (Timestamp del día 1) y deja solo los últimos `meses`."""
    d = df.assign(_f=pd.to_datetime(df[columna_fecha].map(db.a_fecha), errors="coerce"))
    d = d.dropna(subset=["_f"])
    d["mes"] = d["_f"].dt.to_period("M").dt.to_timestamp()
    inicio = (pd.Timestamp(hoy()).to_period("M") - (meses - 1)).to_timestamp()
    return d[d["mes"] >= inicio]


def ejes_meses(meses: int = 6) -> list[pd.Timestamp]:
    fin = pd.Timestamp(hoy()).to_period("M")
    return [(fin - i).to_timestamp() for i in range(meses - 1, -1, -1)]


def etiqueta_mes(ts: pd.Timestamp) -> str:
    return f"{MESES_CORTOS[ts.month - 1]} {str(ts.year)[2:]}"
