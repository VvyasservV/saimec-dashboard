"""Mi perfil (todos) y gestión de usuarios (solo Admin)."""
from __future__ import annotations

import datetime as dt
import re

import streamlit as st

import auth
import database as db
import drive
import subidas
from componentes import avatar, drive_url_directa, encabezado, html_
from config import hoy
from esquema import (CUENTA_PENDIENTE, DIRECTIVA_APROBADA, DIRECTIVA_SOLICITADA, ROL_ADMIN,
                     ROL_MIEMBRO, ROLES)

PATRON_USUARIO = re.compile(r"^[a-z0-9._-]{3,30}$")


def _campos_perfil(prefijo: str, datos: dict, con_cargo: bool = True) -> dict:
    """Campos del perfil. El cargo solo lo escriben el Admin y la mesa directiva
    (con_cargo=True); en Mi perfil se muestra pero no se puede cambiar."""
    c1, c2 = st.columns(2)
    nombre = c1.text_input("Nombre completo *", datos.get("nombre", ""), key=f"{prefijo}_nombre")
    email = c2.text_input("Correo", datos.get("email", ""), key=f"{prefijo}_email")
    c3, c4 = st.columns(2)
    telefono = c3.text_input("Teléfono / WhatsApp (con lada)", datos.get("telefono", ""),
                             key=f"{prefijo}_tel", placeholder="5215512345678")
    carrera = c4.text_input("Carrera / especialidad", datos.get("carrera", ""), key=f"{prefijo}_car")
    extra = {}
    if con_cargo:
        extra["rol_saimec"] = st.text_input("Cargo en SAIMEC", datos.get("rol_saimec", ""),
                                            key=f"{prefijo}_rs",
                                            placeholder="ej. Presidente, Tesorera, Vocal").strip()
    else:
        # Solo en Mi perfil: mostrar el teléfono lo decide cada persona, no el Admin
        extra["mostrar_telefono"] = st.checkbox(
            auth.ETIQUETA_TELEFONO, db.es_verdadero(datos.get("mostrar_telefono", "")),
            key=f"{prefijo}_ver_tel", help=auth.AYUDA_TELEFONO)
        cargo = str(datos.get("rol_saimec", "") or "").strip()
        st.caption(f"Cargo en SAIMEC: **{cargo or 'sin cargo'}**. Lo asigna el Admin en "
                   "Usuarios.")
    foto = subidas.campo_foto("Foto de perfil (desde tu celular o computadora)",
                              datos.get("foto_url", ""), f"{prefijo}_foto")
    return {"nombre": nombre.strip(), "email": email.strip(), "telefono": telefono.strip(),
            "carrera": carrera.strip(), **extra, "_foto": foto}


def _con_foto(datos: dict, actual: str) -> dict | None:
    """Resuelve la foto (sube el archivo si hay uno). None si falló y ya se avisó."""
    datos = dict(datos)
    campo = datos.pop("_foto")
    try:
        datos["foto_url"] = subidas.foto_final(campo, actual, drive.CARPETA_PERFILES)
    except subidas.ErrorSubida as e:
        st.error(str(e))
        return None
    return datos


def mostrar_perfil() -> None:
    u = auth.usuario_actual()
    encabezado("Mi perfil", "Tus datos de contacto y tu contraseña.")
    datos = db.obtener_usuario(u["usuario"]) or u
    c1, c2 = st.columns([1, 4])
    with c1:
        html_(avatar(datos.get("foto_url", ""), datos.get("nombre", ""), "avatar avatar-grande"))
    with c2:
        st.markdown(f"### {datos.get('nombre', '')}")
        st.caption(f"@{u['usuario']} · {u['rol']}")

    with st.form("perfil"):
        cambios = _campos_perfil("perfil", datos, con_cargo=False)
        if st.form_submit_button("Guardar cambios", type="primary"):
            if not cambios["nombre"]:
                st.warning("El nombre no puede quedar vacío.")
            elif (cambios := _con_foto(cambios, datos.get("foto_url", ""))) is not None:
                db.actualizar_usuario(u["usuario"], cambios, u["usuario"])
                st.session_state["usuario"].update(cambios)
                st.toast("Perfil actualizado")
                st.rerun()

    _seccion_directiva(u, datos)

    st.markdown("#### Cambiar contraseña")
    with st.form("password", clear_on_submit=True):
        actual = st.text_input("Contraseña actual", type="password")
        nueva = st.text_input("Nueva contraseña (mínimo 8 caracteres)", type="password")
        repetir = st.text_input("Repite la nueva contraseña", type="password")
        if st.form_submit_button("Cambiar contraseña"):
            fila = db.obtener_usuario(u["usuario"])
            if not fila or not auth.verificar(actual, fila["password_hash"]):
                st.error("La contraseña actual no es correcta.")
            elif error := auth.error_contrasena(nueva):
                st.error(error)
            elif nueva != repetir:
                st.error("Las contraseñas no coinciden.")
            else:
                db.actualizar_usuario(u["usuario"], {"password_hash": auth.hashear(nueva)},
                                      u["usuario"])
                auth.renovar_sesion()
                st.success("Contraseña actualizada.")


