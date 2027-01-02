"""
componentes.py
==============
Piezas visuales reutilizables (HTML + clases de styles.css).
Todo texto que viene de la base de datos pasa por `esc()` para evitar
inyección de HTML.
"""
from __future__ import annotations

import html
import re
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

esc = lambda v: html.escape(str(v if v is not None else ""))  # noqa: E731

COLOR_ESTADO_PROYECTO = {
    "Planeación": "gris", "En Desarrollo": "azul", "Pruebas": "naranja", "Finalizado": "verde",
    "Cancelado": "morado",
}
CLASE_POSTIT = {
    "Idea": "idea", "Urgente/Bloqueo": "urgente", "Avance": "avance", "Tarea": "tarea",
}
COLOR_ESTADO_INV = {"Disponible": "verde", "En uso (Prestado)": "azul", "Agotado/Dañado": "rojo"}


@st.cache_resource(show_spinner=False)
def logo_uri(color: str = "blanco") -> str:
    """Escudo de SAIMEC como data URI (assets/logo_blanco.png o logo_negro.png)."""
    import base64
    ruta = Path(__file__).with_name("assets") / f"logo_{color}.png"
    if not ruta.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(ruta.read_bytes()).decode()


def logo(color: str = "blanco", clase: str = "logo") -> str:
    uri = logo_uri(color)
    if not uri:
        return ""
    if color == "negro":            # en modo oscuro se cambia por el escudo claro (solo CSS)
        claro = logo_uri("blanco")
        return (f"<img class='{clase} escudo-claro' src='{uri}' alt='Escudo de SAIMEC'>"
                f"<img class='{clase} escudo-oscuro' src='{claro}' alt='Escudo de SAIMEC'>")
    return f"<img class='{clase}' src='{uri}' alt='Escudo de SAIMEC'>"


@st.cache_resource(show_spinner=False)
def _marca_agua_uri(archivo: str = "marca_agua.png") -> str:
    """assets/marca_agua.png: el escudo con 16 % de opacidad ya aplicada en la imagen
    (marca_agua_clara.png es la versión clara para el modo oscuro)."""
    import base64
    ruta = Path(__file__).with_name("assets") / archivo
    return ("data:image/png;base64," + base64.b64encode(ruta.read_bytes()).decode()
            if ruta.exists() else "")


def cargar_css(ruta: str = "styles.css") -> None:
    css = Path(__file__).with_name(ruta).read_text(encoding="utf-8")
    uri = _marca_agua_uri()
    if uri:  # marca de agua: escudo grande al centro del área de contenido, por encima de
        # tarjetas y tablas (se ve en toda la página) pero sin bloquear clics ni selección.
        # Es una capa "sticky" de 100vh con margen negativo: no mueve el contenido y no se
        # desplaza al hacer scroll.
        css += (f"\n[data-testid='stMain']::before {{ content: ''; display: block; position: sticky;"
                f" top: 0; width: 100%; height: 100vh; margin-bottom: -100vh; flex-shrink: 0; z-index: 990;"
                f" pointer-events: none; background: url('{uri}') center 55% / auto min(70vh, 600px)"
                f" no-repeat; }}")
    clara = _marca_agua_uri("marca_agua_clara.png")
    if clara:
        css += (f"\nhtml[data-modo='oscuro'] [data-testid='stMain']::before {{"
                f" background-image: url('{clara}'); }}")
    # Los estilos oscuros siempre se cargan; MODO_JS decide en el navegador cuándo aplican,
    # así el cambio de modo es inmediato y no hay que recargar la página.
    css += "\n" + Path(__file__).with_name("oscuro.css").read_text(encoding="utf-8")
    modo = st.session_state.get("modo_elegido", "auto")
    st.markdown(f"<style>{css}</style><span id='saimec-modo' data-modo='{modo}' hidden></span>",
                unsafe_allow_html=True)
    st.html(MODO_JS, unsafe_allow_javascript=True)
    st.html(FOTOS_JS, unsafe_allow_javascript=True)


