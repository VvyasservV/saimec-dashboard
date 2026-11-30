"""Módulo 4 · Directorio visual de miembros (tarjetas con foto de Drive)."""
from __future__ import annotations

import re
import urllib.parse

import streamlit as st

import database as db
from componentes import avatar, badge, encabezado, esc, html_
from esquema import ROL_ADMIN, ROL_LIDER

COLOR_ROL = {ROL_ADMIN: "morado", ROL_LIDER: "azul"}


def _proyectos_de(usuario: str, proy) -> list[str]:
    en_equipo = proy["equipo"].str.split(",").map(lambda e: usuario in [x.strip() for x in e])
    return proy.loc[(proy["lider"] == usuario) | en_equipo, "nombre"].tolist()


def _tarjeta(m: dict, proyectos: list[str]) -> str:
    chips = "".join(f"<span class='chip'>{esc(p)}</span>" for p in proyectos[:4]) \
        or "<span class='chip chip-vacio'>Sin proyectos</span>"
    botones, correo = "", ""
    if m["email"]:
        # El correo se muestra y se copia con un toque (no abre la app de correo)
        correo = (f"<div class='miembro-correo'><span class='miembro-correo-txt'>{esc(m['email'])}</span>"
                  f"<span class='btn-copiar' role='button' tabindex='0' data-copiar='{esc(m['email'])}' "
                  f"title='Copiar correo'>Copiar</span></div>")
    if m["email"]:
        # Abre Gmail con un correo nuevo ya dirigido a la persona (queda como borrador)
        gmail = "https://mail.google.com/mail/?view=cm&fs=1&to=" + urllib.parse.quote(m["email"], safe="@.")
        botones += (f"<a class='btn-contacto' href='{esc(gmail)}' target='_blank' "
                    f"rel='noopener'>Gmail</a>")
    tel = re.sub(r"\D", "", m["telefono"])
    if tel:
        botones += f"<a class='btn-contacto btn-wa' href='https://wa.me/{tel}' target='_blank'>WhatsApp</a>"
    return (f"<div class='miembro'>{avatar(m['foto_url'], m['nombre'])}"
            f"<div class='miembro-nombre'>{esc(m['nombre'])}</div>"
            f"<div class='miembro-carrera'>{esc(m['carrera'] or '—')}</div>"
            f"<div>{badge(m['rol_saimec'] or m['rol'], COLOR_ROL.get(m['rol'], 'gris'))}</div>"
            f"<div class='miembro-proyectos'>{chips}</div>"
            f"{correo}"
            f"<div class='miembro-botones'>{botones}</div></div>")


COPIAR_JS = """
<script>
(function () {
  const doc = document;
  if (doc.saimecCopiar) return;
  doc.saimecCopiar = true;
  function avisar(el) {
    const antes = el.textContent;
    el.textContent = "Copiado";
    el.classList.add("copiado");
    setTimeout(function () { el.textContent = antes; el.classList.remove("copiado"); }, 1600);
  }
  function respaldo(texto) {
    const t = doc.createElement("textarea");
    t.value = texto; t.style.position = "fixed"; t.style.opacity = "0";
    doc.body.appendChild(t); t.select();
    try { doc.execCommand("copy"); } catch (e) {}
    doc.body.removeChild(t);
  }
  function copiar(el) {
    const texto = el.getAttribute("data-copiar");
    const nav = navigator;
    if (nav.clipboard && window.isSecureContext) {
      nav.clipboard.writeText(texto).then(function () { avisar(el); },
        function () { respaldo(texto); avisar(el); });
    } else { respaldo(texto); avisar(el); }
  }
  doc.addEventListener("click", function (ev) {
    const el = ev.target.closest && ev.target.closest(".btn-copiar");
    if (el) { ev.preventDefault(); copiar(el); }
  });
  doc.addEventListener("keydown", function (ev) {
    const el = ev.target.closest && ev.target.closest(".btn-copiar");
    if (el && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); copiar(el); }
  });
})();
</script>
"""


def mostrar() -> None:
    st.html(COPIAR_JS, unsafe_allow_javascript=True)
    encabezado("Miembros", "Directorio del equipo con sus proyectos y datos de contacto.")
    usuarios = db.leer_df("Usuarios")
    usuarios = usuarios[usuarios["activo"].map(db.es_verdadero)]
    proy = db.leer_df("Proyectos")

    c1, c2, c3 = st.columns([2, 1, 1])
    texto = c1.text_input("Buscar", placeholder="nombre, carrera o puesto")
    carreras = sorted(x for x in usuarios["carrera"].unique() if x)
    carrera = c2.selectbox("Carrera", ["Todas"] + carreras)
    rol = c3.selectbox("Rol en el sistema", ["Todos", ROL_ADMIN, ROL_LIDER, "Miembro"])

    if texto:
        t = texto.lower()
        usuarios = usuarios[usuarios[["nombre", "carrera", "rol_saimec"]]
                            .apply(lambda f: t in " ".join(f).lower(), axis=1)]
    if carrera != "Todas":
        usuarios = usuarios[usuarios["carrera"] == carrera]
    if rol != "Todos":
        usuarios = usuarios[usuarios["rol"] == rol]

    st.caption(f"{len(usuarios)} integrantes")
    if usuarios.empty:
        st.info("Nadie coincide con la búsqueda.")
        return
    html_("<div class='grid-miembros'>" + "".join(
        _tarjeta(m, _proyectos_de(m["usuario"], proy))
        for m in usuarios.sort_values("nombre").to_dict("records")) + "</div>")
