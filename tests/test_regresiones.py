"""
Acciones normales que cambiaban o perdían datos sin avisar (modo demo).
Ejecuta:  python -m pytest tests -q
"""
from __future__ import annotations

import pytest
from test_nuevos import _entrar, _ir

import auth
import database as db
from config import hoy

pytestmark = pytest.mark.usefixtures("demo_limpio")

ADMIN = ("admin", "admin123")


def _boton(at, etiqueta: str, clave: str | None = None):
    return next(b for b in at.button if b.label == etiqueta and clave in (None, b.key))


def _campo(lista, etiqueta: str):
    return next(w for w in lista if w.label == etiqueta)


def _sin_excepcion(at):
    assert not at.exception, [e.value for e in at.exception]
    return at


def _proyecto(nombre: str = "Con inactivos", **cambios) -> str:
    return db.crear_proyecto({"nombre": nombre, "descripcion": "", "estado": "En Desarrollo",
                              "progreso": 0, "lider": "lider", "equipo": "miembro,sofia.r",
                              "fecha_inicio": "", "fecha_limite": "", "presupuesto": 0,
                              **cambios}, "admin")


def _leer(tabla: str, llave: str) -> dict:
    return db.leer_df(tabla).set_index("id").loc[llave].to_dict()


# ---- Editar un proyecto ------------------------------------------------------
def _editar(pid: str, cuenta=ADMIN):
    at = _entrar(*cuenta)
    at.session_state["proyecto_sel"] = pid
    return _ir(at, "Proyectos")


def test_guardar_sin_tocar_nada_no_escribe_nada():
    pid = _proyecto()
    for usuario in ("lider", "miembro"):
        db.actualizar_usuario(usuario, {"activo": False}, "admin")
    antes = _leer("Proyectos", pid)
    at = _editar(pid)
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid) == antes
    assert not db.leer_df("Actividad")["descripcion"].str.contains(f"Actualizó {pid}").any()


def test_las_personas_inactivas_se_distinguen_y_se_conservan_al_guardar_otra_cosa():
    pid = _proyecto()
    for usuario in ("lider", "miembro"):
        db.actualizar_usuario(usuario, {"activo": False}, "admin")
    at = _editar(pid)
    assert _campo([s for s in at.selectbox if s.form_id == f"editar_{pid}"],
                  "Líder").options[-1].endswith("(inactivo)")
    _campo(at.slider, "Progreso (%)").set_value(40)
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    p = _leer("Proyectos", pid)
    assert (p["progreso"], p["lider"], p["equipo"]) == (40, "lider", "miembro,sofia.r")


def test_si_se_quita_a_alguien_del_equipo_si_se_guarda():
    pid = _proyecto()
    at = _editar(pid)
    equipo = next(m for m in at.multiselect if m.label == "Equipo" and m.form_id == f"editar_{pid}")
    equipo.unselect(equipo.value[0])
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid)["equipo"] == "sofia.r"


def test_un_proyecto_sin_lider_no_recibe_uno_por_accidente():
    pid = _proyecto(lider="")
    at = _editar(pid)
    _campo(at.slider, "Progreso (%)").set_value(40)
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid)["lider"] == ""


# ---- Registrar trabajo --------------------------------------------------------
def _llenar_trabajo(at, evidencia: str = ""):
    _campo(at.text_area, "¿Qué hiciste? *").input("Soldé el PCB")
    _campo(at.number_input, "Horas").set_value(3.0)
    _campo(at.text_input, "o pega un enlace de Google Drive (opcional)").input(evidencia)
    _boton(at, "Guardar registro").click()
    return _sin_excepcion(at.run())


def _trabajos():
    act = db.leer_df("Actividad")
    return act[act["descripcion"].str.contains("Soldé el PCB")]


def test_si_el_trabajo_no_se_guarda_se_avisa_y_no_se_pierde_lo_escrito(monkeypatch):
    at = _ir(_entrar("miembro", "miembro123"), "Actividad")
    backend = db.obtener_backend()
    real = backend.agregar

    def falla(nombre, fila):
        if nombre == "Actividad":
            raise ConnectionError("sin red")
        real(nombre, fila)
    monkeypatch.setattr(backend, "agregar", falla)
    at = _llenar_trabajo(at, "https://drive.google.com/file/d/abcdefghijklmnop/view")
    assert any("No se pudo guardar" in e.value for e in at.error)
    assert not at.toast
    assert _campo(at.text_area, "¿Qué hiciste? *").value == "Soldé el PCB"
    assert _campo(at.number_input, "Horas").value == 3.0

    # Al volver a intentarlo se guarda una vez, sin repetir la evidencia
    monkeypatch.setattr(backend, "agregar", real)
    _boton(at, "Guardar registro").click()
    at = _sin_excepcion(at.run())
    assert list(_trabajos()["horas"]) == [3.0]
    assert "1 evidencia(s)" in _trabajos().iloc[0]["descripcion"]
    assert (db.leer_df("Archivos")["titulo"] == "Soldé el PCB").sum() == 1


