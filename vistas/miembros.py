"""Módulo 4 · Directorio visual de miembros (tarjetas con foto de Drive)."""
from __future__ import annotations

import re
import urllib.parse

import streamlit as st

import auth
import database as db
from componentes import avatar, badge, encabezado, esc, html_
from esquema import ROL_ADMIN, ROL_LIDER

COLOR_ROL = {ROL_ADMIN: "morado", ROL_LIDER: "azul"}


def _proyectos_de(usuario: str, proy) -> list[str]:
    en_equipo = proy["equipo"].str.split(",").map(lambda e: usuario in [x.strip() for x in e])
    return proy.loc[(proy["lider"] == usuario) | en_equipo, "nombre"].tolist()


def _tarjeta(m: dict, proyectos: list[str], yo: str = "") -> str:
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
        # En el celular el script de abajo intenta primero la app de Gmail
        botones += (f"<a class='btn-contacto btn-gmail' href='{esc(gmail)}' target='_blank' "
                    f"rel='noopener' data-correo='{esc(m['email'])}'>Gmail</a>")
    tel = re.sub(r"\D", "", m["telefono"])
    visible = db.es_verdadero(m["mostrar_telefono"])
    if tel and visible:
        botones += f"<a class='btn-contacto btn-wa' href='https://wa.me/{tel}' target='_blank'>WhatsApp</a>"
    if m["usuario"] == yo and (not m["email"] or not tel):
        falta = " y ".join(x for x, v in (("tu correo", m["email"]), ("tu WhatsApp", tel)) if not v)
        botones += (f"<div class='miembro-falta'>Agrega {falta} en <b>Mi perfil</b> para que "
                    "aparezcan aquí sus botones.</div>")
    elif m["usuario"] == yo and not visible:
        botones += ("<div class='miembro-falta'>Tu teléfono está oculto. Puedes mostrarlo en "
                    "<b>Mi perfil</b>.</div>")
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
  // Gmail: en Android usa un intent que abre la app y, si no está instalada, Chrome
  // abre la página web. En iPhone/iPad prueba la app y, si la página sigue a la vista
  // después de un momento (no se abrió), abre Gmail web. En computadora, Gmail web.
  function abrirGmail(el, ev) {
    const correo = el.getAttribute("data-correo") || "";
    const web = el.getAttribute("href");
    const ua = navigator.userAgent || "";
    const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
    const android = /Android/i.test(ua);
    if (!ios && !android) return;              // computadora: el enlace normal
    ev.preventDefault();
    function ir(url) {
      try { window.top.location.href = url; } catch (e) { window.location.href = url; }
    }
    if (android) {
      ir("intent:" + encodeURIComponent(correo).replace("%40", "@") +
         "#Intent;scheme=mailto;package=com.google.android.gm;S.browser_fallback_url=" +
         encodeURIComponent(web) + ";end");
      return;
    }
    let salio = false;
    function oculto() { if (document.hidden) salio = true; }
    document.addEventListener("visibilitychange", oculto);
    window.addEventListener("pagehide", function () { salio = true; }, { once: true });
    ir("googlegmail://co?to=" + encodeURIComponent(correo));
    setTimeout(function () {
      document.removeEventListener("visibilitychange", oculto);
      if (!salio && !document.hidden) window.open(web, "_blank");
    }, 1500);
  }
  doc.addEventListener("click", function (ev) {
    const g = ev.target.closest && ev.target.closest(".btn-gmail");
    if (g) abrirGmail(g, ev);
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
    yo = auth.usuario_actual()["usuario"]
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
        _tarjeta(m, _proyectos_de(m["usuario"], proy), yo)
        for m in usuarios.sort_values("nombre").to_dict("records")) + "</div>")
