"""
notificaciones.py
=================
Alertas automáticas por Webhook de Discord (y opcionalmente Telegram).

La URL del webhook se lee de `.streamlit/secrets.toml`:

    [notificaciones]
    discord_webhook_url = "https://discord.com/api/webhooks/XXXX/YYYY"
    # Opcional:
    telegram_bot_token = ""
    telegram_chat_id = ""

Si no hay URL configurada, las funciones no hacen nada (no rompen la app).
Los envíos usan un timeout corto y nunca lanzan excepciones hacia la vista.
"""
from __future__ import annotations

import logging

import requests

from config import secreto

log = logging.getLogger(__name__)

# Colores de los "embeds" de Discord (enteros RGB)
COLOR_ROJO = 0xE74C3C
COLOR_NARANJA = 0xF39C12
COLOR_AZUL = 0x3498DB
COLOR_VERDE = 0x2ECC71


def _enviar_discord(titulo: str, descripcion: str, color: int,
                    campos: dict[str, str] | None = None) -> bool:
    url = secreto("notificaciones", "discord_webhook_url", "")
    if not url:
        return False
    embed = {
        "title": titulo[:256],
        "description": descripcion[:4000],
        "color": color,
        "fields": [
            {"name": str(k)[:256], "value": str(v)[:1024] or "—", "inline": True}
            for k, v in (campos or {}).items()
        ],
        "footer": {"text": "Dashboard SAIMEC"},
    }
    try:
        r = requests.post(url, json={"username": "SAIMEC Bot", "embeds": [embed]},
                          timeout=5)
        return r.status_code in (200, 204)
    except requests.RequestException as e:  # red caída, URL inválida, etc.
        log.warning("No se pudo enviar a Discord: %s", e)
        return False


def _enviar_telegram(texto: str) -> bool:
    token = secreto("notificaciones", "telegram_bot_token", "")
    chat_id = secreto("notificaciones", "telegram_chat_id", "")
    if not (token and chat_id):
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat_id, "text": texto[:4000]}, timeout=5)
        return r.ok
    except requests.RequestException as e:
        log.warning("No se pudo enviar a Telegram: %s", e)
        return False


def hay_canal() -> bool:
    """True si hay Discord o Telegram configurado."""
    return bool(secreto("notificaciones", "discord_webhook_url", "")
                or (secreto("notificaciones", "telegram_bot_token", "")
                    and secreto("notificaciones", "telegram_chat_id", "")))


def notificar(titulo: str, descripcion: str, color: int = COLOR_AZUL,
              campos: dict[str, str] | None = None) -> bool:
    """Envía la alerta a todos los canales configurados. Devuelve True si alguno respondió OK."""
    ok_discord = _enviar_discord(titulo, descripcion, color, campos)
    texto_plano = f"{titulo}\n{descripcion}\n" + "\n".join(
        f"• {k}: {v}" for k, v in (campos or {}).items())
    ok_telegram = _enviar_telegram(texto_plano)
    return ok_discord or ok_telegram


# ---------------------------------------------------------------------------
# Alertas específicas del módulo 8
# ---------------------------------------------------------------------------
def alerta_postit_urgente(proyecto: str, autor: str, contenido: str) -> bool:
    return notificar(
        "Post-it URGENTE / Bloqueo",
        contenido,
        COLOR_ROJO,
        {"Proyecto": proyecto, "Autor": autor},
    )


def alerta_inventario_agotado(item_id: str, nombre: str, usuario: str) -> bool:
    return notificar(
        "Inventario agotado o dañado",
        f"El ítem **{nombre}** ({item_id}) pasó a *Agotado/Dañado*.",
        COLOR_NARANJA,
        {"ID": item_id, "Reportado por": usuario},
    )


def alerta_nuevo_gasto(tipo: str, concepto: str, monto: float, proyecto: str,
                       usuario: str) -> bool:
    return notificar(
        f"Nuevo {tipo.lower()} registrado",
        concepto,
        COLOR_AZUL if tipo == "Egreso" else COLOR_VERDE,
        {"Monto": f"${monto:,.2f}", "Proyecto": proyecto or "General",
         "Registrado por": usuario},
    )


def alerta_solicitud_directiva(nombre: str, usuario: str) -> bool:
    return notificar(
        "Solicitud de mesa directiva",
        f"**{nombre}** (@{usuario}) pidió acceso de mesa directiva. Un Admin debe aprobarlo "
        "en Usuarios para que vea finanzas.",
        COLOR_NARANJA,
    )


def alerta_aviso(titulo: str, contenido: str, autor: str, importante: bool) -> bool:
    return notificar(
        f"{'AVISO IMPORTANTE: ' if importante else 'Aviso: '}{titulo}",
        contenido,
        COLOR_ROJO if importante else COLOR_AZUL,
        {"Publicado por": autor},
    )


def alerta_evento(titulo: str, fecha: str, hora: str, lugar: str, tipo: str, autor: str,
                  descripcion: str = "") -> bool:
    cuando = f"{tipo} el **{fecha}**{(' a las ' + hora) if hora else ''}."
    descripcion = str(descripcion or "").strip()
    return notificar(
        f"Nuevo evento: {titulo}",
        cuando + (f"\n\n{descripcion}" if descripcion else ""),
        COLOR_VERDE,
        {"Lugar": lugar or "Por definir", "Agendó": autor},
    )


def alerta_proyecto_fecha(nombre: str, vencido: bool, dias: int, fecha: str, avance: int,
                          lider: str) -> bool:
    if vencido:
        titulo = f"Proyecto vencido: {nombre}"
        texto = f"La fecha límite ({fecha}) pasó hace {dias} día{'s' if dias != 1 else ''}."
    else:
        titulo = f"Proyecto por vencer: {nombre}"
        texto = ("Vence **hoy**." if dias == 0 else
                 f"Vence en {dias} día{'s' if dias != 1 else ''} ({fecha}).")
    return notificar(titulo, texto, COLOR_ROJO if vencido else COLOR_NARANJA,
                     {"Avance": f"{avance} %", "Líder": lider or "Sin líder"})


def resumen_alertas(lineas: list[str]) -> bool:
    return notificar("Alertas del Dashboard", "\n".join(f"• {l}" for l in lineas)[:4000],
                     COLOR_NARANJA)


TITULO_RECORDATORIO = "Recordatorio: sube tus evidencias"


def recordatorio_evidencias(mensaje: str, autor: str, titulo: str = TITULO_RECORDATORIO) -> bool:
    return notificar(
        titulo or TITULO_RECORDATORIO,
        mensaje,
        COLOR_NARANJA,
        {"Enviado por": autor},
    )
