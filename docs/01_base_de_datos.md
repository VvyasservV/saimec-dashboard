# Paso 1 · Base de datos en Google Sheets

Crea **un solo archivo** de Google Sheets (ej. `SAIMEC_DB`) con estas **12 pestañas**. Los nombres de las pestañas y de las columnas deben ser **exactamente** los de abajo (mayúsculas, acentos y guiones bajos incluidos), en la fila 1.

> Atajo: no las escribas a mano. Corre `python inicializar_hojas.py` (ver Paso 2) y el script crea todas las pestañas con sus encabezados y tu primer usuario Admin. La fuente de verdad es `esquema.py`.

Convenciones: fechas `AAAA-MM-DD`, fecha con hora `AAAA-MM-DD HH:MM`, booleanos `TRUE`/`FALSE`, listas de usuarios separadas por coma sin espacios.

## 1. `Usuarios`
| Columna | Ejemplo | Notas |
|---|---|---|
| usuario | `ana.lopez` | Login único, minúsculas. Llave de la tabla. |
| nombre | `Ana López Ruiz` | Nombre completo |
| password_hash | `$2b$12$…` | Hash **bcrypt**. Nunca la contraseña en texto plano. |
| rol | `Admin` | `Admin` · `Líder de Proyecto` · `Miembro` |
| email | `ana@saimec.org` | Botón “Correo” del directorio |
| telefono | `5215512345678` | Con lada, solo dígitos (botón WhatsApp) |
| carrera | `Ing. Mecatrónica` | Carrera / especialidad |
| rol_saimec | `Tesorera` | Puesto dentro de la asociación |
| foto_url | `https://drive.google.com/file/d/…/view` | Foto de perfil en Drive |
| activo | `TRUE` | `FALSE` bloquea el acceso sin borrar historial · `PENDIENTE` es una cuenta registrada que espera aprobación |
| fecha_alta | `2026-10-18` | |
| directiva | `Aprobada` | Vacío · `Solicitada` (pendiente, no ve finanzas) · `Aprobada` (ve finanzas) |
| mostrar_telefono | `TRUE` | La persona eligió que los miembros vean su teléfono. Vacío = oculto |

## 2. `Proyectos`
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `PRY-0001` | Generado por la app |
| nombre | `Robot seguidor de línea` | |
| descripcion | | |
| estado | `En Desarrollo` | `Planeación` · `En Desarrollo` · `Pruebas` · `Finalizado` |
| progreso | `65` | 0 a 100 |
| lider | `luis.h` | Usuario del líder |
| equipo | `ana.lopez,carlos.v` | Usuarios separados por coma |
| fecha_inicio | `2026-08-01` | |
| fecha_limite | `2026-10-30` | Aparece en el calendario como “Entrega” |
| presupuesto | `8000` | Solo Admin lo edita |
| actualizado | `2026-10-18 10:30` | Automático |

## 3. `Post_its`
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `PST-A1B2C3` | |
| proyecto_id | `PRY-0001` | |
| autor | `ana.lopez` | |
| categoria | `Urgente/Bloqueo` | `Idea` (amarillo) · `Urgente/Bloqueo` (rojo, dispara alerta) · `Avance` (verde) · `Tarea` (azul) |
| contenido | `Se quemó el driver` | Máx. 280 caracteres |
| fecha | `2026-10-18 10:30` | |

## 4. `Inventario`
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `INV-0001` | ID corto: es lo que lleva el **QR** |
| nombre | `Multímetro Fluke 115` | |
| categoria | `Herramienta` | Herramienta · Componente electrónico · Material · Equipo de cómputo · Consumible · Otro |
| descripcion | | Modelo, notas |
| ubicacion | `Estante A1` | |
| cantidad | `2` | |
| estado | `Disponible` | `Disponible` · `En uso (Prestado)` · `Agotado/Dañado` (dispara alerta) |
| prestado_a | `ana.lopez` | Se llena solo al prestar |
| fecha_prestamo | `2026-10-18 10:30` | Se llena solo al prestar |
| foto_url | | Opcional |

> Cada fila se presta completa. Registra como fila separada cada herramienta que quieras prestar de forma individual (ej. `Multímetro #1`, `Multímetro #2`).

## 5. `Prestamos` (historial)
| Columna | Ejemplo |
|---|---|
| id | `PRE-9F8E7D` |
| item_id | `INV-0001` |
| usuario | `ana.lopez` |
| fecha_prestamo | `2026-10-18 10:30` |
| fecha_devolucion | `2026-10-20 17:00` |
| estado | `Activo` · `Devuelto` |

