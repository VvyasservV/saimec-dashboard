"""Manual de usuario: cómo usar cada apartado del dashboard, según el rol."""
from __future__ import annotations

import streamlit as st

import auth
from componentes import encabezado, esc, html_, punto, tarjeta
from esquema import DIRECTIVA, ROL_ADMIN, ROL_LIDER, ROLES

# Descripción legible de cada permiso de auth.PERMISOS (la tabla se arma desde ahí)
NOMBRE_PERMISO = {
    "proyectos.crear": "Crear proyectos",
    "proyectos.eliminar": "Eliminar proyectos",
    "proyectos.editar_todos": "Editar cualquier proyecto",
    "proyectos.presupuesto": "Asignar presupuesto y líder",
    "postits.crear": "Pegar Post-its",
    "postits.moderar": "Quitar Post-its de otros",
    "inventario.gestionar": "Agregar, editar o eliminar material",
    "inventario.prestar": "Pedir material prestado",
    "finanzas.ver": "Ver saldos y movimientos de finanzas",
    "finanzas.registrar_egreso": "Reportar egresos (gastos propios)",
    "finanzas.registrar_ingreso": "Registrar ingresos",
    "finanzas.eliminar": "Eliminar movimientos",
    "calendario.gestionar": "Agendar o eliminar eventos",
    "actividad.ver_todos": "Ver la actividad de todos",
    "usuarios.gestionar": "Administrar usuarios",
    "avisos.publicar": "Publicar avisos en el muro",
    "avisos.eliminar_todos": "Quitar avisos de otros",
    "archivos.subir": "Subir evidencias y fotos",
    "archivos.carpetas": "Crear carpetas de documentos",
    "archivos.eliminar_todos": "Eliminar archivos de otros",
    "discord.recordatorio": "Mandar recordatorios a Discord",
}


def _pasos(*pasos: str) -> None:
    html_("<ol class='manual-pasos'>" + "".join(f"<li>{p}</li>" for p in pasos) + "</ol>")


def _nota(texto: str) -> None:
    html_(f"<div class='manual-nota'>{texto}</div>")


def mostrar() -> None:
    u = auth.usuario_actual()
    rol = u["rol"]
    encabezado("Manual de usuario", "Todo lo que necesitas para usar el dashboard de SAIMEC.",
               f"Tu rol: {rol}")

    tabs = st.tabs(["Primeros pasos", "Apartados", "Roles y permisos", "Preguntas frecuentes"])
    with tabs[0]:
        _primeros_pasos()
    with tabs[1]:
        _apartados(rol)
    with tabs[2]:
        _permisos(rol)
    with tabs[3]:
        _preguntas(rol)


# ---------------------------------------------------------------------------
def _primeros_pasos() -> None:
    c1, c2 = st.columns(2)
    with c1, tarjeta("man_cuenta"):
        st.markdown("#### Crear cuenta e iniciar sesión")
        _pasos("En la pantalla de entrada abre la pestaña <b>Crear cuenta</b>.",
               "Llena nombre, usuario (minúsculas, números, punto, guion), correo y una "
               "contraseña de al menos 8 caracteres.",
               "Si la mesa directiva activó un <b>código de registro</b>, escríbelo.",
               "Presiona <b>Crear cuenta</b>: entras directo con rol <b>Miembro</b>.",
               "La próxima vez usa la pestaña <b>Iniciar sesión</b> con tu usuario y contraseña.")
        _nota("¿Necesitas ser Líder de Proyecto o Admin? Pídeselo a un Admin; él cambia tu rol.")
    with c2, tarjeta("man_perfil"):
        st.markdown("#### Completa tu perfil")
        _pasos("Entra al apartado <b>Mi perfil</b>.",
               "Agrega teléfono (con lada, para WhatsApp), carrera y puesto en SAIMEC.",
               "Para la foto: en <b>Foto de perfil</b> elige una imagen de tu celular o "
               "computadora (en el celular también puedes tomarla con la cámara). También "
               "puedes pegar un enlace.",
               "Presiona <b>Guardar cambios</b>.",
               "En la misma página puedes <b>Cambiar contraseña</b>.")

    with tarjeta("man_navegacion"):
        st.markdown("#### Moverte por el dashboard")
        _pasos("Usa el <b>menú lateral</b> para cambiar de apartado.",
               "Los datos se guardan en Google Sheets y se refrescan solos cada minuto. Si alguien "
               "acaba de hacer un cambio y no lo ves, presiona <b>Actualizar datos</b>.",
               "Al terminar, presiona <b>Cerrar sesión</b> (sobre todo en computadoras compartidas).",
               "En el celular, abre el menú con la flecha de la esquina superior izquierda.",
               "En <b>Tema</b>, en el menú lateral, elige <b>Claro</b>, <b>Oscuro</b> o <b>Auto</b> "
               "(sigue el modo de tu celular o computadora). Se recuerda aunque recargues la página.")

    with tarjeta("man_instalar"):
        st.markdown("#### Instalar SAIMEC en tu celular")
        _pasos("<b>Android (Chrome):</b> abre la app, toca el menú <b>⋮</b> y elige "
               "<b>Instalar app</b> o <b>Agregar a pantalla principal</b>.",
               "<b>iPhone (Safari):</b> abre la app, toca <b>Compartir</b> (el cuadro con la "
               "flecha hacia arriba) y elige <b>Agregar a inicio</b>.",
               "Aparece el ícono de SAIMEC junto a tus otras apps y se abre a pantalla completa.")


