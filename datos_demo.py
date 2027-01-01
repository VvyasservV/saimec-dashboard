"""
datos_demo.py
=============
Datos de ejemplo para el MODO DEMO (cuando no hay credenciales de Google).
Usuarios de prueba:  admin / admin123 · lider / lider123 · miembro / miembro123
"""
from __future__ import annotations

import datetime as dt

import bcrypt

from config import hoy as hoy_local


def _h(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt(rounds=10)).decode()


def generar_datos_demo() -> dict[str, list[dict]]:
    hoy = hoy_local()
    d = lambda n: (hoy + dt.timedelta(days=n)).isoformat()            # noqa: E731
    dh = lambda n, h="10:00": f"{d(n)} {h}"                           # noqa: E731

    usuarios = [
        ("admin", "Andrea Morales Ruiz", "admin123", "Admin", "Ing. Mecatrónica", "Presidenta"),
        ("lider", "Luis Hernández Paz", "lider123", "Líder de Proyecto", "Ing. Electrónica", "Líder Robótica"),
        ("miembro", "Mariana Torres Gil", "miembro123", "Miembro", "Ing. Mecánica", "Vocal"),
        ("carlos.v", "Carlos Vega Soto", "carlos123", "Miembro", "Ing. en Sistemas", "Programación"),
        ("sofia.r", "Sofía Ramírez León", "sofia123", "Líder de Proyecto", "Ing. Industrial", "Tesorera"),
        ("diego.m", "Diego Martínez Cruz", "diego123", "Miembro", "Ing. Mecatrónica", "Diseño CAD"),
    ]
    filas_usuarios = [{
        "usuario": u, "nombre": n, "password_hash": _h(p), "rol": r,
        "email": f"{u.replace('.', '')}@saimec.org", "telefono": f"52155{i:08d}",
        "carrera": c, "rol_saimec": rs, "foto_url": "", "activo": "TRUE",
        "fecha_alta": d(-200 + i * 10),
        # sofia.r (Tesorera) ya es mesa directiva; diego.m lo pidió y espera aprobación
        "directiva": {"sofia.r": "Aprobada", "diego.m": "Solicitada"}.get(u, ""),
        "mostrar_telefono": "TRUE" if u in ("admin", "lider") else "",
    } for i, (u, n, p, r, c, rs) in enumerate(usuarios, start=1)]

    proyectos = [
        {"id": "PRY-0001", "nombre": "Robot seguidor de línea", "estado": "En Desarrollo",
         "progreso": 65, "lider": "lider", "equipo": "miembro,carlos.v,diego.m",
         "descripcion": "Robot para la competencia regional de velocistas.",
         "fecha_inicio": d(-60), "fecha_limite": d(12), "presupuesto": 8000},
        {"id": "PRY-0002", "nombre": "Brazo robótico 5 GDL", "estado": "Pruebas",
         "progreso": 85, "lider": "sofia.r", "equipo": "diego.m,miembro",
         "descripcion": "Brazo impreso en 3D controlado por ESP32.",
         "fecha_inicio": d(-120), "fecha_limite": d(5), "presupuesto": 12000},
        {"id": "PRY-0003", "nombre": "Taller de Arduino para nuevo ingreso", "estado": "Planeación",
         "progreso": 15, "lider": "lider", "equipo": "carlos.v",
         "descripcion": "Taller de 4 sesiones para alumnos de primer semestre.",
         "fecha_inicio": d(-10), "fecha_limite": d(40), "presupuesto": 3000},
        {"id": "PRY-0004", "nombre": "Prótesis de mano (open source)", "estado": "Finalizado",
         "progreso": 100, "lider": "sofia.r", "equipo": "miembro,diego.m,carlos.v",
         "descripcion": "Prótesis mecánica donada a una fundación local.",
         "fecha_inicio": d(-300), "fecha_limite": d(-30), "presupuesto": 6000},
    ]
    for p in proyectos:
        p["actualizado"] = dh(-2)

    postits = [
        ("PRY-0001", "carlos.v", "Idea", "Usar un PID adaptativo según la curvatura."),
        ("PRY-0001", "miembro", "Urgente/Bloqueo", "Se quemó el driver L298N, necesitamos uno nuevo."),
        ("PRY-0001", "lider", "Avance", "Chasis terminado y sensores calibrados."),
        ("PRY-0001", "diego.m", "Tarea", "Diseñar soporte de batería en CAD."),
        ("PRY-0002", "diego.m", "Avance", "Pinza nueva impresa en PETG."),
        ("PRY-0002", "sofia.r", "Tarea", "Grabar video de pruebas para el informe."),
        ("PRY-0003", "carlos.v", "Idea", "Hacer kits con protoboard y LEDs para cada asistente."),
    ]
    filas_postits = [{"id": f"PST-DEMO{i:02d}", "proyecto_id": p, "autor": a, "categoria": c,
                      "contenido": t, "fecha": dh(-i)} for i, (p, a, c, t) in enumerate(postits)]

    inventario = [
        ("Multímetro Fluke 115", "Herramienta", "Estante A1", 2, "Disponible", ""),
        ("Cautín Hakko FX-888D", "Herramienta", "Estante A2", 1, "En uso (Prestado)", "miembro"),
        ("Arduino UNO R3", "Componente electrónico", "Cajón 4", 6, "Disponible", ""),
        ("ESP32 DevKit", "Componente electrónico", "Cajón 4", 4, "En uso (Prestado)", "carlos.v"),
        ("Driver L298N", "Componente electrónico", "Caja negra", 0, "Agotado/Dañado", ""),
        ("Filamento PLA 1 kg", "Consumible", "Estante B1", 3, "Disponible", ""),
        ("Osciloscopio Rigol DS1054Z", "Equipo de cómputo", "Laboratorio", 1, "Disponible", ""),
        ("Kit de llaves Allen", "Herramienta", "Estante A3", 1, "Disponible", ""),
    ]
    filas_inv, filas_prestamos = [], []
    for i, (n, c, ub, q, e, pa) in enumerate(inventario, start=1):
        iid = f"INV-{i:04d}"
        filas_inv.append({"id": iid, "nombre": n, "categoria": c, "descripcion": "",
                          "ubicacion": ub, "cantidad": q, "estado": e, "prestado_a": pa,
                          "fecha_prestamo": dh(-i) if pa else "", "foto_url": "",
                          "inventario": "CIA" if ub.startswith(("Cajón", "Caja ")) else "Edificio O"})
        if pa:
            filas_prestamos.append({"id": f"PRE-DEMO{i:02d}", "item_id": iid, "usuario": pa,
                                    "fecha_prestamo": dh(-i), "fecha_devolucion": "",
                                    "estado": "Activo"})

    movimientos = [
        (-90, "Ingreso", "Patrocinio empresa local", 20000, "Patrocinio", ""),
        (-60, "Ingreso", "Cuotas semestrales", 6000, "Cuotas", ""),
        (-50, "Egreso", "Sensores QTR-8A", 1800, "Componentes", "PRY-0001"),
        (-40, "Egreso", "Motores Pololu 30:1", 2400, "Componentes", "PRY-0001"),
        (-35, "Egreso", "Servomotores MG996R", 3100, "Componentes", "PRY-0002"),
        (-20, "Egreso", "Filamento PETG", 900, "Materiales", "PRY-0002"),
        (-15, "Egreso", "Inscripción competencia", 1500, "Inscripciones", "PRY-0001"),
        (-5, "Egreso", "Papelería para el taller", 450, "Materiales", "PRY-0003"),
        (-200, "Egreso", "Materiales prótesis", 5200, "Materiales", "PRY-0004"),
    ]
    filas_gastos = [{"id": f"MOV-DEMO{i:02d}", "fecha": d(n), "tipo": t, "concepto": c,
                     "monto": m, "categoria": cat, "proyecto_id": p, "comprobante_url": "",
                     "registrado_por": "sofia.r", "registrado_en": dh(n)}
                    for i, (n, t, c, m, cat, p) in enumerate(movimientos)]

    # Actividad: distintos "días desde la última actividad" para ver el semáforo
    actividad = [
        (0, "admin", "Proyectos", "Revisó avances generales", "", "Auto"),
        (-1, "lider", "Proyectos", "Actualizó PRY-0001 progreso=65", "", "Auto"),
        (-3, "carlos.v", "Trabajo manual", "Programación del PID en el laboratorio", 3, "Manual"),
        (-9, "miembro", "Post-its", "Post-it 'Urgente/Bloqueo' en PRY-0001", "", "Auto"),
        (-12, "sofia.r", "Finanzas", "Registró un movimiento (MOV-DEMO05)", "", "Auto"),
        (-25, "diego.m", "Post-its", "Post-it 'Avance' en PRY-0002", "", "Auto"),
    ]
    filas_act = [{"fecha_hora": f"{d(n)} 00:00:00", "usuario": u, "modulo": mo,
                  "descripcion": de, "horas": h, "tipo": t}
                 for n, u, mo, de, h, t in actividad]

    eventos = [
        (2, "18:00", "Asamblea general", "Asamblea", "Auditorio B",
         "Revisión del avance de cada proyecto y votación del presupuesto del semestre."),
        (7, "09:00", "Taller de soldadura", "Taller", "Laboratorio",
         "Trae lentes de seguridad y bata. Cupo para 15 personas."),
        (12, "08:00", "Competencia regional de robótica", "Competencia", "Centro de convenciones",
         "Salida en camión a las 6:30 desde la facultad."),
        (20, "17:00", "Reunión de mesa directiva", "Reunión", "Sala de juntas", ""),
    ]
    filas_eventos = [{"id": f"EVT-DEMO{i:02d}", "fecha": d(n), "hora": h, "titulo": t,
                      "tipo": ti, "lugar": lu, "descripcion": de, "creado_por": "admin"}
                     for i, (n, h, t, ti, lu, de) in enumerate(eventos)]

    avisos = [
        {"id": "AVS-DEMO01", "fecha": dh(-1, "18:00"), "autor": "admin", "importante": "TRUE",
         "titulo": "Asamblea general el viernes",
         "contenido": "Es obligatoria. Traigan el avance de su proyecto."},
        {"id": "AVS-DEMO02", "fecha": dh(-6, "12:30"), "autor": "lider", "importante": "FALSE",
         "titulo": "Nuevo material en el taller",
         "contenido": "Llegaron sensores y servomotores; pídanlos desde Inventario."},
    ]
    horarios = [
        {"usuario": "miembro", "nota": "", "actualizado": dh(-3),
         "bloques": "Lun-16,Lun-17,Mié-16,Mié-17,Vie-10,Vie-11"},
        {"usuario": "carlos.v", "nota": "Los viernes solo en línea", "actualizado": dh(-2),
         "bloques": "Lun-16,Lun-17,Mar-12,Mié-16,Vie-11"},
        {"usuario": "diego.m", "nota": "", "actualizado": dh(-5),
         "bloques": "Lun-17,Mié-16,Mié-17,Jue-09"},
    ]
    carpetas = [{"id": "CAR-DEMO01", "nombre": "Actas de asamblea", "drive_id": "",
                 "creada_por": "admin", "fecha": dh(-20)},
                {"id": "CAR-DEMO02", "nombre": "Reglamentos", "drive_id": "",
                 "creada_por": "admin", "fecha": dh(-12)}]

    # Evidencias, fotos y documentos de ejemplo (mismas ilustraciones que los datos de prueba)
    import pandas as pd

    import datos_prueba
    archivos = datos_prueba.generar(
        pd.DataFrame(filas_usuarios), pd.DataFrame(proyectos), pd.DataFrame(filas_eventos),
        pd.DataFrame(horarios), "admin")["Archivos"]
    archivos = [{**a, "carpeta_id": "CAR-DEMO01"} if a["carpeta_id"] else a for a in archivos]

    return {
        "Avisos": avisos, "Horarios": horarios, "Carpetas": carpetas, "Archivos": archivos,
        "Usuarios": filas_usuarios, "Proyectos": proyectos, "Post_its": filas_postits,
        "Inventario": filas_inv, "Prestamos": filas_prestamos, "Gastos": filas_gastos,
        "Actividad": filas_act, "Calendario": filas_eventos,
        "Reportes": [
            {"id": "REP-DEMO01", "fecha": dh(-1), "usuario": "miembro", "tipo": "Bug",
             "apartado": "Inventario", "titulo": "No carga la foto del multímetro",
             "descripcion": "En el catálogo la tarjeta del multímetro sale sin foto.",
             "captura_url": "", "estado": "Nuevo", "respuesta": "", "actualizado": dh(-1)},
            {"id": "REP-DEMO02", "fecha": dh(-4), "usuario": "lider", "tipo": "Sugerencia",
             "apartado": "Horarios", "titulo": "Poder marcar medias horas",
             "descripcion": "Algunos salimos de clase a la media hora.", "captura_url": "",
             "estado": "En revisión", "respuesta": "Lo vemos para la siguiente versión.",
             "actualizado": dh(-2)},
        ],
    }