MODO_JS = """
<script>
(function () {
  // Pone el atributo data-modo (oscuro o claro) en la raíz del documento según lo elegido en el interruptor del menú o,
  // si nadie eligió, según el tema de Streamlit (el del celular o la computadora).
  // Revisa cada 300 ms: el cambio se ve al instante, sin recargar la página.
  if (window.__saimecModo) return;
  window.__saimecModo = true;
  function oscuro(color) {
    var m = (color || "").match(/\\d+/g);
    if (!m) return false;
    return 128 > (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]);
  }
  function aplicar() {
    var raiz = document.documentElement;
    var marca = document.getElementById("saimec-modo");
    var elegido = marca ? marca.getAttribute("data-modo") : "auto";
    var stOscuro = oscuro(getComputedStyle(document.body).backgroundColor);
    var modo = elegido === "oscuro" || elegido === "claro" ? elegido : (stOscuro ? "oscuro" : "claro");
    if (raiz.getAttribute("data-modo") !== modo) raiz.setAttribute("data-modo", modo);
    var st = stOscuro ? "oscuro" : "claro";
    if (raiz.getAttribute("data-st") !== st) raiz.setAttribute("data-st", st);
  }
  aplicar();
  setInterval(aplicar, 300);
})();
</script>
"""


FOTOS_JS = """
<script>
(function () {
  // Marca cada foto cuando llega, o cuando falla, para quitarle el brillo de carga (styles.css).
  if (window.__saimecFotos) return;
  window.__saimecFotos = true;
  function lista(img) { img.setAttribute("data-lista", ""); }
  ["load", "error"].forEach(function (evento) {
    document.addEventListener(evento, function (ev) {
      if (ev.target && ev.target.tagName === "IMG") lista(ev.target);
    }, true);
  });
  // Las que ya estaban en la memoria del navegador pueden terminar antes de este código
  setInterval(function () {
    document.querySelectorAll("img:not([data-lista])").forEach(function (img) {
      if (img.complete) lista(img);
    });
  }, 500);
})();
</script>
"""


def html_(contenido: str) -> None:
    st.markdown(contenido, unsafe_allow_html=True)


def drive_url_directa(url: str) -> str:
    """
    Convierte un enlace de Google Drive para compartir en uno que se puede
    mostrar como <img>. Acepta:
      https://drive.google.com/file/d/<ID>/view?usp=sharing
      https://drive.google.com/open?id=<ID>
      https://drive.google.com/uc?id=<ID>
    El archivo debe estar compartido como "Cualquier persona con el enlace".
    """
    if not url:
        return ""
    m = re.search(r"/d/([a-zA-Z0-9_-]{10,})", url) or re.search(r"[?&]id=([a-zA-Z0-9_-]{10,})", url)
    if m and "drive.google.com" in url:
        return f"https://lh3.googleusercontent.com/d/{m.group(1)}=w400"
    return url


def iniciales(nombre: str) -> str:
    partes = [p for p in str(nombre).split() if p]
    return "".join(p[0] for p in partes[:2]).upper() or "?"


def badge(texto: str, color: str = "gris") -> str:
    return f"<span class='badge badge-{color}'>{esc(texto)}</span>"


def barra_progreso(valor: float) -> str:
    """Barra de avance. El texto dice explícitamente cuánto está hecho y cuánto
    falta, para que nadie la lea al revés (la parte roja es lo completado)."""
    v = max(0, min(100, int(valor or 0)))
    falta = f"falta {100 - v}%" if v < 100 else "terminado"
    return (f"<div class='progreso-txt'><span>Avance <b>{v}%</b> completado</span>"
            f"<span class='progreso-falta'>{falta}</span></div>"
            f"<div class='progreso' title='{v}% completado'>"
            f"<div class='progreso-relleno' style='width:{v}%'></div></div>")


@st.cache_resource(show_spinner=False)
def ajolote_uri() -> str:
    """assets/ajolote_policia.svg como data URI."""
    import base64
    ruta = Path(__file__).with_name("assets") / "ajolote_policia.svg"
    return ("data:image/svg+xml;base64," + base64.b64encode(ruta.read_bytes()).decode()
            if ruta.exists() else "")


