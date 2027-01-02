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
    "reportes.enviar": "Reportar problemas, bugs o sugerencias",
    "reportes.gestionar": "Atender los reportes (bandeja)",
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
               "Presiona <b>Crear cuenta</b>. Un Admin debe aprobarla antes de que puedas entrar; "
               "empiezas con rol <b>Miembro</b>.",
               "Cuando te aprueben, usa la pestaña <b>Iniciar sesión</b> con tu usuario y contraseña.")
        _nota("¿Necesitas ser Líder de Proyecto o Admin? Pídeselo a un Admin; él cambia tu rol.")
    with c2, tarjeta("man_perfil"):
        st.markdown("#### Completa tu perfil")
        _pasos("Entra al apartado <b>Mi perfil</b>.",
               "Actualiza cuando quieras tu nombre, correo, teléfono (con lada, para WhatsApp) y "
               "carrera. Tu cargo en SAIMEC lo asigna el Admin.",
               "Marca <b>Mostrar mi teléfono a los miembros</b> si quieres que te escriban por "
               "WhatsApp. Si no, solo lo ven los Admin.",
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
               "Tu sesión se mantiene aunque recargues la página o presiones <b>Actualizar datos</b> "
               "(dura hasta 30 días en ese dispositivo).",
               "Al terminar, presiona <b>Cerrar sesión</b> (sobre todo en computadoras compartidas).",
               "En el celular, abre el menú con la flecha de la esquina superior izquierda.",
               "En <b>Tema</b>, en el menú lateral, elige <b>Claro</b>, <b>Oscuro</b> o <b>Auto</b> "
               "(sigue el modo de tu celular o computadora). El cambio es al instante y se recuerda "
               "aunque recargues la página. También está en la pantalla de inicio de sesión.")
        _nota("Puedes subir fotos y archivos de hasta <b>50 MB</b>. Las fotos de iPhone (HEIC) "
              "también se aceptan.")

    st.markdown("#### Instalar SAIMEC como app")
    st.caption("SAIMEC se instala desde el navegador, sin tienda de apps. Queda con el ícono de la "
               "asociación (cambia según el modo claro u oscuro del sistema), se llama SAIMEC y "
               "se abre a pantalla completa con su pantalla de carga.")
    c1, c2 = st.columns(2)
    with c1, tarjeta("man_inst_android"):
        st.markdown("##### Android")
        _pasos("Abre la app en <b>Google Chrome</b> e inicia sesión.",
               "Toca el menú <b>⋮</b> (tres puntos, arriba a la derecha).",
               "Elige <b>Instalar app</b>. Si no aparece, elige <b>Agregar a pantalla principal</b> "
               "y luego <b>Instalar</b>.",
               "Deja el nombre <b>SAIMEC</b> y confirma. El ícono aparece en tu pantalla de inicio "
               "y en el cajón de apps.")
        _nota("<b>Samsung Internet:</b> toca el menú <b>≡</b> (abajo a la derecha) y elige "
              "<b>Agregar página a</b> → <b>Pantalla de inicio</b>.")
    with c2, tarjeta("man_inst_iphone"):
        st.markdown("##### iPhone")
        _pasos("Abre la app en <b>Safari</b>. En iPhone solo Safari instala con el ícono y la "
               "pantalla de carga de SAIMEC.",
               "Toca <b>Compartir</b> (el cuadro con la flecha hacia arriba, en la barra de abajo).",
               "Desliza hacia abajo y toca <b>Agregar a inicio</b>.",
               "Deja el nombre <b>SAIMEC</b> y toca <b>Agregar</b>.")
        _nota("Si no ves <b>Agregar a inicio</b>, toca <b>Editar acciones</b> al final de la lista "
              "y actívala.")
    c1, c2 = st.columns(2)
    with c1, tarjeta("man_inst_ipad"):
        st.markdown("##### iPad")
        _pasos("Abre la app en <b>Safari</b>.",
               "Toca <b>Compartir</b> (arriba a la derecha, junto a la barra de direcciones).",
               "Elige <b>Agregar a inicio</b> y luego <b>Agregar</b>.")
    with c2, tarjeta("man_inst_compu"):
        st.markdown("##### Computadora (Windows, Mac o Linux)")
        _pasos("Abre la app en <b>Chrome</b> o <b>Edge</b>.",
               "Haz clic en el ícono de <b>Instalar</b> que aparece al final de la barra de "
               "direcciones (una pantalla con una flecha).",
               "Si no aparece: en Chrome abre el menú <b>⋮</b> → <b>Transmitir, guardar y "
               "compartir</b> → <b>Instalar página como app</b>; en Edge, menú <b>…</b> → "
               "<b>Aplicaciones</b> → <b>Instalar este sitio como aplicación</b>.",
               "En Mac con Safari: menú <b>Archivo</b> → <b>Agregar al Dock</b>.")
    _nota("¿Ya la tenías instalada y sigue con el ícono o el nombre viejo? Borra el ícono de tu "
          "pantalla de inicio y vuelve a instalarla con estos pasos. El celular guarda el ícono, "
          "el nombre y la pantalla de carga del momento en que la instalaste.")