# ---------------------------------------------------------------------------
def _apartados(rol: str) -> None:
    es_admin, es_lider = rol == ROL_ADMIN, rol in (ROL_ADMIN, ROL_LIDER)

    with st.expander("Inicio", expanded=True):
        st.markdown("Resumen general: tarjetas con proyectos activos, saldo, préstamos y material "
                    "agotado; gráficas de proyectos, finanzas e inventario; calendario del mes, "
                    "próximas fechas y alertas (material agotado y proyectos vencidos o que vencen "
                    "en 7 días o menos).")
        _pasos("Cambia el <b>Mes</b> y el <b>Año</b> para mover el calendario.",
               "Las fechas límite de los proyectos aparecen solas como <b>Entrega</b>.",
               "Pasa el mouse sobre una gráfica para ver los números exactos.")
        if es_lider:
            st.markdown("**Agendar un evento** (Admin y Líder):")
            _pasos("Abre <b>Agendar o eliminar eventos</b> al final de la página.",
                   "Escribe título, tipo, lugar, fecha y hora, y presiona <b>Guardar evento</b>.",
                   "Para borrar uno, elígelo en <b>Evento a eliminar</b> y presiona <b>Eliminar</b>.")

    with st.expander("Proyectos y muro de Post-its"):
        st.markdown("Arriba verás métricas, el **cronograma** (de la fecha de inicio a la fecha "
                    "límite, con una línea roja en el día de hoy) y los proyectos por líder.")
        _pasos("Usa <b>Buscar</b>, <b>Estado</b> o <b>Solo los míos</b> para filtrar la lista.",
               "En <b>Abrir proyecto</b> elige uno para ver su detalle y su muro de Post-its.",
               "Para pegar un Post-it elige la categoría (Idea, Urgente/Bloqueo, Avance o Tarea), "
               "escribe la nota y presiona <b>Pegar Post-it</b>.",
               "Puedes quitar tus propios Post-its en <b>Quitar un Post-it</b>.")
        _nota("Un Post-it <b>Urgente/Bloqueo</b> envía una alerta al canal de la asociación "
              "(Discord o Telegram) si está configurado.")
        if es_lider:
            st.markdown("**Crear y actualizar proyectos** (Admin y Líder):")
            _pasos("Abre <b>Nuevo proyecto</b>, llena los datos y presiona <b>Guardar proyecto</b>. "
                   "Un Líder crea los proyectos a su nombre.",
                   "Dentro del proyecto abre <b>Actualizar avance o editar</b>, mueve el porcentaje, "
                   "cambia el estado o la fecha límite y presiona <b>Actualizar</b>.",
                   "Un Líder solo puede editar los proyectos que lidera; el Admin, cualquiera.")
        if es_admin:
            _nota("Solo el Admin asigna <b>presupuesto</b>, cambia el <b>líder</b> y puede "
                  "<b>eliminar</b> proyectos (marcando la casilla de confirmación).")

    with st.expander("Miembros"):
        _pasos("Busca por nombre, carrera o puesto, o filtra por carrera y rol.",
               "Cada tarjeta muestra los proyectos de la persona.",
               "Usa <b>Correo</b> o <b>WhatsApp</b> para contactarla directamente.")

    with st.expander("Inventario, préstamos y códigos QR"):
        st.markdown("Arriba verás cuánto material hay disponible, prestado o agotado, y gráficas "
                    "por categoría y préstamos por mes.")
        _pasos("<b>Pedir prestado:</b> en <b>Catálogo y préstamo</b> escribe el ID (ej. INV-0001) o "
               "elige el material en la lista y presiona <b>Prestar</b>.",
               "<b>Con QR:</b> escanea la etiqueta del material con la cámara del celular; se abre "
               "el dashboard con el ID ya escrito. Solo presiona <b>Prestar</b>.",
               "<b>Devolver:</b> en <b>Mis préstamos</b> presiona <b>Devolver material</b> cuando lo "
               "regreses a su lugar.",
               "Usa el <b>Catálogo</b> para buscar material por nombre, ID, ubicación, categoría o "
               "estado. Se ve en tarjetas de color (verde disponible, naranja prestado, rojo "
               "dañado) o como tabla.",
               "En <b>Prestado ahora</b> ves qué objetos están fuera, quién los tiene y hace cuánto. "
               "Verde: hasta 7 días; amarillo: hasta 14; rojo: más de 14.")
        if es_admin:
            st.markdown("**Administrar inventario** (solo Admin):")
            _pasos("En <b>Gestionar inventario</b> agrega material con nombre, categoría, cantidad, "
                   "ubicación y estado.",
                   "Para editar o eliminar, elige el ítem, cambia los datos y presiona "
                   "<b>Actualizar</b>, o marca la confirmación y presiona <b>Eliminar ítem</b>.",
                   "Si marcas un ítem como <b>Agotado/Dañado</b> se envía una alerta.",
                   "En <b>Códigos QR</b> elige un ítem y presiona <b>Descargar etiqueta PNG</b> para "
                   "imprimirla y pegarla en el material.")
            _nota("<b>Registrar una devolución</b> (en <b>Prestado ahora</b>) sirve cuando alguien "
                  "olvidó devolver el material en el sistema.")

    with st.expander("Avisos"):
        _pasos("En <b>Avisos</b> ves los comunicados; los importantes salen primero y también "
               "arriba de <b>Inicio</b>.",
               "Admin, Líder y mesa directiva publican en <b>Publicar aviso</b>. Si dejas "
               "<b>Mandar también a Discord</b> encendido, el aviso llega al canal.",
               "<b>Mandar recordatorio a Discord</b> envía un recordatorio al canal. Puedes "
               "cambiar el título y el mensaje; por defecto pide subir las evidencias.")

    with st.expander("Evidencias, fotos de eventos y documentos"):
        _pasos("En <b>Actividad &gt; Registrar trabajo</b> describe lo que hiciste, elige el "
               "proyecto (y el evento si aplica) y adjunta fotos o documentos como evidencia. "
               "Todas se ven en <b>Actividad &gt; Evidencias</b>.",
               "En <b>Fotos de eventos</b> elige el evento y sube sus fotos desde tu celular o "
               "computadora. Admin y Líder pueden crear el evento ahí mismo con <b>Crear evento</b>.",
               "En <b>Documentos</b> abre una carpeta y sube archivos. Admin, Líder y mesa "
               "directiva pueden crear carpetas nuevas.")
        _nota("Todo se guarda en el Drive de la asociación (carpeta <b>SAIMEC Dashboard</b>). "
              "Solo puedes eliminar lo que tú subiste; el Admin puede eliminar cualquier archivo.")

    with st.expander("Horarios"):
        _pasos("En <b>Mi disponibilidad</b> palomea las horas en las que puedes trabajar y "
               "presiona <b>Guardar mi horario</b>.",
               "En <b>Disponibilidad del equipo</b> el mapa de calor muestra cuántas personas "
               "están libres en cada hora y abajo puedes ver quién está libre en un horario.")

    with st.expander("Finanzas"):
        st.markdown("Tarjetas de ingresos, egresos, saldo y presupuesto asignado; gráficas de "
                    "flujo mensual, egresos por categoría, presupuesto por proyecto (ejecutado, "
                    "restante y excedido) y saldo acumulado; tabla de movimientos con filtros.")
        _pasos("Abre <b>Registrar movimiento</b>.",
               "Elige el tipo, escribe el monto, la fecha y el concepto, la categoría y el proyecto "
               "(o General).",
               "Sube la foto del ticket o comprobante desde tu celular o computadora (o pega su "
               "enlace).",
               "Presiona <b>Guardar</b>.")
        _nota("Todos pueden registrar <b>egresos</b>. Solo el Admin registra <b>ingresos</b> y "
              "elimina movimientos." if not es_admin else
              "Como Admin puedes registrar <b>ingresos</b> y eliminar movimientos en "
              "<b>Eliminar un movimiento</b>.")

    with st.expander("Actividad y participación"):
        html_("<p>El <b>Semáforo</b> indica qué tan activo está cada integrante según su última "
              f"acción: {punto('verde')} <b>Activo</b> (7 días o menos) · {punto('amarillo')} "
              f"<b>Regular</b> (de 7 a 15 días) · {punto('rojo')} <b>Inactivo</b> (más de 15 días).</p>")
        _pasos("Casi todo lo que haces en el dashboard se anota solo en la <b>Bitácora</b>.",
               "Para contar trabajo hecho fuera de la plataforma, entra a <b>Registrar trabajo</b>, "
               "elige proyecto, horas y fecha, describe lo que hiciste y presiona "
               "<b>Guardar registro</b>.",
               "En <b>Estadísticas</b> verás la actividad por semana, por apartado y por persona.",
               "En <b>Bitácora</b> puedes filtrar y presionar <b>Exportar CSV</b>.")
        if not es_lider:
            _nota("Como Miembro ves solo tu propio semáforo y tu bitácora.")

    if es_admin:
        with st.expander("Usuarios (solo Admin)"):
            _pasos("Revisa el aviso de <b>cuentas nuevas creadas por registro</b>: entran como "
                   "Miembro.",
                   "En <b>Editar rol, estado o contraseña</b> elige a la persona, cambia su rol y "
                   "presiona <b>Guardar</b>.",
                   "Para restablecer una contraseña olvidada, escribe una nueva en ese mismo "
                   "formulario y compártela con la persona.",
                   "Para dar de baja a alguien, apaga <b>Cuenta activa</b> (conserva su historial). "
                   "Eliminar borra la fila por completo.",
                   "También puedes crear cuentas tú mismo en <b>Nuevo usuario</b>.")
            _nota("<b>Código de registro:</b> si quieres que solo se registren integrantes de "
                  "SAIMEC, agrega <code>codigo_registro = \"TU-CODIGO\"</code> en la sección "
                  "<code>[app]</code> de los Secrets de Streamlit (Manage app → Settings → Secrets) "
                  "y compártelo solo con ellos.")