def test_el_formulario_de_trabajo_se_limpia_al_guardar_y_al_faltar_datos_no():
    at = _ir(_entrar("miembro", "miembro123"), "Actividad")
    _campo(at.number_input, "Horas").set_value(5.0)
    _boton(at, "Guardar registro").click()
    at = _sin_excepcion(at.run())
    assert any("Describe" in w.value for w in at.warning)
    assert _campo(at.number_input, "Horas").value == 5.0
    at = _llenar_trabajo(at)
    assert _campo(at.text_area, "¿Qué hiciste? *").value == ""
    assert _campo(at.number_input, "Horas").value == 1.0


# ---- Etiquetas repetidas --------------------------------------------------------
def _prestados() -> list[str]:
    ids = [db.crear_item({"nombre": "Cautín", "categoria": "Herramienta", "cantidad": 1,
                          "estado": "Disponible"}, "admin") for _ in range(2)]
    for i in ids:
        assert db.prestar_item(i, "miembro")[0]
    return ids


def _documentos() -> list[str]:
    carpeta = db.crear_carpeta("Actas", "", "admin")
    return [db.registrar_archivo({"seccion": "Documento", "titulo": "Acta", "carpeta_id": carpeta,
                                  "url": "https://ejemplo.com/a", "drive_id": ""}, "admin")
            for _ in range(2)]


def _dos(crear):
    return lambda: [crear() for _ in range(2)]


def _avisos() -> list[str]:
    for _ in range(2):
        db.publicar_aviso("Repetido", "Hola", False, "admin", avisar_discord=False)
    avisos = db.leer_df("Avisos")
    return list(avisos[avisos["titulo"] == "Repetido"]["id"])


def _postits() -> list[str]:
    for _ in range(2):
        db.crear_postit("PRY-0001", "Robot", "admin", "Idea", "Repetido")
    notas = db.leer_df("Post_its")
    return list(notas[notas["contenido"] == "Repetido"]["id"])


CASOS = {
    "aviso": ("Avisos", _avisos, "Aviso", "Eliminar aviso", "Avisos"),
    "movimiento": ("Finanzas", _dos(lambda: db.registrar_movimiento(
        {"fecha": hoy().isoformat(), "tipo": "Egreso", "concepto": "Cable", "monto": 50,
         "categoria": "Otro", "proyecto_id": "", "comprobante_url": ""}, "admin")),
        "Movimiento", "Eliminar movimiento", "Gastos"),
    "evento": ("Inicio", _dos(lambda: db.crear_evento(
        {"fecha": hoy().isoformat(), "hora": "", "titulo": "Junta", "tipo": "Reunión",
         "lugar": "", "descripcion": ""}, "admin")), "Evento a eliminar", "Eliminar", "Calendario"),
    "post-it": ("Proyectos", _postits, "Post-it", "Quitar", "Post_its"),
    "reporte": ("Reportes", _dos(lambda: db.enviar_reporte(
        "miembro", "Bug", "Inicio", "Falla", "x")), "Reporte", "Eliminar reporte", "Reportes"),
    "documento": ("Documentos", _documentos, "Archivo", "Eliminar", "Archivos"),
    "préstamo": ("Inventario", _prestados, "Objeto", "Registrar devolución", "Inventario"),
}


@pytest.mark.parametrize("cual", [0, 1])
@pytest.mark.parametrize("caso", CASOS)
def test_con_etiquetas_iguales_se_toca_el_elegido(monkeypatch, caso, cual):
    pagina, crear, selector, boton, tabla = CASOS[caso]
    monkeypatch.setattr(db, "ahora_txt", lambda segundos=False: "2026-12-01 10:00")
    at = _entrar(*ADMIN)
    ids = crear()
    at = _ir(at, pagina)
    sel = [s for s in at.selectbox if s.label == selector][-1]
    sel.select(ids[cual])
    _sin_excepcion(at.run())
    if caso == "reporte":
        next(c for c in at.checkbox if c.label == "Confirmo eliminar este reporte").check()
        at.run()
    [b for b in at.button if b.label == boton][-1].click()
    _sin_excepcion(at.run())
    df = db.leer_df(tabla)
    if caso == "préstamo":
        df = df[df["estado"] != "Disponible"]
    assert set(ids) & set(df["id"]) == {ids[1 - cual]}


@pytest.mark.parametrize("cual", [0, 1])
def test_un_aviso_de_equipo_llega_al_proyecto_elegido_aunque_haya_otro_igual(cual):
    elegido = [_proyecto("Dron"), _proyecto("Dron")][cual]
    at = _ir(_entrar(*ADMIN), "Avisos")
    destino = _campo(at.selectbox, "¿Para quién?")
    destino.select(elegido)
    _campo(at.text_input, "Título *").input("Solo dron")
    _campo(at.text_area, "Mensaje *").input("Hola")
    _boton(at, "Publicar").click()
    _sin_excepcion(at.run())
    avisos = db.leer_df("Avisos")
    assert list(avisos[avisos["titulo"] == "Solo dron"]["proyecto_id"]) == [elegido]