## 6. `Gastos` (ingresos y egresos)
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `MOV-4C5D6E` | |
| fecha | `2026-10-18` | |
| tipo | `Egreso` | `Ingreso` (solo Admin) · `Egreso` (todos) |
| concepto | `Sensores QTR-8A` | |
| monto | `1800` | Siempre positivo |
| categoria | `Componentes` | Materiales · Componentes · Viáticos · Inscripciones · Patrocinio · Cuotas · Donación · Herramientas · Eventos · Otro |
| proyecto_id | `PRY-0001` | Vacío = gasto general de SAIMEC |
| comprobante_url | `https://drive.google.com/…` | Ticket en Drive |
| registrado_por | `ana.lopez` | |
| registrado_en | `2026-10-18 10:30` | |

## 7. `Actividad` (bitácora / audit log)
| Columna | Ejemplo | Notas |
|---|---|---|
| fecha_hora | `2026-10-18 10:30:15` | |
| usuario | `ana.lopez` | |
| modulo | `Inventario` | Proyectos · Post-its · Inventario · Finanzas · Calendario · Usuarios · Trabajo manual |
| descripcion | `Tomó prestado INV-0001 · Multímetro` | |
| horas | `3` | Solo en registros manuales |
| tipo | `Auto` | `Auto` (lo escribe la app) · `Manual` (trabajo fuera de la plataforma) |

El **semáforo** usa la fecha más reciente de cada usuario en esta pestaña: Activo ≤ 7 días · Regular 7–15 días · Inactivo más de 15 días.

## 8. `Calendario`
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `EVT-1A2B3C` | |
| fecha | `2026-10-20` | |
| hora | `18:00` | Opcional |
| titulo | `Asamblea general` | |
| tipo | `Asamblea` | Asamblea · Reunión · Competencia · Entrega · Taller · Otro |
| lugar | `Auditorio B` | |
| descripcion | | |
| creado_por | `admin` | |

## 9. `Avisos`
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `AVS-1A2B3C` | |
| fecha | `2026-11-28 16:30` | |
| autor | `yasser` | |
| titulo | `Asamblea general` | |
| contenido | `Es obligatoria…` | |
| importante | `TRUE` | Se fija arriba y en Inicio |

## 10. `Horarios`
| Columna | Ejemplo | Notas |
|---|---|---|
| usuario | `ana.lopez` | Llave de la tabla |
| bloques | `Lun-16,Lun-17,Mié-09` | Horas libres de 1 h (día-hora de inicio) |
| nota | `Viernes solo en línea` | |
| actualizado | `2026-11-28 16:30` | |

## 11. `Carpetas` (documentos)
| Columna | Ejemplo |
|---|---|
| id | `CAR-1A2B3C` |
| nombre | `Actas de asamblea` |
| drive_id | ID de la carpeta en Drive |
| creada_por | `yasser` |
| fecha | `2026-11-28 16:30` |

## 12. `Archivos` (evidencias, fotos de eventos y documentos)
| Columna | Ejemplo | Notas |
|---|---|---|
| id | `ARC-1A2B3C` | |
| fecha | `2026-11-28 16:30` | |
| seccion | `Evidencia de trabajo` | `Evidencia de trabajo` · `Foto de evento` · `Documento` |
| titulo, descripcion | | |
| usuario | `ana.lopez` | Quién lo subió |
| proyecto_id, evento_id, carpeta_id | | Opcionales, según la sección |
| nombre_archivo, tipo_mime | `pcb.jpg`, `image/jpeg` | |
| drive_id, url | | Archivo en Google Drive |

> Las pestañas y columnas nuevas se crean solas la primera vez que la app las usa; no hace falta correr nada.

## Consejos
- No cambies el orden ni el nombre de los encabezados a mano; si necesitas una columna nueva agrégala en `esquema.py` y vuelve a correr `inicializar_hojas.py` (solo añade lo que falte).
- Puedes editar datos directamente en Sheets; la app los verá en máximo 1 minuto (o al presionar **Actualizar datos**).
- Activa el historial de versiones de Google Sheets (viene por defecto) como respaldo.
- La app guarda un cambio a la vez, pero no puede ver a quien edita el Sheet a mano. Para borrar u ordenar filas usa la app o hazlo cuando nadie la esté usando. Conviene proteger las pestañas (Datos > Proteger hojas e intervalos) y dejar como editora a la cuenta de servicio.
- **Borrar todo** pide descargar antes un respaldo en Excel. Trae todas las pestañas menos las contraseñas; guárdalo en un lugar privado.
