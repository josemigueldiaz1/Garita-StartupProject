"""
Extraccion por reglas: el respaldo cuando no hay IA (sin clave, sin saldo o sin red).

Mejora el extractor de PUENTE en cuatro puntos:

1. **Comunidad por parecido, no por igualdad exacta.** Whisper escribe "Yacta Sumaq"
   cuando dijeron "Llaqta Sumaq"; rapidfuzz (sesion 13, seudonimizacion) la reconoce igual.
2. **Numeros escritos en palabras** ("siete millones y medio de soles", "doce jovenes").
3. **Lo pedido se liga al catalogo** con sus palabras clave, para costearlo al instante.
4. **Devuelve el mismo esquema que el LLM** (PeticionExtraida): el resto del motor no
   sabe ni le importa quien extrajo.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

import pandas as pd

from . import catalogo as cat
from .esquemas import PeticionExtraida, Pedido
from .texto import normalizar

UNIDADES_ES = {"cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
               "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
               "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
               "veintiun": 21, "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
               "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
               "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
               "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300,
               "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500,
               "quinientas": 500, "seiscientos": 600, "seiscientas": 600, "setecientos": 700, "setecientas": 700,
               "ochocientos": 800, "ochocientas": 800, "novecientos": 900, "novecientas": 900}
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
DIAS_SEMANA = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
EXTERNOS = [(r"frente de defensa", "Frente de Defensa"), (r"\balcalde", "Alcaldía"),
            (r"teniente gobernador|\bgobernador|prefect", "Autoridad política"), (r"congresista", "Congresista"),
            (r"\bong\b|organizacion no gubernamental", "ONG"), (r"\bradio\b|prensa|periodist|medios", "Medios"),
            (r"defensoria", "Defensoría del Pueblo"), (r"sindicato", "Sindicato"),
            (r"rondas? campesinas?|ronderos", "Rondas campesinas")]
PREFIJOS = r"^(c\.?\s?c\.?|comunidad campesina|centro poblado|anexo|caserio|asociacion de regantes)\s+"


def palabras_a_numeros(t: str) -> str:
    """'siete millones y medio' -> '7.5 millones'; 'doscientos sesenta' -> '260'."""
    tokens = t.split()
    out, i = [], 0
    while i < len(tokens):
        articulo = tokens[i] in ("un", "una", "uno") and (i + 1 >= len(tokens) or tokens[i + 1] not in ("mil",))
        if tokens[i] in UNIDADES_ES and not articulo:
            total, actual, j = 0, 0, i
            while j < len(tokens) and (tokens[j] in UNIDADES_ES or tokens[j] in ("y", "mil")):
                w = tokens[j]
                if w == "y":
                    if j + 1 < len(tokens) and tokens[j + 1] in UNIDADES_ES and UNIDADES_ES[tokens[j + 1]] < 10:
                        j += 1
                        continue
                    break
                if w == "mil":
                    total += max(actual, 1) * 1000
                    actual = 0
                else:
                    actual += UNIDADES_ES[w]
                j += 1
            n = total + actual
            if j == i:
                out.append(tokens[i])
                i += 1
                continue
            # "y medio" despues de millones: 7 millones y medio
            out.append(str(n))
            i = j
        else:
            out.append(tokens[i])
            i += 1
    t = " ".join(out)
    t = re.sub(r"\bun\s+millon\b", "1 millon", t)
    t = re.sub(r"(\d+)\s+(millones|millon)\s+y\s+medio", lambda m: f"{int(m.group(1)) + 0.5} millones", t)
    t = re.sub(r"(\d+)\s+mil\s+y\s+medio", lambda m: f"{int(m.group(1)) * 1000 + 500}", t)
    return t


def _num(s: str) -> float | None:
    s = s.strip(".,")
    if "." in s and "," in s:
        # "4,500.000" (OCR o dictado): si el ultimo grupo tiene 3 digitos, todo son miles.
        if len(re.split(r"[.,]", s)[-1]) == 3:
            s = re.sub(r"[.,]", "", s)
        else:
            dec = "." if s.rfind(".") > s.rfind(",") else ","
            s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        partes = s.split(sep)
        if len(partes) > 2 or (len(partes) == 2 and len(partes[1]) == 3):
            s = s.replace(sep, "")
        else:
            s = s.replace(sep, ".")
    try:
        return float(s)
    except ValueError:
        return None


def fonetica(s: str) -> str:
    """
    Escritura simplificada para nombres quechuas: Whisper oye "Llaqta" y escribe "Yacta";
    oye "Ccollpa" y escribe "Collpa". Llevando ambos a la misma forma (ll->y, q/cc/c->k,
    w->u, sin h) el parecido sube de 75 a 100.
    """
    s = normalizar(s).replace("'", "")
    for a, b in (("ll", "y"), ("qu", "k"), ("cc", "k"), ("q", "k"), ("ch", "x"), ("c", "k"), ("w", "u"),
                 ("v", "b"), ("z", "s"), ("h", "")):
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)


def identificar_comunidad(texto: str, candidatas: pd.DataFrame, umbral: int = 82) -> tuple[str | None, int]:
    """La comunidad que mas se parece a algo dicho en el texto (rapidfuzz + fonetica)."""
    from rapidfuzz import fuzz

    t = fonetica(texto)
    puntajes = []
    for _, c in candidatas.iterrows():
        clave = fonetica(re.sub(PREFIJOS, "", normalizar(c["nombre"])))
        p = fuzz.partial_ratio(clave, t) if len(clave) >= 5 else (100 if clave in t else 0)
        puntajes.append((p, c["id"]))
    if not puntajes:
        return None, 0
    puntajes.sort(reverse=True)
    mejor_p, mejor = puntajes[0]
    segundo = puntajes[1][0] if len(puntajes) > 1 else 0
    # Gana si se parece mucho, o si se parece bastante y claramente mas que la segunda.
    # (Con 72 "Yacta Sumaq" calzaba con "Ccollpa Sumaq" cuando Llaqta no estaba en la lista.)
    if mejor_p >= umbral or (mejor_p >= 78 and mejor_p - segundo >= 10):
        return mejor, int(mejor_p)
    return None, int(mejor_p)


def identificar_relacionista(texto: str, nombres: list[str]) -> str | None:
    """
    El relacionista que se presenta en la nota de voz ("habla Edwin Ccahua..."). Whisper escribio
    "Arwen Kawa": por eso se compara en fonetica y basta con que el apellido calce como palabra completa.
    """
    from rapidfuzz import fuzz

    t = fonetica(texto)
    palabras = set(re.findall(r"\w+", t))
    mejor, puntaje = None, 0
    for n in nombres:
        partes = fonetica(n).split()
        p = fuzz.partial_ratio(" ".join(partes), t)
        if any(len(a) >= 4 and a in palabras for a in partes[1:]):
            p = max(p, 95)
        if p > puntaje:
            mejor, puntaje = n, p
    return mejor if puntaje >= 88 else None


def _monto(t: str) -> tuple[float | None, str | None]:
    montos = []
    patron = (r"(us\$|usd|\$|s/\.?)?\s*(\d[\d.,]*)\s*(millones|millon|mil\b)?\s*(?:de\s+)?"
              r"(dolares|usd|soles|nuevos soles)?")
    for m in re.finditer(patron, t):
        pre, num, mult, post = m.groups()
        if not (pre or post):
            continue
        v = _num(num)
        if v is None:
            continue
        if mult:
            v *= 1_000_000 if mult.startswith("millon") else 1_000
        moneda = "PEN" if (pre and pre.startswith("s/")) or (post and "soles" in post) else "USD"
        montos.append((v, moneda))
    if not montos:
        return None, None
    v, moneda = max(montos, key=lambda x: x[0])
    return v, moneda


def _plazo_dias(t: str, hoy: date) -> int | None:
    m = re.search(r"(?:plazo de|en|dentro de)\s+(\d{1,3})\s+dias", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:plazo de|en|dentro de)\s+(\d)\s+semanas?", t)
    if m:
        return 7 * int(m.group(1))
    m = re.search(r"(?:hasta|antes de|para) (?:el )?(\d{1,2}) de (" + "|".join(MESES) + ")", t)
    if m:
        try:
            d = date(hoy.year, MESES[m.group(2)], int(m.group(1)))
            if d < hoy:
                d = date(hoy.year + 1, d.month, d.day)
            return (d - hoy).days
        except ValueError:
            pass
    m = re.search(r"\b(?:el|este|hasta el)\s+(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b", t)
    if m and re.search(r"bloque|paro|marcha|toma|cerra|medida", t):
        dias = (DIAS_SEMANA[m.group(1)] - hoy.weekday()) % 7
        return dias or 7
    if "fin de mes" in t:
        siguiente = date(hoy.year + (hoy.month == 12), hoy.month % 12 + 1, 1)
        return (siguiente - timedelta(days=1) - hoy).days
    if "fin de ano" in t:
        return (date(hoy.year, 12, 31) - hoy).days
    return None


def _oraciones(texto: str) -> list[str]:
    return [o.strip() for o in re.split(r"(?<=[.!?])\s+", texto.strip()) if o.strip()]


# Palabras con que una comunidad anuncia una medida de fuerza (sin ellas, un plazo no es un ultimatum)
PATRON_MEDIDA = (r"bloque|\bparo\b|\btoma\b|tomar (el|la|los|las) |marcha|paraliz|huelga|moviliz|protest|planton|"
                 r"medidas? de fuerza|levantamiento|(cerra|cierr)\w* (la|el|los|las) (via|carretera|acceso|paso|"
                 r"camino|garita|puerta)|tomar medidas|impedir el paso|no dejar pasar")


def nombra_medida(texto: str) -> bool:
    """¿El texto anuncia alguna medida de fuerza?"""
    return bool(re.search(PATRON_MEDIDA, normalizar(texto)))


def extraer(texto: str, candidatas: pd.DataFrame, hoy: date | None = None) -> tuple[PeticionExtraida, str | None]:
    """Nota de campo -> PeticionExtraida por reglas. Devuelve tambien el id de la comunidad."""
    hoy = hoy or date.today()
    t = palabras_a_numeros(normalizar(texto))
    com_id, _ = identificar_comunidad(texto, candidatas)
    familias = None
    if com_id:
        familias = int(candidatas.loc[candidatas["id"] == com_id, "familias"].iloc[0])

    monto, moneda = _monto(t)
    bens = [(int(_num(m.group(1)) or 0), m.group(2)) for m in re.finditer(
        r"(\d[\d.,]*)\s+(?:[a-z]+\s+)?(familias|jovenes|comuneros|pobladores|alumnos|ninos|estudiantes|"
        r"personas|beneficiarios|hogares|viviendas|productores|socios)", t)]
    plazo = _plazo_dias(t, hoy)

    if re.search(PATRON_MEDIDA, t):
        if re.search(r"ya bloquearon|estan bloqueando|desde hoy|bloqueada|en curso", t):
            medida = "Medida en curso"
        elif plazo is not None or re.search(r"ultimatum|si no|de lo contrario|caso contrario", t):
            medida = "Ultimátum con fecha" if plazo is not None else "Anuncio verbal"
        else:
            medida = "Anuncio verbal"
    else:
        medida = "Ninguna"
    tension = 2 + len(re.findall(r"molest|indign|enoj|furios|amenaz|violen|muy tens|tension alta|exig|radical|"
                                 r"preocupad|olvidad", t))
    if medida in ("Ultimátum con fecha", "Medida en curso"):
        tension += 1
    tension = int(max(1, min(5, tension)))

    if re.search(r"incumpl|no (se )?cumpli|no han cumplido|solo se contrat|ya no creemos en las actas", t):
        base = "Incumplimiento de un acuerdo previo"
    elif re.search(r"servidumbre|territorio|terreno|tierras|hectareas", t):
        base = "Derecho territorial o servidumbre"
    elif re.search(r"contamin|turbi|caudal|relave|manantial|polvo|bofedal|ganado muert", t):
        base = "Impacto ambiental percibido"
    elif re.search(r"empleo|trabajo|transito|ruido|contratar", t):
        base = "Impacto social (empleo, tránsito, polvo)"
    else:
        base = "Expectativa de beneficios o desarrollo"
    externos = [nombre for patron, nombre in EXTERNOS if re.search(patron, t)]

    pedidos = []
    for i, (sid, puntaje) in enumerate(cat.sugerir(texto, k=3)):
        # La primera solucion entra siempre; las demas, solo con mas de una palabra clave a favor
        # ("terminaron el colegio" no es un pedido de aulas).
        if puntaje < 1 or (i > 0 and puntaje < 1.5):
            continue
        s = cat.solucion(sid)
        cantidad = None
        if s.unidad == "persona":
            jov = [n for n, w in bens if w in ("jovenes", "estudiantes", "alumnos", "ninos", "comuneros",
                                                 "pobladores", "personas")]
            cantidad = float(max(jov)) if jov else None
        elif s.unidad == "km":
            km = re.search(r"(\d+)\s*(?:km|kilometros)", t)
            cantidad = float(km.group(1)) if km else None
        pedidos.append(Pedido(solucion_id=sid, descripcion=s.nombre, cantidad=cantidad))

    if base == "Incumplimiento de un acuerdo previo":
        categoria = "Cumplimiento de acuerdos"
    elif pedidos:
        categoria = cat.solucion(pedidos[0].solucion_id).categoria
    else:
        categoria = "Otro"

    oraciones = _oraciones(texto)
    asunto = re.search(r"(?im)asunto\s*:\s*(.+(?:\n[a-záéíóúñ].+)?)", texto)
    if asunto:  # memoriales y cartas: el asunto ya es el titulo
        oraciones = [" ".join(asunto.group(1).split())] + oraciones
    pide = [o for o in oraciones if re.search(r"\b(piden|pide|exigen|exige|solicitan|solicita|queremos|reclaman|"
                                              r"necesitamos)\b", normalizar(o))]
    if asunto:
        titulo = oraciones[0]
    else:
        titulo = pide[0] if pide else (oraciones[1] if len(oraciones) > 1 else (oraciones[0] if oraciones else ""))
    titulo = re.sub(r"^.{0,80}?\b(piden|pide|exigen|exige|solicitan|solicita|solicitamos|queremos|reclaman|"
                    r"necesitamos)\s*", "", titulo, flags=re.I)
    # Se corta en el monto (los montos van aparte), no en cualquier numero ("260 familias" se queda).
    titulo = re.sub(r",?\s*(?:mas o menos|más o menos|unos|por|de)?\s*((US\$|S/|\$)\s*[\d.,]+|[\d.,]+\s*(millones|mil)?"
                    r"\s*(de\s+)?(soles|dólares|dolares)).*$", "", titulo, flags=re.I).strip(" .,:;")
    titulo = re.sub(r"\s+(y|e|para|de|del|las|los|la|el)$", "", titulo)
    if len(titulo) < 12 and pedidos:
        titulo = " y ".join(p.descripcion.lower() for p in pedidos[:2])
    if len(titulo) > 105:
        titulo = titulo[:105].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    titulo = titulo[:1].upper() + titulo[1:]

    citas = re.findall(r"[\"“]([^\"”]{15,200})[\"”]", texto)
    for o in oraciones:
        no = normalizar(o)
        if re.search(r"lo cito|me dijeron|dijo|nos dijeron", no) and len(citas) < 3:
            frag = re.split(r"(?i)lo cito:?|me dijeron:?|nos dijeron:?|dijo:?", o)[-1].strip(" :,.")
            if len(frag) > 15:
                citas.append(frag)
    faltantes = [n for n, v in (("Monto estimado", monto), ("Plazo de la comunidad", plazo),
                                ("Número de beneficiarios", bens or familias)) if not v]
    benef = None
    if bens:
        fam = [n for n, w in bens if w in ("familias", "hogares", "viviendas")]
        benef = max(fam) if fam else max(n for n, _ in bens)
    resumen_partes = [f"Piden: {', '.join(p.descripcion.lower() for p in pedidos) or titulo.lower()}."]
    if monto:
        resumen_partes.append(f"Monto que mencionan: {'S/' if moneda == 'PEN' else 'US$'} {monto:,.0f}.")
    if plazo is not None:
        resumen_partes.append(f"Plazo: {plazo} días.")
    if medida != "Ninguna":
        resumen_partes.append(f"Medida anunciada: {medida.lower()}.")
    return PeticionExtraida(
        comunidad=None, titulo=titulo or "Petición sin título", resumen=" ".join(resumen_partes),
        categoria=categoria, pedidos=pedidos, monto_pedido=monto, moneda=moneda, beneficiarios=benef,
        plazo_dias=plazo, medida=medida, tension=tension, base=base, actores_externos=externos,
        citas=citas[:3], faltantes=faltantes, confianza="media" if pedidos and com_id else "baja"), com_id
