"""
🧪 Datos de demostracion: peticiones, precedentes y compromisos FICTICIOS.

Las fechas se calculan desde "ahora", para que el demo siempre se vea al dia. La
historia que cuentan los datos:

- Hace unos tres meses empezo el piloto de Chasqui. Antes, una peticion tardaba entre
  3 y 6 semanas en tener respuesta; despues, entre horas y 3 dias.
- Hoy hay 14 peticiones abiertas en las tres unidades: desde kits escolares (que el
  relacionista resuelve en terreno) hasta el reasentamiento de 120 familias con una
  "nueva ciudad".
- Hay compromisos de acuerdos anteriores vencidos: la causa tipica de nuevos conflictos.

Dos peticiones vienen de notas de voz reales del demo (audios sinteticos en data/demo),
con su transcripcion de Whisper guardada en data/demo/transcripciones.json.
"""

from __future__ import annotations

import json
import random
from datetime import timedelta

from . import catalogo as cat
from . import db
from .config import load_config


def _transcripcion(archivo: str) -> dict:
    cfg = load_config()
    ruta = cfg.demo_dir / "transcripciones.json"
    if not ruta.exists():
        return {}
    d = json.loads(ruta.read_text(encoding="utf-8"))
    return next((v for k, v in d.items() if k.startswith(archivo)), {})


def _usd(pen: float) -> float:
    return round(pen / cat.tc(), -2)