# ---------------------------------------------------------------------------
def _permisos(rol: str) -> None:
    st.caption("Esta tabla se genera desde la configuración real de permisos de la app. "
               "Tu columna está resaltada.")
    st.caption("La columna Mesa directiva se SUMA al rol de la persona y solo aplica cuando un "
               "Admin aprueba su solicitud.")
    cab = "".join(f"<th class='{'actual' if r == rol else ''}'>{esc(r)}</th>" for r in ROLES)
    cab += f"<th>{esc(DIRECTIVA)}</th>"
    filas = ""
    for permiso, roles in auth.PERMISOS.items():
        celdas = "".join(
            f"<td class='{'actual' if r == rol else ''}'>"
            f"<span class='{'si' if r in roles else 'no'}'>{'Sí' if r in roles else '—'}</span></td>"
            for r in ROLES)
        extra = permiso in auth.PERMISOS_DIRECTIVA
        celdas += f"<td><span class='{'si' if extra else 'no'}'>{'+ Sí' if extra else '—'}</span></td>"
        filas += f"<tr><td>{esc(NOMBRE_PERMISO.get(permiso, permiso))}</td>{celdas}</tr>"
    html_(f"<div class='manual-tabla-wrap'><table class='manual-tabla'><thead><tr><th>Acción</th>"
          f"{cab}</tr></thead><tbody>{filas}</tbody></table></div>")