# ---------------------------------------------------------------------------
def _apartados(rol: str) -> None:
    es_admin, es_lider = rol == ROL_ADMIN, rol in (ROL_ADMIN, ROL_LIDER)

    with st.expander("Inicio", expanded=True):
        st.markdown("Resumen general: tarjetas con proyectos activos, saldo, préstamos y material "
                    "agotado; gráficas de proyectos, finanzas e inventario; calendario del mes, "
                    "próximas fechas y alertas (material agotado y proyectos vencidos o que vencen "
                    "en 7 días o menos). Cada alerta nueva se manda una vez al canal de Discord; si "
                    "se resuelve y vuelve a pasar, se avisa otra vez.")
        _nota("Si no eres Admin ni mesa directiva, el saldo y las gráficas de finanzas aparecen "
              "tapados por el ajolote policía.")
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
               "En <b>Abrir proyecto</b> toca el botón de uno para ver su detalle y su muro de Post-its.",
               "Para pegar un Post-it elige la categoría (Idea, Urgente/Bloqueo, Avance o Tarea), "
               "escribe la nota y presiona <b>Pegar Post-it</b>.",
               "Puedes quitar tus propios Post-its en <b>Quitar un Post-it</b>.",
               "<b>Unirte a un proyecto:</b> ábrelo y presiona <b>Solicitar unirme</b>. El líder "
               "te acepta o te rechaza; mientras tanto puedes cancelar tu solicitud.",
               "Cuando un proyecto termina queda como <b>Finalizado</b>, y si se suspende, como "
               "<b>Cancelado</b>. Los dos se ocultan de la lista (fíltralos en <b>Estado</b>) y "
               "se conservan como historial con su equipo.")
        _nota("Un Post-it <b>Urgente/Bloqueo</b> envía una alerta al canal de la asociación "
              "(Discord o Telegram) si está configurado.")
        if es_lider:
            st.markdown("**Crear y actualizar proyectos** (Admin y Líder):")
            _pasos("Abre <b>Nuevo proyecto</b>, llena los datos y presiona <b>Guardar proyecto</b>. "
                   "Un Líder crea los proyectos a su nombre.",
                   "Dentro del proyecto abre <b>Actualizar avance o editar</b>, mueve el porcentaje, "
                   "cambia el estado o la fecha límite y presiona <b>Actualizar</b>.",
                   "Un Líder solo puede editar los proyectos que lidera; el Admin, cualquiera.",
                   "Si alguien pidió unirse, arriba de Proyectos sale un aviso. Abre el proyecto y "
                   "presiona <b>Aceptar</b> (entra al equipo) o <b>Rechazar</b>.",
                   "Para cerrar un proyecto cambia su estado a <b>Finalizado</b> o <b>Cancelado</b>. "
                   "El rol de Líder no cambia solo: si ya no lidera nada, un Admin puede pasarlo "
                   "a Miembro.")
        _nota("El <b>presupuesto asignado</b> de cada proyecto solo lo ven el Admin y la mesa "
              "directiva; los demás ven al ajolote policía en su lugar.")
        if es_admin:
            _nota("Solo el Admin asigna <b>presupuesto</b>, cambia el <b>líder</b> y puede "
                  "<b>eliminar</b> proyectos (marcando la casilla de confirmación).")

    with st.expander("Miembros"):
        _pasos("Busca por nombre, carrera o puesto, o filtra por carrera y rol.",
               "Cada tarjeta muestra los proyectos de la persona.",
               "Presiona <b>WhatsApp</b> para escribirle directo (si eligió mostrar su teléfono), <b>Gmail</b> para abrir un correo "
               "nuevo ya dirigido a la persona, o <b>Copiar</b> junto a su correo para pegarlo "
               "donde quieras.")

    with st.expander("Inventario, préstamos y códigos QR"):
        st.markdown("Hasta arriba elige qué inventario ver: <b>Edificio O</b>, <b>CIA</b> o "
                    "<b>Todos</b>. Todo lo de la página (números, gráficas, catálogo y QR) se filtra "
                    "con esa opción. Abajo verás cuánto material hay disponible, prestado o agotado, "
                    "y gráficas por categoría y préstamos por mes.", unsafe_allow_html=True)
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
        if auth.puede("inventario.gestionar"):
            st.markdown("**Administrar inventario** (Admin y mesa directiva):")
            _pasos("En <b>Gestionar inventario</b> agrega material con nombre, categoría, cantidad, "
                   "inventario (Edificio O o CIA), ubicación y estado.",
                   "<b>Importar desde Excel:</b> sube el archivo, elige a qué inventario van y "
                   "presiona <b>Importar</b>. Si el Excel trae una columna <b>Ubicación</b> (por "
                   "ejemplo, Cajón 4), cada ítem conserva la suya.",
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
               "En <b>¿Para quién?</b> puedes elegir <b>Todos</b> o <b>Solo el equipo</b> de un "
               "proyecto. Ese aviso solo lo ven el líder y el equipo del proyecto (y el Admin), y "
               "no se manda al Discord general. El Líder puede mandarlos a los proyectos que lidera.",
               "<b>Mandar recordatorio a Discord</b> envía un recordatorio al canal. Puedes "
               "cambiar el título y el mensaje; por defecto pide subir las evidencias.")

    with st.expander("Evidencias, fotos de eventos y documentos"):
        _pasos("En <b>Actividad &gt; Registrar trabajo</b> describe lo que hiciste, elige el "
               "proyecto (y el evento si aplica) y adjunta fotos o documentos como evidencia. "
               "Todas se ven en <b>Actividad &gt; Evidencias</b>.",
               "En <b>Fotos de eventos</b> elige el evento y sube sus fotos desde tu celular o "
               "computadora. Admin y Líder pueden crear el evento ahí mismo con <b>Crear evento</b>.",
               "En <b>Documentos</b> toca el botón de una carpeta para abrirla y sube archivos. Admin, Líder y mesa "
               "directiva pueden crear carpetas nuevas.",
               "En <b>Ver documento</b> elige un archivo de la carpeta para verlo ahí mismo, sin "
               "descargarlo: imágenes, PDF, Word, Excel y PowerPoint.")
        _nota("Todo se guarda en el Drive de la asociación (carpeta <b>SAIMEC Dashboard</b>). "
              "Solo puedes eliminar lo que tú subiste; el Admin puede eliminar cualquier archivo.")

    with st.expander("Horarios"):
        _pasos("En <b>Mi disponibilidad</b> palomea las horas en las que puedes trabajar, elige "
               "<b>Mi color</b> (así te verán los demás) y presiona <b>Guardar mi horario</b>.",
               "En <b>Disponibilidad del equipo</b> el podio muestra los 3 mejores horarios, con "
               "cuántas personas están libres y quiénes.",
               "En <b>Semana del equipo</b> cada celda dice cuántos están libres; pasa el cursor "
               "(o toca la celda en el celular) para ver sus nombres. Las franjas de color son "
               "de cada persona.",
               "En <b>Horas libres por persona</b> ves cuántas horas tiene cada quien, y en "
               "<b>¿Quién está libre?</b> eliges un día y una hora para ver la lista.")

    with st.expander("Finanzas"):
        _nota("Los saldos y movimientos solo los ven el Admin y la mesa directiva aprobada. Los "
              "demás ven al ajolote policía, pero sí pueden reportar sus egresos.")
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

    with st.expander("Reportes: problemas, bugs y sugerencias"):
        _pasos("Entra a <b>Reportes</b> en el menú lateral, pestaña <b>Enviar reporte</b>.",
               "Elige el tipo: <b>Problema</b> (algo no funciona como esperabas), <b>Bug</b> (un "
               "error o algo que se ve mal) o <b>Sugerencia</b> (una idea para mejorar).",
               "Elige en qué parte de la app pasó, escribe un título y explica qué pasó y cómo "
               "repetirlo. Si puedes, adjunta una captura de pantalla.",
               "Presiona <b>Enviar reporte</b>. En <b>Mis reportes</b> ves si ya lo revisaron y "
               "la respuesta del Admin.")
        if auth.puede("reportes.gestionar"):
            _nota("Como Admin, en la pestaña <b>Bandeja</b> ves todos los reportes, filtras por "
                  "estado y tipo, y en <b>Atender un reporte</b> cambias el estado (Nuevo, En "
                  "revisión, Resuelto o Descartado) y escribes una respuesta.")

    if auth.puede("usuarios.gestionar"):
        with st.expander("Usuarios (solo Admin)"):
            _pasos("En <b>Cuentas por aprobar</b> aprueba a quien conozcas. Nadie que se registre "
                   "puede entrar antes de eso. Rechazar deja la cuenta desactivada.",
                   "En <b>Editar rol, cargo, estado o contraseña</b> elige a la persona, cambia su rol o "
                   "escribe su cargo (Presidente, Tesorera, Vocal…) y "
                   "presiona <b>Guardar</b>.",
                   "Para restablecer una contraseña olvidada, escribe una nueva en ese mismo "
                   "formulario y compártela con la persona.",
                   "Para dar de baja a alguien, apaga <b>Cuenta activa</b> (conserva su historial). "
                   "Eliminar borra la fila por completo.",
                   "También puedes crear cuentas tú mismo en <b>Nuevo usuario</b>.",
                   "Aprueba o rechaza las solicitudes de <b>mesa directiva</b> que aparecen arriba.",
                   "<b>Exportar para Power BI:</b> presiona <b>Preparar Excel</b> y luego "
                   "<b>Descargar SAIMEC_PowerBI.xlsx</b>. Trae todas las hojas sin contraseñas, "
                   "listo para subirlo a Power BI.",
                   "<b>Datos de prueba:</b> carga ejemplos en Avisos, Horarios, Evidencias, Fotos de "
                   "eventos y Documentos para enseñar la app; <b>Borrar solo los ejemplos</b> los "
                   "quita sin tocar lo demás.",
                   "<b>Borrar todo:</b> en ese mismo apartado, descarga el respaldo, escribe SAIMEC y presiona "
                   "<b>Borrar todo</b> para vaciar el Sheet y empezar con los datos reales. Solo se "
                   "quedan tu cuenta y el inventario, con todo el material disponible.")
            _nota("La mesa directiva puede hacer todo esto excepto dar o quitar el rol de "
                  "<b>Admin</b>, editar o eliminar cuentas de Admin y usar los datos de prueba.")
            _nota("<b>Código de registro:</b> si quieres que solo manden solicitud integrantes de "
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
         "En el Google Drive de la asociación, carpeta <b>SAIMEC Dashboard</b>. Mientras el Drive "
         "no esté conectado, las imágenes se guardan dentro del propio Sheet y siguen viéndose."),
        ("Sale \"This app has gone to sleep\" (la app está dormida)",
         "Si nadie la abre en varias horas, Streamlit la pone a dormir para ahorrar recursos. "
         "Presiona <b>Yes, get this app back up!</b> y espera de 30 segundos a un minuto mientras "
         "despierta. No se pierde nada: los datos están en Google Sheets. Pasa igual en la app "
         "instalada en el celular."),
        ("Instalé la app y me pide iniciar sesión otra vez",
         "Es normal la primera vez: la app instalada tiene su propia sesión. Entra una vez y se "
         "mantiene aunque la cierres o recargues."),
        ("La app instalada sigue con el ícono o nombre de Streamlit",
         "Se instaló antes de que tuviera el ícono de SAIMEC. Borra el ícono y vuelve a "
         "instalarla (ve <b>Primeros pasos</b> → <b>Instalar SAIMEC como app</b>)."),
        ("No se leen bien las letras o los colores se ven raros",
         "En el menú lateral, en <b>Tema</b>, elige <b>Claro</b> u <b>Oscuro</b> en lugar de "
         "<b>Auto</b>."),
        ("Necesito otro rol (Líder o Admin)",
         "Las cuentas nuevas entran como Miembro. Un Admin puede cambiar tu rol."),
        ("El QR no abre el préstamo",
         "El Admin debe tener configurada la URL pública de la app (<code>url_publica</code> en "
         "Secrets) antes de descargar las etiquetas."),
    ]
    for pregunta, respuesta in preguntas:
        with st.expander(pregunta):
            html_(f"<p>{respuesta}</p>")