ABIERTAS = [
    # --- Unidad Wayra (cobre, Apurimac) -------------------------------------------------
    dict(com="WAYRA-04", horas=5, por="Rubén Chipana", canal="Asamblea comunal", entrada="audio",
         archivo="nota_hatun_ayllu.mp3",
         titulo="Renegociar la servidumbre del tramo de 6 km de la ruta de concentrado y construir un coliseo",
         resumen=("La comunidad exige renegociar la servidumbre vencida en octubre del tramo de 6 km de la ruta de "
                  "concentrado: S/ 7.5 M por cinco años y un coliseo techado. Si no hay respuesta en 4 días, "
                  "bloquean la vía. El Frente de Defensa respalda y una radio transmitió la asamblea."),
         categoria="Tierras y compensacion", monto_pen=7_500_000, ben=410, plazo=4, medida="Ultimátum con fecha",
         tension=5, base="Derecho territorial o servidumbre", actores=["Frente de Defensa", "Radio local"],
         soluciones=[{"id": "TIE-SERVIDUMBRE", "cantidad": 240, "descripcion": "48 ha por 5 años"},
                     {"id": "DEP-COLISEO", "cantidad": 1, "descripcion": "Coliseo techado"}],
         citas=["si la empresa no viene a negociar, nosotros cerramos la carretera"]),
    dict(com="WAYRA-05", horas=26, por="Marleny Huamaní", canal="Reunión con autoridades", entrada="texto",
         titulo="Plan de desarrollo urbano: agua, desagüe, pistas, colegio y posta para 950 familias",
         resumen=("El alcalde del centro poblado y la junta presentaron un plan de desarrollo urbano para 950 familias: "
                  "agua y desagüe, pistas, colegio y posta. Monto referencial US$ 18 M. Acompañó el asesor de un "
                  "congresista. No anuncian medidas; piden una mesa de trabajo en 60 días."),
         categoria="Infraestructura y vivienda", monto_usd=18_000_000, ben=950, plazo=60, medida="Ninguna",
         tension=3, base="Expectativa de beneficios o desarrollo", actores=["Alcaldía", "Congresista"],
         soluciones=[{"id": "AGU-POTABLE", "cantidad": 6, "descripcion": "Agua potable para 950 familias"},
                     {"id": "AGU-UBS", "cantidad": 950, "descripcion": "Desagüe con biodigestor"},
                     {"id": "INF-PISTAS", "cantidad": 2, "descripcion": "Pistas y veredas"},
                     {"id": "EDU-COLEGIO", "cantidad": 1, "descripcion": "Colegio"},
                     {"id": "SAL-POSTA", "cantidad": 1, "descripcion": "Posta de salud"}],
         citas=["queremos ser una ciudad de verdad, no un campamento"]),
    dict(com="WAYRA-01", horas=40, por="Marleny Huamaní", canal="Asamblea comunal", entrada="audio",
         titulo="Becas universitarias y técnicas para 40 jóvenes de la comunidad",
         resumen=("La asamblea pide financiar estudios superiores para 40 jóvenes egresados: 15 universitarios y 25 en "
                  "institutos. Estiman S/ 2.1 M. Señalan que otra comunidad ya recibió becas. Ambiente tranquilo; el "
                  "presidente dijo que evaluarán medidas si no hay respuesta antes del inicio de clases."),
         categoria="Educacion", monto_pen=2_100_000, ben=40, plazo=35, medida="Anuncio verbal", tension=2,
         base="Expectativa de beneficios o desarrollo", actores=[],
         soluciones=[{"id": "EDU-BECA-UNI", "cantidad": 15, "descripcion": "15 becas universitarias"},
                     {"id": "EDU-BECA-TEC", "cantidad": 25, "descripcion": "25 becas técnicas"}],
         citas=["nuestros hijos también quieren ser ingenieros de la mina"]),
    dict(com="WAYRA-02", horas=14, por="Edwin Ccahua", canal="Asamblea comunal", entrada="audio",
         titulo="Monitoreo participativo del manantial y reservorio de riego",
         resumen=("Los comuneros reportan menor caudal y agua turbia en el manantial desde la ampliación del depósito de "
                  "desmonte. Piden monitoreo con laboratorio independiente y un reservorio de riego. Una ONG ambiental "
                  "los asesora. Podrían movilizarse en 12 días."),
         categoria="Agua y saneamiento", monto_pen=2_400_000, ben=260, plazo=12, medida="Anuncio verbal",
         tension=4, base="Impacto ambiental percibido", actores=["ONG"],
         soluciones=[{"id": "AGU-MONITOREO", "cantidad": 1, "descripcion": "Monitoreo con laboratorio independiente"},
                     {"id": "RIE-SISTEMA", "cantidad": 1, "descripcion": "Reservorio de riego"}],
         citas=["el agua ya no es la misma desde que movieron el desmonte"]),
    dict(com="WAYRA-06", horas=60, por="Rubén Chipana", canal="Carta o memorial", entrada="foto",
         titulo="Antena de telefonía e internet: la comunidad no tiene señal",
         resumen=("La junta directiva pide una antena de telefonía móvil con internet: no hay señal en la comunidad y "
                  "los estudiantes caminan una hora para hacer tareas. No indican monto ni plazo."),
         categoria="Conectividad", monto_usd=None, ben=190, plazo=None, medida="Ninguna", tension=2,
         base="Expectativa de beneficios o desarrollo", actores=[],
         soluciones=[{"id": "CON-ANTENA", "cantidad": 1, "descripcion": "Antena 4G"}], citas=[]),
    dict(com="WAYRA-07", horas=110, por="Rubén Chipana", canal="Mesa de diálogo", entrada="texto",
         titulo="Compensación por menor caudal del río en época seca y revestimiento de canales",
         resumen=("Los regantes señalan que el río baja de caudal en época seca por la captación de la mina. Piden una "
                  "compensación de US$ 350 mil y revestir canales. Se pidió a Medio Ambiente el registro de caudales "
                  "de los últimos 3 años antes de decidir."),
         categoria="Agua y saneamiento", monto_usd=350_000, ben=140, plazo=20, medida="Anuncio verbal", tension=3,
         base="Impacto ambiental percibido", actores=[],
         soluciones=[{"id": "RIE-SISTEMA", "cantidad": 1, "descripcion": "Revestimiento de canales"}],
         estado="Información solicitada", nota="Pendiente: registro de caudales 2023-2026 (Medio Ambiente).",
         citas=[]),
    # --- Unidad Qori (oro, La Libertad) --------------------------------------------------
    dict(com="QORI-01", horas=9, por="Doris Rebaza", canal="Reunión con junta directiva", entrada="audio",
         archivo="nota_nueva_esperanza.mp3",
         titulo="Cumplir el acuerdo de marzo de 2025: contratar a 25 pobladores y capacitarlos",
         resumen=("Reclaman que del acuerdo de marzo de 2025 (40 puestos en contratistas) solo se cumplieron 15. Piden "
                  "contratar a los 25 restantes y capacitarlos como operadores de maquinaria (unos S/ 300 mil). Si no "
                  "hay respuesta en 6 días, paro en la vía de acceso principal."),
         categoria="Cumplimiento de acuerdos", monto_pen=300_000, ben=25, plazo=6, medida="Ultimátum con fecha",
         tension=4, base="Incumplimiento de un acuerdo previo", actores=["Teniente gobernador"],
         soluciones=[{"id": "EMP-EMPLEO", "cantidad": 25, "descripcion": "25 puestos en contratistas"},
                     {"id": "EMP-CAPACITA", "cantidad": 25, "descripcion": "Operadores de maquinaria"}],
         citas=["ya no creemos en las actas, queremos ver a la gente trabajando"]),
    dict(com="QORI-05", horas=20, por="Wilmer Sánchez", canal="Mesa de diálogo", entrada="texto",
         titulo="Reasentamiento del sector Pampa Alta (120 familias): nueva ciudad con servicios",
         resumen=("Por la ampliación del depósito de desmonte, 120 familias del sector Pampa Alta deben reasentarse. "
                  "Piden una nueva ciudad con viviendas, agua, desagüe, luz, colegio, posta y losa. Estiman US$ 14 M. "
                  "Participan el alcalde y la Defensoría del Pueblo."),
         categoria="Infraestructura y vivienda", monto_usd=14_000_000, ben=120, plazo=90, medida="Ninguna",
         tension=3, base="Derecho territorial o servidumbre", actores=["Alcaldía", "Defensoría del Pueblo"],
         soluciones=[{"id": "INF-CIUDAD", "cantidad": 1.2, "descripcion": "Nueva ciudad para 120 familias"}],
         citas=["no nos vamos a mudar a casas peores que las que tenemos"]),
    dict(com="QORI-04", horas=30, por="Wilmer Sánchez", canal="Asamblea comunal", entrada="audio",
         titulo="Coliseo techado para la comunidad",
         resumen=("La asamblea pide un coliseo techado; la losa actual está deteriorada. Estiman US$ 1.1 M. Dicen que "
                  "otra comunidad del distrito recibió uno. Podrían marchar si no hay respuesta en 20 días."),
         categoria="Deporte y recreacion", monto_usd=1_100_000, ben=280, plazo=20, medida="Anuncio verbal",
         tension=3, base="Expectativa de beneficios o desarrollo", actores=[],
         soluciones=[{"id": "DEP-COLISEO", "cantidad": 1, "descripcion": "Coliseo techado"}], citas=[]),
    dict(com="QORI-02", horas=72, por="Julio Alvarado", canal="Carta o memorial", entrada="foto",
         titulo="Sistema de agua potable y posta de salud",
         resumen=("El memorial pide agua potable para 310 familias y una posta de salud: el establecimiento más cercano "
                  "está a más de una hora. Estiman S/ 9 M. Dan 30 días para una respuesta."),
         categoria="Agua y saneamiento", monto_pen=9_000_000, ben=310, plazo=30, medida="Anuncio verbal", tension=3,
         base="Impacto social (empleo, tránsito, polvo)", actores=[],
         soluciones=[{"id": "AGU-POTABLE", "cantidad": 2, "descripcion": "Agua potable para 310 familias"},
                     {"id": "SAL-POSTA", "cantidad": 1, "descripcion": "Posta de salud"}], citas=[]),
    dict(com="QORI-06", horas=3, por="Wilmer Sánchez", canal="Visita domiciliaria", entrada="audio",
         titulo="Campaña médica y kits escolares para 60 niños",
         resumen=("La junta pide una campaña médica (polvo y problemas respiratorios) y kits escolares para 60 niños "
                  "antes de fin de año. Unos S/ 55 mil. Ambiente tranquilo."),
         categoria="Salud", monto_pen=55_000, ben=60, plazo=25, medida="Ninguna", tension=1,
         base="Expectativa de beneficios o desarrollo", actores=[],
         soluciones=[{"id": "SAL-CAMPANA", "cantidad": 1, "descripcion": "Campaña médica"},
                     {"id": "EDU-ESCOLAR", "cantidad": 60, "descripcion": "Kits escolares"}], citas=[]),
    # --- Unidad Yuraq (polimetalico, Ancash) ---------------------------------------------
    dict(com="YURAQ-01", horas=18, por="Teófilo Ramírez", canal="Asamblea comunal", entrada="audio",
         titulo="Control del polvo en la vía, monitoreo del agua y siembra de agua (qochas)",
         resumen=("Reclaman polvo en 8 km de vía por el tránsito de camiones y menor caudal en los puquiales. Piden riego "
                  "de la vía, monitoreo de agua y tres qochas. Estiman S/ 1.2 M. Ultimátum de 7 días con el Frente de "
                  "Defensa de Huallanca."),
         categoria="Medio ambiente", monto_pen=1_200_000, ben=340, plazo=7, medida="Ultimátum con fecha",
         tension=4, base="Impacto ambiental percibido", actores=["Frente de Defensa"],
         soluciones=[{"id": "AMB-POLVO", "cantidad": 8, "descripcion": "8 km de vía"},
                     {"id": "AGU-MONITOREO", "cantidad": 1, "descripcion": "Monitoreo de agua"},
                     {"id": "AMB-QOCHAS", "cantidad": 3, "descripcion": "Tres qochas"}],
         citas=["los camiones pasan y el polvo cae en nuestros pastos"]),
    dict(com="YURAQ-02", horas=44, por="Teófilo Ramírez", canal="Reunión con junta directiva", entrada="texto",
         titulo="Mejorar el camino vecinal y construir un puente",
         resumen=("Piden mejorar el camino vecinal (que también usan los camiones de la mina) y un puente sobre el río. "
                  "Estiman US$ 900 mil. Sin medidas anunciadas."),
         categoria="Infraestructura y vivienda", monto_usd=900_000, ben=230, plazo=45, medida="Anuncio verbal",
         tension=2, base="Impacto social (empleo, tránsito, polvo)", actores=[],
         soluciones=[{"id": "INF-CAMINO", "cantidad": 1, "descripcion": "Camino vecinal"},
                     {"id": "INF-PUENTE", "cantidad": 1, "descripcion": "Puente"}], citas=[]),
    dict(com="YURAQ-05", horas=80, por="Norma Valverde", canal="Llamada o WhatsApp", entrada="audio",
         titulo="Campo de grass sintético y WiFi para el colegio",
         resumen=("El municipio del centro poblado pide un campo de grass sintético y un punto WiFi para el colegio. "
                  "Estiman US$ 250 mil. Sin plazo ni medidas."),
         categoria="Deporte y recreacion", monto_usd=250_000, ben=800, plazo=None, medida="Ninguna", tension=1,
         base="Expectativa de beneficios o desarrollo", actores=["Alcaldía"],
         soluciones=[{"id": "DEP-GRASS", "cantidad": 1, "descripcion": "Grass sintético"},
                     {"id": "CON-WIFI", "cantidad": 1, "descripcion": "WiFi para el colegio"}], citas=[]),
]