def _seccion_directiva(u: dict, datos: dict) -> None:
    st.markdown("#### Mesa directiva")
    estado = str(datos.get("directiva", "")).strip()
    if estado == DIRECTIVA_APROBADA:
        st.success("Eres parte de la mesa directiva: puedes hacer casi todo lo que hace el "
                   "Admin (proyectos, finanzas, inventario, avisos, archivos, eventos y "
                   "actividad), menos administrar usuarios y atender la bandeja de reportes.")
    elif estado == DIRECTIVA_SOLICITADA:
        st.info("Tu solicitud está pendiente. Un Admin debe aprobarla en Usuarios.")
    else:
        st.caption("Si formas parte de la mesa directiva, pide el acceso. No verás finanzas "
                   "hasta que un Admin lo apruebe.")
        if st.button("Solicitar acceso de mesa directiva"):
            db.solicitar_directiva(u["usuario"], datos.get("nombre", u["usuario"]))
            st.toast("Solicitud enviada")
            st.rerun()


def _cuentas_pendientes(usuarios, u: dict) -> None:
    pend = usuarios[usuarios["activo"].str.upper() == CUENTA_PENDIENTE]
    if pend.empty:
        return
    with st.container(border=True):
        st.markdown(f"#### Cuentas por aprobar ({len(pend)})")
        st.caption("No pueden entrar hasta que las apruebes. Aprueba solo a quien conozcas; "
                   "rechazar deja la cuenta desactivada.")
        for fila in pend.to_dict("records"):
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.text(f"{fila['nombre']} (@{fila['usuario']})\n"
                    f"{fila['email'] or 'sin correo'} · {fila['carrera'] or 'sin carrera'}")
            if c2.button("Aprobar", key=f"cta_ok_{fila['usuario']}", type="primary"):
                db.resolver_cuenta(fila["usuario"], True, u["usuario"])
                st.rerun()
            if c3.button("Rechazar", key=f"cta_no_{fila['usuario']}"):
                db.resolver_cuenta(fila["usuario"], False, u["usuario"])
                st.rerun()


def _solicitudes_directiva(usuarios, u: dict) -> None:
    pend = usuarios[usuarios["directiva"] == DIRECTIVA_SOLICITADA]
    if pend.empty:
        return
    with st.container(border=True):
        st.markdown(f"#### Solicitudes de mesa directiva ({len(pend)})")
        st.caption("Al aprobar, la persona verá finanzas. Rechaza si no es de la mesa directiva.")
        for fila in pend.to_dict("records"):
            c1, c2, c3 = st.columns([3, 1, 1])
            c1.markdown(f"**{fila['nombre']}** (@{fila['usuario']}) · {fila['rol']}")
            if c2.button("Aprobar", key=f"dir_ok_{fila['usuario']}", type="primary"):
                db.resolver_directiva(fila["usuario"], True, u["usuario"])
                st.rerun()
            if c3.button("Rechazar", key=f"dir_no_{fila['usuario']}"):
                db.resolver_directiva(fila["usuario"], False, u["usuario"])
                st.rerun()


def _aviso_autoregistro(usuarios) -> None:
    """Lista las cuentas que se registraron solas en los últimos 14 días (vía Actividad)."""
    act = db.leer_df("Actividad")
    auto = act[act["descripcion"].str.startswith("Se registró por su cuenta")]
    hace_14 = (hoy() - dt.timedelta(days=14)).isoformat()
    auto = auto[auto["fecha_hora"].str[:10] >= hace_14]
    nuevos = usuarios[usuarios["usuario"].isin(auto["usuario"])
                      & usuarios["activo"].map(db.es_verdadero)]
    if nuevos.empty:
        return
    lista = ", ".join(f"{n} (@{u}, {r})" for u, n, r in
                      zip(nuevos["usuario"], nuevos["nombre"], nuevos["rol"]))
    st.info(f"**{len(nuevos)} cuenta(s) nueva(s) creadas por registro** en los últimos 14 días: "
            f"{lista}. Cámbiales el rol abajo si hace falta.")