def test_dos_personas_con_el_mismo_nombre_se_distinguen_al_elegir_lider():
    for usuario in ("ana.1", "ana.2"):
        db.crear_usuario({"usuario": usuario, "nombre": "Ana López", "rol": "Miembro"}, "admin")
    pid = _proyecto()
    at = _editar(pid)
    lider = next(s for s in at.selectbox if s.label == "Líder" and s.form_id == f"editar_{pid}")
    assert {"Ana López · ana.1", "Ana López · ana.2"} <= set(lider.options)
    lider.select("ana.2")
    _boton(at, "Actualizar").click()
    _sin_excepcion(at.run())
    assert _leer("Proyectos", pid)["lider"] == "ana.2"


def test_solo_las_etiquetas_repetidas_llevan_el_id():
    from componentes import opciones_de

    assert opciones_de(["1", "2", "3"], ["Acta", "Lista", "Acta"]) == {
        "1": "Acta · 1", "2": "Lista", "3": "Acta · 3"}


# ---- Contraseñas largas ---------------------------------------------------------
LARGA = "á" * 37            # 37 letras, 74 bytes: bcrypt acepta hasta 72


@pytest.mark.parametrize("password,valida", [
    ("a" * 7, False), ("a" * 8, True), ("a" * 72, True), ("a" * 73, False),
    ("á" * 36, True), (LARGA, False)])
def test_limite_de_la_contrasena(password, valida):
    assert (auth.error_contrasena(password) is None) is valida
    if valida:
        assert auth.verificar(password, auth.hashear(password))


def _intentar_registro():
    from test_registro import _app, _registrar
    return _registrar(_app(), **{"Usuario *": "ana.larga", "Contraseña *": LARGA,
                                 "Repite la contraseña *": LARGA})


def _intentar_cambio():
    at = _ir(_entrar("miembro", "miembro123"), "Mi perfil")
    _campo(at.text_input, "Contraseña actual").input("miembro123")
    _campo(at.text_input, "Nueva contraseña (mínimo 8 caracteres)").input(LARGA)
    _campo(at.text_input, "Repite la nueva contraseña").input(LARGA)
    _boton(at, "Cambiar contraseña").click()
    return at.run()


def _intentar_alta():
    at = _ir(_entrar(*ADMIN), "Usuarios")
    _campo(at.text_input, "Usuario (login) *").input("ana.larga")
    _campo(at.text_input, "Contraseña inicial *").input(LARGA)
    next(w for w in at.text_input if w.label.startswith("Nombre")).input("Ana")
    _boton(at, "Crear usuario").click()
    return at.run()


def _intentar_restablecer():
    at = _ir(_entrar(*ADMIN), "Usuarios")
    _campo(at.text_input, "Restablecer contraseña (déjalo vacío para no cambiarla)").input(LARGA)
    _boton(at, "Guardar").click()
    return at.run()


@pytest.mark.parametrize("intentar", [_intentar_registro, _intentar_cambio, _intentar_alta,
                                      _intentar_restablecer])
def test_una_contrasena_demasiado_larga_se_explica(intentar):
    at = _sin_excepcion(intentar())
    assert any("demasiado larga" in e.value for e in at.error)
    assert db.obtener_usuario("ana.larga") is None


# ---- Moderar Post-its -------------------------------------------------------------
@pytest.mark.parametrize("cuenta,todas", [(ADMIN, True), (("sofia.r", "sofia123"), True),
                                          (("miembro", "miembro123"), False)])
def test_quien_puede_quitar_postits_de_otros(cuenta, todas):
    at = _editar("PRY-0001", cuenta)
    notas = db.leer_df("Post_its")
    notas = notas[notas["proyecto_id"] == "PRY-0001"]
    esperadas = notas if todas else notas[notas["autor"] == cuenta[0]]
    assert 0 < len(esperadas) and len(notas) > 1
    assert len(_campo(at.selectbox, "Post-it").options) == len(esperadas)


def test_al_actualizar_la_app_no_se_queda_la_conexion_anterior(demo_limpio):
    """Streamlit Cloud cambia el código sin reiniciar y conserva lo que está en caché: una
    conexión hecha con la versión anterior no tendría los métodos nuevos."""
    import importlib

    import database as db
    db.obtener_backend()
    importlib.reload(db)                 # lo que hace Streamlit cuando cambia el archivo
    assert type(db.obtener_backend()) is db.MemoriaBackend
    assert db.obtener_backend() is db.obtener_backend()       # y sigue siendo una sola