HISTORIA = [  # (titulo, solucion, cantidad, monto_usd, categoria, base, medida, tension)
    ("Campaña oftalmológica para adultos mayores", "SAL-CAMPANA", 1, 9_000, "Salud",
     "Expectativa de beneficios o desarrollo", "Ninguna", 2),
    ("Reparación del local comunal", "INF-LOCAL", 1, 35_000, "Infraestructura y vivienda",
     "Expectativa de beneficios o desarrollo", "Ninguna", 2),
    ("Riego tecnificado para 25 productores", "RIE-TECNIF", 12, 60_000, "Agua y saneamiento",
     "Impacto ambiental percibido", "Anuncio verbal", 3),
    ("Cupos de trabajo temporal en mantenimiento de vías", "EMP-EMPLEO", 15, 20_000,
     "Empleo y desarrollo economico", "Impacto social (empleo, tránsito, polvo)", "Anuncio verbal", 3),
    ("Útiles escolares para inicio de año", "EDU-ESCOLAR", 150, 22_000, "Educacion",
     "Expectativa de beneficios o desarrollo", "Ninguna", 2),
    ("Riego de la vía para controlar el polvo", "AMB-POLVO", 4, 45_000, "Medio ambiente",
     "Impacto social (empleo, tránsito, polvo)", "Anuncio verbal", 3),
    ("Contrato de alimentación con asociación de mujeres", "EMP-PROVEEDOR", 1, 120_000,
     "Empleo y desarrollo economico", "Expectativa de beneficios o desarrollo", "Ninguna", 2),
    ("Paneles solares para viviendas dispersas", "INF-SOLAR", 40, 48_000, "Infraestructura y vivienda",
     "Expectativa de beneficios o desarrollo", "Ninguna", 2),
    ("Becas de instituto técnico (segundo grupo)", "EDU-BECA-TEC", 8, 140_000, "Educacion",
     "Expectativa de beneficios o desarrollo", "Ninguna", 2),
    ("Mantenimiento de camino vecinal tras lluvias", "INF-CAMINO", 1, 70_000, "Infraestructura y vivienda",
     "Impacto social (empleo, tránsito, polvo)", "Anuncio verbal", 3),
    ("Punto WiFi en el local comunal", "CON-WIFI", 1, 30_000, "Conectividad",
     "Expectativa de beneficios o desarrollo", "Ninguna", 1),
    ("Mejoramiento genético de alpacas", "EMP-PRODUCTIVO", 60, 75_000, "Empleo y desarrollo economico",
     "Expectativa de beneficios o desarrollo", "Ninguna", 2),
]