def mostrar_admin() -> None:
    u = auth.usuario_actual()
    encabezado("Usuarios", "Altas, roles, cuentas activas y contraseñas.")
    usuarios = db.leer_df("Usuarios")
    # Solo el Admin entra aquí; la restricción de roles queda por si algún día se abre a otros.
    es_admin = u["rol"] == ROL_ADMIN
    roles = ROLES if es_admin else [r for r in ROLES if r != ROL_ADMIN]
    _cuentas_pendientes(usuarios, u)
    _solicitudes_directiva(usuarios, u)
    _aviso_autoregistro(usuarios)
    if es_admin:
        _datos_prueba(u)
    _exportar_powerbi()

    st.dataframe(usuarios.drop(columns=["password_hash"])
                 .assign(foto_url=usuarios["foto_url"].map(drive_url_directa)),
                 hide_index=True, width="stretch",
                 column_config={"foto_url": st.column_config.ImageColumn("Foto")})

    with st.expander("Nuevo usuario"):
        with st.form("nuevo_usuario", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            usuario = c1.text_input("Usuario (login) *", placeholder="ana.lopez").strip().lower()
            password = c2.text_input("Contraseña inicial *", type="password")
            rol = c3.selectbox("Rol", roles, index=roles.index(ROL_MIEMBRO))
            datos = _campos_perfil("nuevo", {})
            if st.form_submit_button("Crear usuario", type="primary"):
                if not PATRON_USUARIO.match(usuario):
                    st.error("Usuario inválido: 3-30 caracteres, solo minúsculas, números, '.', '_' o '-'.")
                elif db.obtener_usuario(usuario):
                    st.error("Ese usuario ya existe.")
                elif not datos["nombre"]:
                    st.error("El nombre es obligatorio.")
                elif error := auth.error_contrasena(password):
                    st.error(error)
                elif (datos := _con_foto(datos, "")) is not None:
                    db.crear_usuario({**datos, "usuario": usuario, "rol": rol,
                                      "password_hash": auth.hashear(password)}, u["usuario"])
                    st.toast(f"Usuario {usuario} creado")
                    st.rerun()

    if usuarios.empty:
        return
    with st.expander("Editar rol, cargo, estado o contraseña"):
        op = dict(zip(usuarios["usuario"], usuarios["nombre"] + " (@" + usuarios["usuario"] + ")"))
        sel = st.selectbox("Usuario", list(op), format_func=op.get, key="adm_sel")
        fila = usuarios[usuarios["usuario"] == sel].iloc[0].to_dict()
        if not es_admin and fila["rol"] == ROL_ADMIN:
            st.info("Las cuentas de Admin solo las puede editar otro Admin.")
            return
        with st.form(f"editar_{sel}"):
            c1, c2, c3 = st.columns(3)
            rol = c1.selectbox("Rol", roles, index=roles.index(fila["rol"]) if fila["rol"] in roles
                               else len(roles) - 1)
            directiva = c2.toggle("Mesa directiva (ve finanzas)",
                                  value=fila.get("directiva") == DIRECTIVA_APROBADA)
            activo = c3.toggle("Cuenta activa", value=db.es_verdadero(fila["activo"]))
            cargo = st.text_input("Cargo en SAIMEC", fila.get("rol_saimec", ""), max_chars=60,
                                  placeholder="ej. Presidente, Tesorera, Vocal (vacío = sin cargo)")
            nueva = st.text_input("Restablecer contraseña (déjalo vacío para no cambiarla)",
                                  type="password")
            if st.form_submit_button("Guardar", type="primary"):
                if sel == u["usuario"] and (rol != fila["rol"] or not activo):
                    st.error("No puedes cambiar tu propio rol ni desactivarte.")
                elif nueva and (error := auth.error_contrasena(nueva)):
                    st.error(error)
                else:
                    cambios = {"rol": rol, "rol_saimec": cargo.strip()}
                    if activo != db.es_verdadero(fila["activo"]):   # no toca una cuenta pendiente
                        cambios["activo"] = activo
                    if directiva != (fila.get("directiva") == DIRECTIVA_APROBADA):
                        cambios["directiva"] = DIRECTIVA_APROBADA if directiva else ""
                    if nueva:
                        cambios["password_hash"] = auth.hashear(nueva)
                    db.actualizar_usuario(sel, cambios, u["usuario"])
                    if nueva and sel == u["usuario"]:
                        auth.renovar_sesion()
                    st.toast("Usuario actualizado")
                    st.rerun()

        if sel != u["usuario"]:
            st.caption("Sugerencia: desactivar conserva el historial; eliminar borra la fila.")
            confirmar = st.checkbox(f"Confirmo eliminar a @{sel}", key=f"conf_u_{sel}")
            if st.button("Eliminar usuario", disabled=not confirmar, key=f"del_u_{sel}"):
                db.eliminar_usuario(sel, u["usuario"])
                st.rerun()


def _exportar_powerbi() -> None:
    """Descarga un Excel con todas las hojas, listo para Power BI."""
    with st.expander("Exportar para Power BI"):
        st.caption("Descarga un Excel con todas las hojas del Sheet (sin contraseñas), con fechas "
                   "y números listos. Súbelo a Power BI o reemplaza el anterior en OneDrive para "
                   "que el reporte se actualice.")
        if st.button("Preparar Excel", key="preparar_powerbi"):
            import exportar_powerbi
            st.session_state["excel_powerbi"] = exportar_powerbi.generar_excel()
        if st.session_state.get("excel_powerbi"):
            st.download_button("Descargar SAIMEC_PowerBI.xlsx", st.session_state["excel_powerbi"],
                               file_name="SAIMEC_PowerBI.xlsx", type="primary",
                               mime="application/vnd.openxmlformats-officedocument."
                                    "spreadsheetml.sheet")


def _respaldo_descargado() -> None:
    st.session_state["respaldo_descargado"] = True


def _datos_prueba(u: dict) -> None:
    """Carga o borra ejemplos en Avisos, Horarios, Evidencias, Fotos de eventos y Documentos."""
    import datos_prueba

    hay = sum(int(df.apply(lambda r, h=h: datos_prueba.es_prueba(h, r), axis=1).sum())
              for h in datos_prueba.HOJAS if not (df := db.leer_df(h)).empty)
    with st.expander(f"Datos de prueba y borrar todo ({hay} ejemplos)" if hay
                     else "Datos de prueba y borrar todo"):
        st.caption("Llena Avisos, Horarios, Evidencias, Fotos de eventos y Documentos con ejemplos "
                   "para ver cómo funcionan. Usan los usuarios, proyectos y eventos que ya existen. "
                   "Se reconocen por decir «prueba» y se borran todos con un clic.")
        c1, c2 = st.columns(2)
        if c1.button("Cargar datos de prueba", type="primary", key="prb_cargar"):
            with st.spinner("Cargando…"):
                hechos = db.cargar_datos_prueba(u["usuario"])
            st.toast(f"Se cargaron {sum(hechos.values())} filas de prueba")
            st.rerun()
        if c2.button("Borrar solo los ejemplos", disabled=not hay, key="prb_borrar"):
            with st.spinner("Borrando…"):
                n = db.borrar_datos_prueba(u["usuario"])
            st.toast(f"Se borraron {n} filas de prueba")
            st.rerun()

        st.markdown("#### Borrar todo y empezar con los datos reales")
        st.caption("Vacía todas las pestañas del Sheet: proyectos, Post-its, préstamos, finanzas, "
                   "actividad, calendario, avisos, horarios, carpetas y archivos. En Usuarios solo "
                   "se queda tu cuenta. El inventario se conserva, con todo el material de vuelta "
                   "como disponible. Los archivos que ya estén en Drive no se borran. La app no "
                   "puede deshacerlo, así que primero descarga un respaldo en Excel. Trae contactos "
                   "y finanzas: guárdalo en un lugar privado.")
        if st.button("Preparar respaldo", key="respaldo_preparar"):
            import exportar_powerbi
            with st.spinner("Leyendo todas las pestañas…"):
                st.session_state["respaldo"] = exportar_powerbi.generar_respaldo()
            st.session_state.pop("respaldo_descargado", None)
        if st.session_state.get("respaldo"):
            st.download_button("Descargar respaldo", st.session_state["respaldo"],
                               file_name=f"SAIMEC_respaldo_{hoy().isoformat()}.xlsx",
                               key="respaldo_bajar", on_click=_respaldo_descargado,
                               mime="application/vnd.openxmlformats-officedocument."
                                    "spreadsheetml.sheet")
        listo = st.session_state.get("respaldo_descargado", False)
        confirmar = st.text_input("Escribe SAIMEC para confirmar", key="todo_conf")
        if not listo:
            st.caption("El botón se activa cuando descargues el respaldo y escribas el nombre.")
        if st.button("Borrar todo", type="primary", key="todo_borrar",
                     disabled=not listo or confirmar.strip().upper() != "SAIMEC"):
            with st.spinner("Borrando todo…"):
                n = db.borrar_todo(u["usuario"])
            for clave in ("todo_conf", "respaldo", "respaldo_descargado"):
                st.session_state.pop(clave, None)
            st.toast(f"Listo: se borraron {n} filas. Ya puedes capturar los datos reales.")
            st.rerun()

