"""
Nota de campo -> peticion estructurada (paso 2 del flujo: "el software la procesa solo").

Con clave de DeepSeek: el LLM lee la nota y devuelve el JSON de esquemas.py, eligiendo
la comunidad de una lista cerrada y la solucion de una lista cerrada (el catalogo). Sin
clave, sin saldo o si la API falla: reglas.py. En los dos casos el resultado tiene la
misma forma, y la comunidad siempre se confirma con un parecido de nombres.
"""

from __future__ import annotations

import time
from datetime import date

import pandas as pd

from . import catalogo as cat
from . import reglas
from .esquemas import PeticionExtraida

# ===== HERRAMIENTA 08 · LLMs con salidas estructuradas =====
# --- 08.4 Prompt: listas cerradas de comunidades y soluciones, y reglas de lectura
SISTEMA = """Eres analista de relaciones comunitarias de una empresa minera en el Perú.
Lees la transcripción de una nota de voz o el texto de un memorial que registró el personal de campo
y devuelves SOLO un JSON con estas claves:

comunidad (string: copia EXACTA de un nombre de la lista de comunidades, o null),
titulo (qué piden, máximo 100 caracteres, sin montos),
resumen (2 o 3 oraciones simples para un gerente que no estuvo en la reunión),
categoria (una de: Educacion, Salud, Agua y saneamiento, Infraestructura y vivienda, Deporte y recreacion,
           Conectividad, Empleo y desarrollo economico, Medio ambiente, Tierras y compensacion,
           Cumplimiento de acuerdos, Otro),
pedidos (lista de {solucion_id: ID EXACTO del catálogo o null, descripcion, cantidad}),
monto_pedido (número o null), moneda ("PEN" o "USD" o null),
beneficiarios (entero o null), plazo_dias (días desde hoy hasta el plazo que dio la comunidad, o null),
medida ("Ninguna", "Anuncio verbal", "Ultimátum con fecha" o "Medida en curso"),
tension (1 a 5), base (una de: "Incumplimiento de un acuerdo previo", "Derecho territorial o servidumbre",
"Impacto ambiental percibido", "Impacto social (empleo, tránsito, polvo)", "Expectativa de beneficios o desarrollo"),
actores_externos (lista), citas (frases TEXTUALES de la comunidad, máximo 3), faltantes (datos que faltan
para decidir), confianza ("alta", "media" o "baja").

Reglas:
- No inventes. Si un dato no está en el texto, usa null o lista vacía.
- La cantidad va en la unidad del catálogo: becas = personas, baños = familias, camino = obra, servidumbre =
  hectáreas por año (si piden 5 años sobre 40 ha, cantidad = 200).
- "Ultimátum con fecha" solo si anuncian una medida (paro, bloqueo, marcha, toma) con un plazo.
- Los montos escritos en palabras se pasan a número: "siete millones y medio de soles" = 7500000, PEN.
- El texto viene de una transcripción automática: los nombres propios pueden estar mal escritos; elige
  la comunidad de la lista que más se parezca."""

USUARIO = """Hoy es {hoy}. Unidad minera seleccionada por el relacionista: {mina} (la comunidad puede ser de otra).

Comunidades posibles:
{comunidades}

Catálogo de soluciones (ID | nombre | unidad):
{catalogo}

Texto registrado en terreno (canal: {canal}):
\"\"\"{texto}\"\"\""""