PRECEDENTES = [  # (anio, mina, comunidad, categoria, solucion, descripcion, beneficiarios, monto_usd, resultado)
    (2023, "WAYRA", "C.C. Ccollpa Sumaq", "Educacion", "EDU-BECA-TEC", "Becas de instituto técnico para 20 jóvenes", 20, 360_000, "Cumplido"),
    (2024, "WAYRA", "C.C. Hatun Ayllu", "Educacion", "EDU-BECA-UNI", "Becas universitarias para 10 jóvenes (5 años)", 10, 400_000, "Cumplido"),
    (2025, "QORI", "Centro Poblado Villa Minera", "Educacion", "EDU-ESCOLAR", "Kits escolares y movilidad para 300 niños", 300, 54_000, "Cumplido"),
    (2024, "YURAQ", "C.C. Llaqta Sumaq", "Educacion", "EDU-COLEGIO", "Ampliación de aulas del colegio secundario", 260, 620_000, "Cumplido"),
    (2023, "WAYRA", "C.C. Wayra Pampa", "Agua y saneamiento", "AGU-MONITOREO", "Monitoreo participativo de agua trimestral (3 años)", 260, 300_000, "En ejecución"),
    (2024, "WAYRA", "Asociación de Regantes Mayupata", "Agua y saneamiento", "RIE-SISTEMA", "Reservorio de 20,000 m³ y canal revestido", 140, 560_000, "Cumplido"),
    (2025, "QORI", "C.C. Ichu Pampa", "Agua y saneamiento", "AGU-POTABLE", "Sistema de agua potable con cloración", 280, 610_000, "Incumplido"),
    (2025, "YURAQ", "C.C. Ankas Qocha", "Agua y saneamiento", "AGU-MONITOREO", "Monitoreo de puquiales con laboratorio acreditado", 340, 95_000, "Cumplido"),
    (2021, "WAYRA", "C.C. Hatun Ayllu", "Tierras y compensacion", "TIE-SERVIDUMBRE", "Servidumbre del tramo vial de 6 km por 5 años (2021-2026)", 410, 300_000, "Cumplido"),
    (2024, "WAYRA", "C.C. Ccollpa Sumaq", "Tierras y compensacion", "TIE-COMPRA", "Compra de 80 hectáreas para depósito de desmonte", 380, 900_000, "Cumplido"),
    (2023, "YURAQ", "C.C. Sach'a Pata", "Tierras y compensacion", "TIE-SERVIDUMBRE", "Alquiler de terreno comunal para campamento", 230, 210_000, "Cumplido"),
    (2025, "QORI", "Caserío Nueva Esperanza", "Empleo y desarrollo economico", "EMP-EMPLEO", "40 puestos en contratistas con capacitación", 40, 110_000, "Incumplido"),
    (2025, "YURAQ", "Centro Poblado Chaska", "Empleo y desarrollo economico", "EMP-CAPACITA", "Capacitación en maquinaria pesada para 30 jóvenes", 30, 60_000, "Cumplido"),
    (2024, "WAYRA", "Centro Poblado Inti Pampa", "Infraestructura y vivienda", "INF-PISTAS", "Pistas y veredas de la plaza (cofinanciado 50 %)", 950, 780_000, "Cumplido"),
    (2025, "YURAQ", "C.C. Sach'a Pata", "Infraestructura y vivienda", "INF-CAMINO", "Mejoramiento de 10 km de camino vecinal", 230, 650_000, "Cumplido"),
    (2023, "QORI", "Centro Poblado Villa Minera", "Infraestructura y vivienda", "INF-ELECTRIF", "Electrificación de 2 sectores", 400, 260_000, "Cumplido"),
    (2024, "QORI", "C.C. Santa Rosa de Qollpa", "Deporte y recreacion", "DEP-LOSA", "Losa deportiva con tribuna", 310, 250_000, "Cumplido"),
    (2025, "WAYRA", "C.C. Hatun Ayllu", "Deporte y recreacion", "DEP-COLISEO", "Coliseo techado (convenio con la municipalidad)", 410, 420_000, "Cumplido"),
    (2024, "YURAQ", "Centro Poblado Chaska", "Deporte y recreacion", "DEP-GRASS", "Campo de grass sintético del estadio", 800, 210_000, "Cumplido"),
    (2024, "QORI", "Caserío Los Alisos", "Salud", "SAL-CAMPANA", "Campañas médicas trimestrales", 120, 36_000, "Cumplido"),
    (2025, "WAYRA", "C.C. Yana Orqo", "Salud", "SAL-AMBULANCIA", "Ambulancia rural y convenio con la red de salud", 190, 230_000, "Cumplido"),
    (2025, "YURAQ", "C.C. Mayu Pata", "Conectividad", "CON-WIFI", "Punto WiFi satelital en el colegio", 150, 32_000, "Cumplido"),
    (2024, "QORI", "C.C. Santa Rosa de Qollpa", "Conectividad", "CON-ANTENA", "Antena 4G con operador (cofinanciada)", 310, 240_000, "Cumplido"),
    (2023, "WAYRA", "Centro Poblado Inti Pampa", "Medio ambiente", "AMB-POLVO", "Riego de vía de 5 km por un año", 950, 52_000, "Cumplido"),
]

