"""
Pruebas de los apartados nuevos (modo demo): mesa directiva, avisos, horarios,
evidencias/fotos/documentos e importación de inventario.
Ejecuta:  python -m pytest tests -q
"""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
PAGINAS = ["Inicio", "Avisos", "Proyectos", "Fotos de eventos", "Documentos",
           "Horarios", "Miembros", "Inventario", "Finanzas", "Actividad", "Mi perfil",
           "Reportes", "Manual de usuario"]
ICONOS = {"Inicio": "home", "Avisos": "campaign", "Proyectos": "rocket_launch",
          "Fotos de eventos": "photo_library", "Documentos": "folder",
          "Horarios": "schedule", "Miembros": "groups", "Inventario": "inventory_2",
          "Finanzas": "payments", "Actividad": "monitoring", "Mi perfil": "person",
          "Manual de usuario": "menu_book", "Usuarios": "admin_panel_settings",
          "Reportes": "feedback"}


@pytest.fixture(autouse=True)
def _sin_secretos(monkeypatch):
    if (Path(APP).parent / ".streamlit" / "secrets.toml").exists():
        pytest.skip("Hay un secrets.toml local: estas pruebas solo corren en modo demo.")
    monkeypatch.chdir(Path(APP).parent)


def _entrar(usuario: str, password: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    next(w for w in at.text_input if w.label == "Usuario").input(usuario)
    next(w for w in at.text_input if w.label == "Contraseña").input(password)
    next(b for b in at.button if b.label == "Entrar").click()
    at.run()
    assert at.session_state["usuario"]["usuario"] == usuario
    return at


def _ir(at: AppTest, pagina: str) -> AppTest:
    at.session_state["pagina"] = f":material/{ICONOS[pagina]}: {pagina}"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _textos(at: AppTest) -> str:
    partes = [m.value for m in at.markdown] + [e.value for e in at.info] + \
             [e.value for e in at.caption]
    return "\n".join(str(p) for p in partes)


@pytest.mark.parametrize("usuario,password", [("admin", "admin123"), ("lider", "lider123"),
                                              ("miembro", "miembro123"), ("sofia.r", "sofia123")])
def test_todas_las_paginas_abren(usuario, password):
    at = _entrar(usuario, password)
    for p in PAGINAS + (["Usuarios"] if usuario == "admin" else []):
        _ir(at, p)


def test_miembro_no_ve_finanzas():
    at = _ir(_entrar("miembro", "miembro123"), "Finanzas")
    texto = _textos(at)
    assert "Gastos reportados" in texto
    assert "Saldo disponible" not in texto and "Ingresos" not in texto
    assert "¡Alto ahí!" in texto                         # el ajolote policía
    at = _ir(at, "Inicio")
    texto = _textos(at)
    assert "Ingresos $" not in texto and "¡Alto ahí!" in texto


def test_directiva_aprobada_si_ve_finanzas():
    at = _ir(_entrar("sofia.r", "sofia123"), "Finanzas")
    assert "Saldo disponible" in _textos(at)


def test_solicitud_pendiente_no_da_acceso_hasta_aprobar():
    import database as db

    at = _ir(_entrar("diego.m", "diego123"), "Finanzas")
    assert "Saldo disponible" not in _textos(at)
    assert "pendiente" in _textos(at)
    db.resolver_directiva("diego.m", True, "admin")
    at = _ir(at, "Finanzas")               # se aplica sin cerrar sesión
    assert "Saldo disponible" in _textos(at)
    db.resolver_directiva("diego.m", False, "admin")


def test_registro_con_directiva_queda_solicitada():
    import uuid

    import auth
    import database as db

    AppTest.from_file(APP, default_timeout=60).run()
    usuario = f"dir.{uuid.uuid4().hex[:6]}"
    auth.registrar_cuenta({"usuario": usuario, "nombre": "X", "email": "", "directiva": "Aprobada"},
                          "secreta123")
    assert db.obtener_usuario(usuario)["directiva"] == "Solicitada"


def test_publicar_aviso_aparece_en_inicio():
    import database as db

    at = _entrar("admin", "admin123")
    db.publicar_aviso("Aviso de prueba X1", "Contenido", True, "admin", avisar_discord=False)
    at = _ir(at, "Inicio")
    assert "Aviso de prueba X1" in _textos(at)


def test_horarios_guardar_y_contar():
    import database as db
    from vistas.horarios import bloques_de, matriz_coincidencias

    _entrar("lider", "lider123")
    db.guardar_horario("lider", ["Lun-16", "Lun-17"], "")
    h = db.leer_df("Horarios")
    assert bloques_de(h[h["usuario"] == "lider"].iloc[0]["bloques"]) == {"Lun-16", "Lun-17"}
    assert matriz_coincidencias(h).loc[16, "Lun"] >= 2


def test_importar_inventario_excel():
    import io

    import pandas as pd

    import database as db
    import importar_inventario as imp

    crudo = pd.DataFrame([["INVENTARIO GENERAL", None, None, None],
                          [None, None, None, None],
                          ["#", "Descripción de la Herramienta", "Cantidad (Pzs)", "Observaciones / Estado"],
                          [1, "Nivel de burbuja", 4, None],
                          [2, "Kit de taladro", 1, "ta quemado"],
                          [3, "Led luz trasera", None, "freno (2)"],
                          [None, "TOTAL GENERAL DE UNIDADES", 7, None]])
    buf = io.BytesIO()
    crudo.to_excel(buf, header=False, index=False)
    filas = imp.leer_excel(buf.getvalue())
    assert [f["nombre"] for f in filas] == ["Nivel de burbuja", "Kit de taladro", "Led luz trasera"]
    assert filas[1]["estado"] == "Agotado/Dañado"
    assert filas[2]["cantidad"] == 2 and filas[2]["categoria"] == "Componente electrónico"

    _entrar("admin", "admin123")
    antes = len(db.leer_df("Inventario"))
    ids = db.importar_items(filas, "admin")
    assert len(ids) == 3 and len(db.leer_df("Inventario")) == antes + 3


def test_registrar_trabajo_con_evidencia():
    import database as db

    at = _ir(_entrar("miembro", "miembro123"), "Actividad")
    next(w for w in at.text_area if w.label == "¿Qué hiciste? *").input("Soldé el PCB")
    next(w for w in at.text_input if w.label == "o pega un enlace de Google Drive (opcional)").input(
        "https://drive.google.com/file/d/abcdefghijklmnop/view")
    next(b for b in at.button if b.label == "Guardar registro").click()
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    arch = db.leer_df("Archivos")
    fila = arch[arch["titulo"] == "Soldé el PCB"].iloc[0]
    assert fila["seccion"] == "Evidencia de trabajo" and fila["usuario"] == "miembro"
    act = db.leer_df("Actividad")
    trabajo = act[act["descripcion"].str.contains("Soldé el PCB")]
    assert len(trabajo) == 1 and "1 evidencia(s)" in trabajo.iloc[0]["descripcion"]


def test_cargar_y_borrar_datos_prueba():
    import database as db
    import datos_prueba

    _entrar("admin", "admin123")
    db.borrar_datos_prueba("admin")
    antes = {h: len(db.leer_df(h)) for h in datos_prueba.HOJAS}
    hechos = db.cargar_datos_prueba("admin")
    assert hechos["Avisos"] == 3 and hechos["Carpetas"] == 3 and hechos["Archivos"] > 10
    db.cargar_datos_prueba("admin")                     # la segunda vez no duplica
    assert len(db.leer_df("Avisos")) == antes["Avisos"] + 3
    db.borrar_datos_prueba("admin")
    assert {h: len(db.leer_df(h)) for h in datos_prueba.HOJAS} == antes


def test_recordatorio_con_titulo_propio(monkeypatch):
    import notificaciones as notif

    enviados = []
    monkeypatch.setattr(notif, "notificar", lambda t, m, *a, **k: enviados.append((t, m)) or True)
    at = _ir(_entrar("admin", "admin123"), "Avisos")
    next(w for w in at.text_input if w.label == "Título").set_value("Junta mañana")
    next(w for w in at.text_area if w.label == "Mensaje").set_value("Lleven su laptop")
    next(b for b in at.button if b.label == "Enviar recordatorio").click()
    at.run()
    assert ("Junta mañana", "Lleven su laptop") in enviados


def test_tiempo_prestado_colores():
    import datetime as dt

    from config import ahora
    from vistas.inventario import tiempo_prestado

    f = lambda d: (ahora() - dt.timedelta(days=d)).strftime("%Y-%m-%d %H:%M")   # noqa: E731
    assert tiempo_prestado(f(2))[1:] == ("hace 2 días", "verde")
    assert tiempo_prestado(f(10))[2] == "amarillo"
    assert tiempo_prestado(f(20))[2] == "rojo"
    assert tiempo_prestado("")[2] == "gris"


def test_inventario_prestado_ahora_y_documentos_con_visor():
    import database as db

    at = _ir(_entrar("miembro", "miembro123"), "Inventario")
    assert "Prestado ahora" in [t.label for t in at.tabs]
    db.registrar_archivo({"seccion": "Documento", "titulo": "Acta visor", "descripcion": "",
                          "proyecto_id": "", "evento_id": "", "carpeta_id": "CAR-DEMO01",
                          "nombre_archivo": "", "tipo_mime": "", "drive_id": "",
                          "url": "https://drive.google.com/file/d/abcdefghijklmnop/view"}, "admin")
    at = _ir(at, "Documentos")
    assert any(s.label == "Archivo" for s in at.selectbox)
    assert "Acta visor" in _textos(at)


def test_id_drive_de_enlace():
    from vistas.archivos import id_drive

    assert id_drive({"url": "https://drive.google.com/file/d/abcdefghijklmnop/view"}) == "abcdefghijklmnop"
    assert id_drive({"drive_id": "XYZ123", "url": ""}) == "XYZ123"
    assert id_drive({"url": "https://example.com/a.pdf"}) == ""


def test_horarios_mejores_bloques_y_mapa():
    import pandas as pd

    from vistas.horarios import mapa_semana, matriz_coincidencias, mejores_bloques

    h = pd.DataFrame({"usuario": ["a", "b", "c"],
                      "bloques": ["Lun-16,Lun-17", "Lun-16,Mar-09", "Lun-16,Lun-17"]})
    m = matriz_coincidencias(h)
    assert mejores_bloques(m, 2) == [("Lun", 16, 3), ("Lun", 17, 2)]
    html = mapa_semana(m, {"Lun-16": ["a", "b", "c"]}, {("Lun", 16)}, {"a": "Ana"})
    assert "hor-top" in html and "Ana" in html and ">0<" not in html


def test_horario_guarda_color_y_texto_legible():
    import database as db
    from vistas.horarios import colores_de, texto_sobre

    _entrar("lider", "lider123")
    db.guardar_horario("lider", ["Mar-10"], "", "#1F6FEB")
    h = db.leer_df("Horarios")
    assert colores_de(h)["lider"] == "#1F6FEB"
    assert texto_sobre("#FFFF00") == "#111111" and texto_sobre("#111111") == "#FFFFFF"


def test_foto_subida_sin_drive_cabe_en_una_celda():
    import io

    from PIL import Image

    import subidas

    class Archivo:                      # imita lo que devuelve st.file_uploader
        name, type = "foto.png", "image/png"

        def __init__(self, datos):
            self._d = datos

        def getvalue(self):
            return self._d

    buf = io.BytesIO()
    Image.effect_noise((2400, 1800), 90).convert("RGB").save(buf, "PNG")   # foto pesada
    url = subidas.foto_final((Archivo(buf.getvalue()), ""), "", "Fotos de perfil")
    assert url.startswith("data:image/jpeg;base64,") and len(url) <= subidas.MAX_CARACTERES
    assert subidas.foto_final((None, " https://x.y/z.jpg "), url, "x") == "https://x.y/z.jpg"
    assert subidas.foto_final((None, ""), url, "x") == url          # conserva la que tenía


def test_fotos_de_eventos_permite_crear_evento():
    at = _ir(_entrar("lider", "lider123"), "Fotos de eventos")
    assert any(b.label == "Guardar evento" for b in at.button)


def test_drive_sube_archivos_grandes_por_partes(monkeypatch):
    import drive

    llamadas = []

    class Resp:
        def __init__(self, status, headers=None, datos=None):
            self.status_code, self.headers, self._d = status, headers or {}, datos or {}
            self.ok = status < 400
            self.text, self.content = "", b"{}"

        def json(self):
            return self._d

    class Sesion:
        def post(self, url, **kw):
            llamadas.append(("post", kw["params"]["uploadType"]))
            return Resp(200, {"Location": "https://subida"})

        def put(self, url, data, headers, **kw):
            llamadas.append(("put", headers["Content-Range"]))
            fin = int(headers["Content-Range"].split("-")[1].split("/")[0])
            total = int(headers["Content-Range"].split("/")[1])
            if fin + 1 < total:
                return Resp(308, {"Range": f"bytes=0-{fin}"})
            return Resp(200, datos={"id": "ABC", "webViewLink": "https://drive/ABC"})

    monkeypatch.setattr(drive, "_sesion", lambda: Sesion())
    monkeypatch.setattr(drive, "compartir_con_enlace", lambda _id: None)
    res = drive.subir(b"x" * (20 * 1024 * 1024), "video.mp4", "video/mp4", "CARPETA")
    assert res["id"] == "ABC"
    assert llamadas[0] == ("post", "resumable") and len(llamadas) == 1 + 3   # 8 + 8 + 4 MB


def test_miembro_ve_ajolote_en_presupuesto_de_proyectos():
    texto = _textos(_ir(_entrar("miembro", "miembro123"), "Proyectos"))
    assert "Presupuesto asignado" in texto and "¡Alto ahí!" in texto
    assert "$" not in texto.split("Presupuesto asignado")[1][:200]


def test_pase_de_sesion_firmado():
    import time

    import auth
    import database as db
    fila = db.obtener_usuario("miembro")
    pase = auth.crear_pase("miembro", fila["password_hash"])
    assert auth.leer_pase(pase)["usuario"] == "miembro"
    cuerpo, firma = pase.split(".")
    assert auth.leer_pase(f"{cuerpo}.{'0' * len(firma)}") is None          # firma alterada
    otro = auth.crear_pase("admin", fila["password_hash"])                   # hash de otra persona
    assert auth.leer_pase(otro) is None
    assert auth.leer_pase(pase, ahora_=time.time() + auth.DURACION_SESION + 10) is None
    assert auth.leer_pase("basura") is None


def test_recargar_la_pagina_conserva_la_sesion():
    import auth
    at = _entrar("miembro", "miembro123")
    pase = at.query_params[auth.PARAM_SESION]
    pase = pase[0] if isinstance(pase, list) else pase
    nuevo = AppTest.from_file(APP, default_timeout=60)
    nuevo.query_params[auth.PARAM_SESION] = pase
    nuevo.run()
    assert not nuevo.exception
    assert nuevo.session_state["usuario"]["usuario"] == "miembro"


def test_exportar_powerbi_trae_todas_las_hojas_sin_contrasenas():
    import io

    import openpyxl

    import exportar_powerbi
    libro = openpyxl.load_workbook(io.BytesIO(exportar_powerbi.generar_excel()))
    for hoja in ["Usuarios", "Proyectos", "Gastos", "Participacion", "Avisos", "Disponibilidad",
                 "Archivos"]:
        assert hoja in libro.sheetnames
    encabezados = [c.value for c in libro["Usuarios"][1]]
    assert "password_hash" not in encabezados and "directiva" in encabezados
    for fila in libro["Archivos"].iter_rows(values_only=True):
        assert not any(str(v).startswith("data:") for v in fila if v)


def test_modo_oscuro_en_todas_las_paginas():
    at = _entrar("admin", "admin123")
    at.button_group[0].set_value("Oscuro").run()
    assert at.session_state["modo_oscuro"] and at.query_params["modo"] in ("oscuro", ["oscuro"])
    for p in PAGINAS:
        _ir(at, p)



def test_directiva_gestiona_inventario_pero_no_usuarios():
    import auth as _auth
    at = _entrar("sofia.r", "sofia123")
    assert not any("Usuarios" in str(o) for o in at.sidebar.radio[0].options)
    assert "usuarios.gestionar" not in _auth.PERMISOS_DIRECTIVA
    assert "reportes.gestionar" not in _auth.PERMISOS_DIRECTIVA
    assert {"proyectos.eliminar", "finanzas.eliminar", "actividad.ver_todos",
            "calendario.gestionar"} <= _auth.PERMISOS_DIRECTIVA
    at = _ir(at, "Inventario")
    assert any(t.label == "Gestionar inventario" for t in at.tabs)
    at = _ir(_entrar("miembro", "miembro123"), "Inventario")
    assert not any(t.label == "Gestionar inventario" for t in at.tabs)


def test_borrar_todo_deja_solo_al_admin():
    import database as db
    from datos_demo import generar_datos_demo

    backend = db.obtener_backend()
    try:
        n_inv = len(db.leer_df("Inventario"))
        db.borrar_todo("admin")
        assert list(db.leer_df("Usuarios")["usuario"]) == ["admin"]
        assert len(db.leer_df("Inventario")) == n_inv
        for hoja in ["Proyectos", "Gastos", "Avisos", "Horarios", "Prestamos", "Archivos"]:
            assert db.leer_df(hoja).empty, hoja
        assert len(db.leer_df("Actividad")) == 1          # solo queda el registro del borrado
        inv = db.leer_df("Inventario")
        assert not (inv["estado"] == db.ESTADO_PRESTADO).any()
        assert (inv["prestado_a"] == "").all()
    finally:
        backend._datos = generar_datos_demo()
        db.invalidar_cache()


def test_reportes_llegan_al_admin():
    import database as db

    at = _ir(_entrar("miembro", "miembro123"), "Reportes")
    assert not any(t.label.startswith("Bandeja") for t in at.tabs)
    rid = db.enviar_reporte("miembro", "Bug", "Inicio", "Prueba de reporte", "Algo falla")
    try:
        at = _ir(_entrar("admin", "admin123"), "Reportes")
        assert any(t.label.startswith("Bandeja") for t in at.tabs)
        db.atender_reporte(rid, "Resuelto", "Ya quedó", "admin")
        fila = db.leer_df("Reportes").set_index("id").loc[rid]
        assert fila["estado"] == "Resuelto" and fila["respuesta"] == "Ya quedó"
    finally:
        db.eliminar_reporte(rid, "admin")


def test_aviso_de_proyecto_solo_lo_ve_su_equipo():
    import database as db
    from vistas import avisos as av

    proy = db.leer_df("Proyectos").iloc[0].to_dict()
    equipo = av.integrantes(proy)
    fuera = next(x for x in db.leer_df("Usuarios")["usuario"] if x not in equipo and x != "admin")
    db.publicar_aviso("Junta del equipo", "Solo para ustedes", False, proy["lider"],
                      avisar_discord=True, proyecto_id=proy["id"])
    try:
        todos, proyectos = db.leer_df("Avisos"), db.leer_df("Proyectos")
        def ve(usuario, rol="Miembro"):
            return "Junta del equipo" in set(av.visibles(todos, {"usuario": usuario, "rol": rol},
                                                         proyectos)["titulo"])
        assert ve(proy["lider"]) and ve("admin", "Admin")
        assert not ve(fuera)
        lider = {"usuario": proy["lider"], "rol": "Líder de Proyecto"}
        assert proy["id"] in av.destinos(lider, proyectos) or proy["estado"] == "Finalizado"
    finally:
        av_ = db.leer_df("Avisos")
        db.eliminar_aviso(av_[av_["titulo"] == "Junta del equipo"].iloc[0]["id"], "admin")


def test_solicitar_unirse_y_cancelado():
    import database as db
    from esquema import ESTADOS_PROYECTO

    assert "Cancelado" in ESTADOS_PROYECTO
    p = db.leer_df("Proyectos").iloc[0].to_dict()
    equipo_antes = p["equipo"]
    quien = next(x for x in db.leer_df("Usuarios")["usuario"]
                 if x not in p["equipo"].split(",") and x != p["lider"])
    try:
        assert db.solicitar_unirse(p["id"], quien)
        assert not db.solicitar_unirse(p["id"], quien)          # no se duplica
        db.resolver_solicitud(p["id"], quien, True, p["lider"])
        fila = db.leer_df("Proyectos").set_index("id").loc[p["id"]]
        assert quien in fila["equipo"].split(",") and fila["solicitudes"] == ""
        at = _ir(_entrar("miembro", "miembro123"), "Proyectos")
        assert not at.exception
    finally:
        db.actualizar_proyecto(p["id"], {"equipo": equipo_antes, "solicitudes": ""}, "admin")


def test_importar_excel_respeta_ubicacion_e_inventario():
    import io as _io

    import pandas as _pd

    import importar_inventario as imp
    buf = _io.BytesIO()
    _pd.DataFrame({"Descripción": ["Sensores sónicos", "Tijeras"], "Cantidad": [9, 5],
                   "Observaciones": ["", ""], "Ubicación": ["Cajón 4", None]}).to_excel(buf, index=False)
    filas = imp.leer_excel(buf.getvalue(), "Taller", "CIA")
    assert [f["ubicacion"] for f in filas] == ["Cajón 4", "Taller"]
    assert {f["inventario"] for f in filas} == {"CIA"}
    assert filas[0]["categoria"] == "Componente electrónico"


def test_inventario_sin_valor_es_edificio_o():
    import database as _db
    inv = _db.leer_df("Inventario")
    assert set(inv["inventario"]) <= {"Edificio O", "CIA"}
    assert (inv["inventario"] != "").all()


def test_alertas_nuevas_se_mandan_una_sola_vez(monkeypatch):
    import alertas
    import database as _db
    import notificaciones as _n
    mandadas = []
    monkeypatch.setattr(_n, "hay_canal", lambda: True)
    monkeypatch.setattr(_n, "notificar", lambda t, d, c=0, campos=None: mandadas.append(t) or True)
    _db.borrar_filas("Alertas_enviadas", "clave",
                     set(_db.leer_fresco_df("Alertas_enviadas")["clave"]))
    activas = alertas.calcular(_db.leer_df("Inventario"), _db.leer_df("Proyectos"))
    assert activas, "el modo demo debe tener al menos una alerta"
    n = alertas.revisar(forzar=True)
    assert n == len(activas) and mandadas
    mandadas.clear()
    assert alertas.revisar(forzar=True) == 0 and not mandadas
    # Si la alerta desaparece se borra del registro y puede volver a avisarse
    agotado = next(a for a in activas if a["tipo"] == "agotado")
    _db._actualizar("Inventario", agotado["item"]["id"], {"estado": "Disponible"})
    alertas.revisar(forzar=True)
    assert agotado["clave"] not in set(_db.leer_fresco_df("Alertas_enviadas")["clave"])
    _db._actualizar("Inventario", agotado["item"]["id"], {"estado": "Agotado/Dañado"})
    assert alertas.revisar(forzar=True) == 1 and mandadas