# ---------------------------------------------------------------------------
def _preguntas(rol: str) -> None:
    preguntas = [
        ("Sale \"Google Sheets está ocupado o rechazó la petición\"",
         "Google limita cuántas lecturas se hacen por minuto. Espera unos segundos y presiona "
         "<b>Actualizar datos</b> en el menú."),
        ("No veo un cambio que alguien acaba de hacer",
         "Los datos se guardan en caché un minuto. Presiona <b>Actualizar datos</b>."),
        ("Mi foto no aparece",
         "Súbela otra vez desde <b>Mi perfil</b> con <b>Foto de perfil</b>. Si pegaste un "
         "enlace de Drive, revisa que esté compartido como <b>Cualquier persona con el "
         "enlace</b>."),
        ("Olvidé mi contraseña",
         "Pídele a un Admin que la restablezca en <b>Usuarios</b>. Después cámbiala tú en "
         "<b>Mi perfil</b> → <b>Cambiar contraseña</b>."),
        ("Dice \"Demasiados intentos\"",
         "Por seguridad, después de 5 intentos fallidos se bloquea un minuto. La cuenta "
         "regresiva avanza sola y al llegar a cero vuelve a aparecer el formulario."),
        ("Soy de la mesa directiva y no veo finanzas",
         "Ve a <b>Mi perfil</b> y presiona <b>Solicitar acceso de mesa directiva</b>. Un Admin "
         "la aprueba en <b>Usuarios</b>; en cuanto lo haga verás finanzas sin cerrar sesión."),
        ("¿Dónde se guardan mis evidencias y fotos?",
         "En el Google Drive de la asociación, carpeta <b>SAIMEC Dashboard</b>. Si la subida "
         "directa aún no está configurada, sube el archivo a Drive y pega el enlace."),
        ("Necesito otro rol (Líder o Admin)",
         "Las cuentas nuevas entran como Miembro. Un Admin puede cambiar tu rol."),
        ("El QR no abre el préstamo",
         "El Admin debe tener configurada la URL pública de la app (<code>url_publica</code> en "
         "Secrets) antes de descargar las etiquetas."),
    ]
    for pregunta, respuesta in preguntas:
        with st.expander(pregunta):
            html_(f"<p>{respuesta}</p>")