COMPROMISOS = [  # (origen, mina, comunidad_id, descripcion, responsable, dias, estado, avance, monto_usd)
    ("ACU-2025-03", "QORI", "QORI-01", "Contratar a 40 pobladores en contratistas (acuerdo de marzo de 2025)", "Gerencia de Operaciones", -60, "Vencido", 38, 110_000),
    ("ACU-2025-07", "QORI", "QORI-04", "Sistema de agua potable y cloración (acuerdo 2025)", "Proyectos Sociales", -95, "Vencido", 65, 610_000),
    ("ACU-2021-02", "WAYRA", "WAYRA-04", "Contrato de servidumbre del tramo vial 2021-2026: renovación", "Gerencia Legal y de Propiedades", -38, "Vencido", 0, 0),
    ("ACU-2025-11", "YURAQ", "YURAQ-01", "Informe trimestral de monitoreo de puquiales (III trimestre)", "Medio Ambiente", -20, "Vencido", 60, 0),
    ("ACU-2024-09", "WAYRA", "WAYRA-07", "Revestimiento de 2 km de canal de riego", "Proyectos Sociales", 6, "En curso", 80, 180_000),
    ("ACU-2023-05", "WAYRA", "WAYRA-02", "Informe trimestral de monitoreo participativo de agua", "Medio Ambiente", 11, "Pendiente", 0, 0),
    ("ACU-2025-04", "YURAQ", "YURAQ-02", "Mantenimiento rutinario del camino vecinal", "Operaciones", 9, "En curso", 50, 40_000),
    ("ACU-2024-12", "WAYRA", "WAYRA-05", "Pistas y veredas, fase 2 (convenio con la municipalidad)", "Proyectos Sociales", 45, "En curso", 55, 390_000),
    ("ACU-2025-08", "QORI", "QORI-05", "Estudio de factibilidad del reasentamiento de Pampa Alta", "Gerencia de Proyectos", 30, "En curso", 30, 250_000),
    ("ACU-2025-10", "YURAQ", "YURAQ-05", "Capacitación en maquinaria pesada (segundo grupo)", "Recursos Humanos", 52, "En curso", 20, 60_000),
    ("ACU-2025-06", "WAYRA", "WAYRA-01", "Pago de becas técnicas, semestre 2026-II", "Relaciones Comunitarias", 14, "Pendiente", 0, 95_000),
]