def acceso_denegado(titulo: str = "Saldo disponible", texto: str = "Solo mesa directiva",
                    grande: bool = False) -> str:
    """El ajolote policía que no deja pasar: va donde estaría un dato de finanzas para quien
    no es Admin ni mesa directiva aprobada. `grande` para ocupar el lugar de una gráfica."""
    clase = "denegado denegado-grande" if grande else "denegado metrica"
    return (f"<div class='{clase}'><img src='{ajolote_uri()}' alt='Ajolote policía'>"
            f"<div class='denegado-texto'><div class='metrica-titulo'>{esc(titulo)}</div>"
            f"<div class='denegado-alto'>¡Alto ahí!</div>"
            f"<div class='metrica-detalle'>{esc(texto)}</div></div></div>")


def tarjeta_metrica(titulo: str, valor: str, detalle: str = "", color: str = "azul") -> str:
    return (f"<div class='metrica metrica-{color}'>"
            f"<div class='metrica-titulo'>{esc(titulo)}</div>"
            f"<div class='metrica-valor'>{esc(valor)}</div>"
            f"<div class='metrica-detalle'>{esc(detalle)}</div></div>")


def fila_metricas(tarjetas: list[str]) -> None:
    html_(f"<div class='grid-metricas'>{''.join(tarjetas)}</div>")


def recorte(texto: str) -> str:
    """Texto estilo "letras recortadas": cada palabra en un bloque alterno."""
    return "<div class='recorte'>" + "".join(f"<span>{esc(p)}</span>" for p in texto.split()) + "</div>"


def encabezado(titulo: str, subtitulo: str = "", extra: str = "", con_logo: bool = False) -> None:
    """Título de página con letras recortadas y subtítulo en franja negra.
    `con_logo` pone el escudo de SAIMEC a la izquierda (se usa en Inicio)."""
    sub = f"<div class='encabezado-sub'>{esc(subtitulo)}</div>" if subtitulo else ""
    der = f"<div class='encabezado-extra'>{esc(extra)}</div>" if extra else ""
    escudo = logo("negro", "encabezado-escudo") if con_logo else ""
    html_(f"<div class='encabezado'><div class='encabezado-izq'>{escudo}"
          f"<div>{recorte(titulo)}{sub}</div></div>{der}</div>")


def tarjeta(clave: str):
    """Contenedor con fondo blanco, borde y sombra (ver .st-key-card_* en styles.css)."""
    return st.container(key=f"card_{clave}")


def punto(color: str) -> str:
    """Punto de color para estados (verde, amarillo, rojo, gris)."""
    return f"<span class='punto punto-{color}'></span>"


def dinero(v: float) -> str:
    return f"${v:,.2f}"


def opciones_de(ids, etiquetas) -> dict[str, str]:
    """Opciones {id: etiqueta} para un selector. Streamlit reconoce la opción elegida por su
    texto y confunde dos etiquetas iguales: a esas les agrega el ID."""
    pares = list(zip(ids, etiquetas))
    veces = Counter(texto for _, texto in pares)
    return {i: f"{texto} · {i}" if veces[texto] > 1 else texto for i, texto in pares}


def nombre_de(usuarios: pd.DataFrame, usuario: str) -> str:
    fila = usuarios[usuarios["usuario"] == usuario]
    return fila.iloc[0]["nombre"] if not fila.empty else usuario


def postit(p: dict, nombre_autor: str) -> str:
    cat = p.get("categoria", "Idea")
    return (f"<div class='postit postit-{CLASE_POSTIT.get(cat, 'idea')}'>"
            f"<div class='postit-cat'>{esc(cat)}</div>"
            f"<div class='postit-texto'>{esc(p.get('contenido', ''))}</div>"
            f"<div class='postit-pie'>— {esc(nombre_autor)}<br>{esc(p.get('fecha', ''))}</div>"
            f"</div>")


def avatar(foto_url: str, nombre: str, clase: str = "avatar") -> str:
    url = drive_url_directa(foto_url)
    if url:
        return (f"<img class='{clase}' src='{esc(url)}' alt='{esc(nombre)}' "
                f"referrerpolicy='no-referrer'>")
    return f"<div class='{clase} avatar-iniciales'>{esc(iniciales(nombre))}</div>"