# --- 08.5 Reconciliacion: el LLM entiende, Python calcula
def reconciliar(obj: PeticionExtraida, texto: str, candidatas: pd.DataFrame, hoy: date) -> list[str]:
    """
    Corrige lo que el LLM hace peor que unas reglas deterministas (ver eval/evaluar.py):

    - **Fechas.** "Plazo: fin de mes" el 21 de noviembre son 9 dias; el LLM dijo 40. Si las
      reglas encuentran una expresion de plazo, el numero de dias lo calcula Python.
    - **Amenazas.** Un plazo sin ninguna medida anunciada (paro, bloqueo, marcha, toma...) no
      es un ultimatum. Si el texto no nombra ninguna medida, la medida es "Ninguna".
    - **Consistencia.** "Ultimatum con fecha" sin plazo pasa a "Anuncio verbal".

    Devuelve la lista de ajustes hechos, para mostrarlos en la app.
    """
    ajustes = []
    r, _ = reglas.extraer(texto, candidatas, hoy)
    if r.plazo_dias is not None and r.plazo_dias != obj.plazo_dias:
        ajustes.append(f"plazo recalculado por Python: {r.plazo_dias} días (la IA dijo "
                       f"{obj.plazo_dias if obj.plazo_dias is not None else 'nada'})")
        obj.plazo_dias = r.plazo_dias
    if obj.medida != "Ninguna" and not reglas.nombra_medida(texto):
        ajustes.append(f"medida «{obj.medida}» descartada: el texto no anuncia paro, bloqueo, marcha ni toma")
        obj.medida = "Ninguna"
    if obj.medida == "Ultimátum con fecha" and obj.plazo_dias is None:
        ajustes.append("ultimátum sin plazo: pasa a anuncio verbal")
        obj.medida = "Anuncio verbal"
    return ajustes


def extraer(texto: str, candidatas: pd.DataFrame, mina_nombre: str, canal: str = "",
            hoy: date | None = None, usar_ia: bool = True,
            reconciliar_ia: bool = True) -> tuple[PeticionExtraida, str | None, dict]:
    """
    Devuelve (peticion, comunidad_id, meta). meta dice quien extrajo, en cuanto tiempo, a que costo y
    que corrigio Python sobre lo que dijo la IA.
    """
    hoy = hoy or date.today()
    t0 = time.perf_counter()
    meta = {"extractor": "reglas", "costo_usd": 0.0, "aviso": ""}
    if usar_ia:
        try:
            from .llm import ClienteLLM

            cli = ClienteLLM()
            ok, motivo = cli.disponible()
            if ok:
                usuario = USUARIO.format(hoy=hoy.isoformat(), mina=mina_nombre, canal=canal or "no indicado",
                                         comunidades="\n".join(f"- {n}" for n in candidatas["nombre"]),
                                         catalogo=cat.lista_para_llm(), texto=texto[:12000])
                obj, uso = cli.estructurado(SISTEMA, usuario, PeticionExtraida, "extraer_peticion")
                com_id = None
                if obj.comunidad:
                    fila = candidatas[candidatas["nombre"] == obj.comunidad]
                    com_id = fila.iloc[0]["id"] if not fila.empty else reglas.identificar_comunidad(
                        obj.comunidad, candidatas, umbral=70)[0]
                if not com_id:
                    com_id = reglas.identificar_comunidad(texto, candidatas)[0]
                # El LLM a veces devuelve un ID que no existe: se descarta, no se inventa.
                obj.pedidos = [p for p in obj.pedidos if not p.solucion_id or p.solucion_id in cat.catalogo()]
                ajustes = reconciliar(obj, texto, candidatas, hoy) if reconciliar_ia else []
                meta = {"extractor": "IA (DeepSeek) + Python" if reconciliar_ia else "IA (DeepSeek)",
                        "costo_usd": uso["costo_usd"], "tokens": uso["tokens_entrada"] + uso["tokens_salida"],
                        "aviso": "", "ajustes": ajustes}
                meta["segundos"] = round(time.perf_counter() - t0, 1)
                return obj, com_id, meta
            meta["aviso"] = motivo
        except Exception as e:  # noqa: BLE001 - cualquier falla de la IA cae a reglas
            meta["aviso"] = f"La IA no respondió ({str(e)[:90]}). Se usaron reglas."
    obj, com_id = reglas.extraer(texto, candidatas, hoy)
    meta["segundos"] = round(time.perf_counter() - t0, 2)
    return obj, com_id, meta