def compatible() -> bool:
    """True si la empresa en uso tiene las comunidades del demo (la de demostracion o una copia editada)."""
    ids = set(db.comunidades()["id"])
    return {a["com"] for a in ABIERTAS} | {c[2] for c in COMPROMISOS} <= ids


def sembrar() -> None:
    cfg = load_config()
    t0 = db.ahora()
    rnd = random.Random(7)
    coms = db.comunidades().set_index("id")
    piloto = t0 - timedelta(days=95)
    db.guardar_ajuste("inicio_piloto", piloto.isoformat(sep=" "))

    for f in PRECEDENTES:
        db.ejecutar("INSERT INTO precedentes (anio, mina, comunidad, categoria, solucion_id, descripcion, beneficiarios,"
                    " monto_usd, resultado) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", f)
    for o, m, cid, desc, resp, dias, estado, av, monto in COMPROMISOS:
        db.ejecutar("INSERT INTO compromisos (origen, mina, comunidad_id, descripcion, responsable, vence, estado, "
                    "avance, monto_usd) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (o, m, cid, desc, resp, (t0 + timedelta(days=dias)).date().isoformat(), estado, av, monto))

    filas = []
    # --- Historia: peticiones decididas en los ultimos 6 meses (antes y despues del piloto)
    ids = list(coms.index)
    for k in range(36):
        tit, sol, cant, monto, categoria, base, medida, tension = HISTORIA[k % len(HISTORIA)]
        cid = ids[(k * 7) % len(ids)]
        c = coms.loc[cid]
        reg = t0 - timedelta(days=180 - k * 4.6 - rnd.uniform(0, 3), hours=rnd.uniform(0, 10))
        antes = reg < piloto
        ciclo = rnd.uniform(16, 45) if antes else rnd.uniform(0.15, 2.8)
        dec = reg + timedelta(days=ciclo)
        if dec > t0 - timedelta(hours=2):
            dec = t0 - timedelta(hours=rnd.uniform(2, 20))
        ocurrido = reg - timedelta(days=rnd.uniform(4, 15) if antes else rnd.uniform(0.05, 1.5))
        aprobado = monto if rnd.random() < 0.55 else round(monto * 0.85, -3)
        filas.append(dict(
            codigo="", mina=c["mina"], comunidad_id=cid, comunidad=c["nombre"],
            registrado_por=(rel := db.relacionistas(c["mina"]) or ["Relaciones Comunitarias"])[(k % 2) % len(rel)],
            canal=rnd.choice(
                ["Asamblea comunal", "Reunión con junta directiva", "Carta o memorial", "Llamada o WhatsApp"]),
            entrada="texto" if antes else rnd.choice(["audio", "audio", "texto", "foto"]), ocurrido=ocurrido,
            registrado=reg, procesado=reg + timedelta(seconds=rnd.uniform(15, 60)) if not antes else None,
            segundos_proceso=None if antes else round(rnd.uniform(15, 60), 1), titulo=tit,
            resumen=f"{tit}. Registro histórico de demostración.", texto="", segmentos=[], citas=[], archivo=None,
            categoria=categoria, soluciones=[{"id": sol, "cantidad": cant, "descripcion": tit}],
            monto_pedido_usd=monto, beneficiarios=None, plazo=(reg + timedelta(days=25)).date().isoformat(),
            medida=medida, tension=tension, base=base, externos=rnd.choice([0, 0, 1]), actores=[],
            extractor="manual" if antes else "IA (DeepSeek)", costo_ia_usd=0.0 if antes else 0.0006, faltantes=[],
            estado="Cerrada" if reg < t0 - timedelta(days=60) else "En ejecución",
            opcion=rnd.choice(["A", "B", "B", "C"]), monto_aprobado_usd=aprobado, techo_usd=None,
            decidido_por="Gerente de Asuntos Corporativos" if monto > 50_000 else "Superintendente de Relaciones Comunitarias",
            decidido=dec, comunicado=dec + timedelta(hours=rnd.uniform(2, 24)), nota="Histórico de demostración."))

    # --- Abiertas hoy
    for a in ABIERTAS:
        c = coms.loc[a["com"]]
        reg = t0 - timedelta(hours=a["horas"])
        tr = _transcripcion(a["archivo"]) if a.get("archivo") else {}
        monto = a.get("monto_usd")
        if monto is None and a.get("monto_pen"):
            monto = _usd(a["monto_pen"])
        texto = tr.get("texto") or a["resumen"]
        segs = tr.get("segmentos") or []
        proceso = tr.get("segundos_proceso", 0) + 4.0 if tr else round(rnd.uniform(8, 25), 1)
        filas.append(dict(
            codigo="", mina=c["mina"], comunidad_id=a["com"], comunidad=c["nombre"], registrado_por=a["por"],
            canal=a["canal"], entrada=a["entrada"], ocurrido=reg - timedelta(minutes=rnd.randint(20, 240)),
            registrado=reg, procesado=reg + timedelta(seconds=proceso), segundos_proceso=proceso,
            titulo=a["titulo"], resumen=a["resumen"], texto=texto, segmentos=segs, citas=a.get("citas", []),
            archivo=a.get("archivo"), categoria=a["categoria"], soluciones=a["soluciones"], monto_pedido_usd=monto,
            beneficiarios=a.get("ben"), plazo=(reg + timedelta(days=a["plazo"])).date().isoformat()
            if a.get("plazo") else None, medida=a["medida"], tension=a["tension"], base=a["base"],
            externos=len(a.get("actores", [])), actores=a.get("actores", []),
            extractor="IA (DeepSeek)", costo_ia_usd=0.0006, faltantes=[] if monto else ["Monto estimado"],
            estado=a.get("estado", "Pendiente de decisión"), opcion=None, monto_aprobado_usd=None, techo_usd=None,
            decidido_por=None, decidido=None, comunicado=None, nota=a.get("nota", "")))

    filas.sort(key=lambda f: f["registrado"])
    for i, f in enumerate(filas, start=1):
        f["codigo"] = f"PET-{t0:%y}-{i:03d}"
        db.insertar_peticion(f)
        db.evento(f["codigo"], f["registrado_por"], "Registro en terreno",
                  f"{f['comunidad']} · {f['canal']} · entrada: {f['entrada']}", ts=f["registrado"])
        if f["procesado"] is not None:
            db.evento(f["codigo"], "Chasqui", "Procesamiento automático",
                      "Transcripción, extracción, costo, riesgo y ruta", ts=f["procesado"])
            db.evento(f["codigo"], "Chasqui", "Ficha enviada", "Bandeja del nivel que decide",
                      ts=f["procesado"] + timedelta(seconds=2))
        else:
            db.evento(f["codigo"], "Relaciones Comunitarias", "Informe escrito", "Proceso manual previo al piloto",
                      ts=f["registrado"] + timedelta(days=4))
        if f["decidido"] is not None:
            db.evento(f["codigo"], f["decidido_por"], f"Decisión: opción {f['opcion']}",
                      f"US$ {f['monto_aprobado_usd']:,.0f}", ts=f["decidido"])
        if f["estado"] == "Información solicitada":
            db.evento(f["codigo"], "Gerente de Asuntos Corporativos", "Información solicitada", f["nota"],
                      ts=f["registrado"] + timedelta(hours=20))
    _ = cfg