# ---------------------------------------------------------------------------
# App instalable en el celular (Android e iOS)
# ---------------------------------------------------------------------------
_SCRIPT_INSTALABLE = """
<script>
(function () {
  // Agrega a la página principal el manifiesto y los íconos (carpeta static/), para que
  // "Agregar a pantalla de inicio" instale SAIMEC con su ícono y sin barra del navegador.
  var base = document.baseURI;
  var url = function (archivo) { return new URL("app/static/" + archivo, base).href; };
  var destinos = [window];
  try { if (window.top && window.top.document) destinos.push(window.top); } catch (e) {}
  destinos.forEach(function (w) {
    try {
      var head = w.document.head;
      // Quita el manifiesto y los íconos de Streamlit para que se use el escudo de SAIMEC
      var ajenos = "link[rel=manifest], link[rel~=icon], link[rel=apple-touch-icon], meta[name=theme-color]";
      var limpiar = function () {
        head.querySelectorAll(ajenos).forEach(function (el) {
          if (!el.hasAttribute("data-saimec")) el.remove();
        });
      };
      limpiar();
      if (!w.__saimecIconos) { w.__saimecIconos = setInterval(limpiar, 2000); }
      if (head.querySelector("link[rel=manifest][data-saimec]")) return;
      var etiquetas = [
        ["link", {rel: "manifest", href: url("manifest.json")}],
        ["link", {rel: "apple-touch-icon", href: url("apple-touch-icon.png")}],
        // Ícono de la pestaña: cambia según el modo claro u oscuro del sistema
        ["link", {rel: "icon", type: "image/png", href: url("favicon-claro.png"),
                  media: "(prefers-color-scheme: light)"}],
        ["link", {rel: "icon", type: "image/png", href: url("favicon-oscuro.png"),
                  media: "(prefers-color-scheme: dark)"}],
        ["meta", {name: "theme-color", content: "#1B2A4A"}],
        ["meta", {name: "mobile-web-app-capable", content: "yes"}],
        ["meta", {name: "apple-mobile-web-app-capable", content: "yes"}],
        ["meta", {name: "apple-mobile-web-app-title", content: "SAIMEC"}],
        ["meta", {name: "apple-mobile-web-app-status-bar-style", content: "black-translucent"}]
      ];
      // Pantalla de arranque en iPhone y iPad (Android la arma solo con el manifiesto):
      // una imagen por tamaño de pantalla, en static/splash/.
      [
        [375, 667, 2],
        [414, 736, 3],
        [375, 812, 3],
        [414, 896, 2],
        [414, 896, 3],
        [390, 844, 3],
        [428, 926, 3],
        [393, 852, 3],
        [430, 932, 3],
        [402, 874, 3],
        [440, 956, 3],
        [768, 1024, 2],
        [820, 1180, 2],
        [834, 1194, 2],
        [1024, 1366, 2]
      ].forEach(function (d) {
        etiquetas.push(["link", {rel: "apple-touch-startup-image",
          href: url("splash/splash-" + d[0] * d[2] + "x" + d[1] * d[2] + ".png"),
          media: "(device-width: " + d[0] + "px) and (device-height: " + d[1] + "px) and " +
                 "(-webkit-device-pixel-ratio: " + d[2] + ") and (orientation: portrait)"}]);
      });
      etiquetas.forEach(function (t) {
        var el = w.document.createElement(t[0]);
        Object.keys(t[1]).forEach(function (k) { el.setAttribute(k, t[1][k]); });
        el.setAttribute("data-saimec", "1");
        head.appendChild(el);
      });
    } catch (e) {}
  });
})();
</script>
"""


def hacer_instalable() -> None:
    """Inyecta el manifiesto y los íconos para poder instalar la app en el celular."""
    st.html(_SCRIPT_INSTALABLE, unsafe_allow_javascript=True)


# En el celular, al tocar una sección del menú lateral el menú se cierra solo.
CERRAR_MENU_JS = """
<script>
(function () {
  if (window.__saimecCerrarMenu) return;
  window.__saimecCerrarMenu = true;
  document.addEventListener('click', function (ev) {
    if (!window.matchMedia('(max-width: 768px)').matches) return;
    var opcion = ev.target.closest('section[data-testid="stSidebar"] [data-testid="stRadio"] label');
    if (!opcion) return;
    setTimeout(function () {
      var btn = document.querySelector('[data-testid="stSidebarCollapseButton"] button');
      if (btn) btn.click();
    }, 250);
  }, true);
})();
</script>
"""


def cerrar_menu_al_elegir() -> None:
    st.html(CERRAR_MENU_JS, unsafe_allow_javascript=True)
