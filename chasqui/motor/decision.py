"""
De la peticion a la decision: costo real, referencia justa, opciones, mandato y ruta.

**La regla de fondo: el riesgo ordena la fila; el merito y el costo real deciden que se
ofrece.** Si la recomendacion dependiera del riesgo de paro, el sistema le ensenaria a
las comunidades que hay que amenazar para ser atendidas (y castigaria a las que piden
con calma). Por eso:

- El **riesgo** (riesgo.py) decide la PRIORIDAD (orden de "Decidir hoy") y el PLAZO para
  decidir (12 h si es critico, 4 dias si es bajo).
- El **costo real** de la solucion (catalogo, con obras reales del OECE) y los
  **precedentes** deciden QUE se ofrece y hasta cuanto.
- El **monto** decide QUIEN decide (matriz de delegacion).

Lo que cambia frente a PUENTE: PUENTE comparaba lo pedido solo con acuerdos anteriores y
recomendaba la opcion de mayor valor neto (perdida evitada - costo). Chasqui agrega el
ancla del costo real y deja el valor neto como dato de respaldo, no como criterio.

Opciones:
A. Aceptar lo pedido, tal cual.
B. Ejecutar la solucion del catalogo (en especie), con su operacion y mantenimiento.
C. Contrapropuesta con mandato: abrir, objetivo y techo que el negociador puede cerrar.
D. Mesa de dialogo y pedido de informacion (cuando falta lo minimo para decidir).
E. No responder (la referencia: lo que cuesta no decidir).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import pandas as pd

from . import catalogo as cat
from . import db
from .config import load_config
from .riesgo import BASES_FUERTES, Riesgo, evaluar
from .texto import normalizar, redondear, usd


@dataclass
class Opcion:
    letra: str
    nombre: str
    detalle: str
    costo: float
    reduce: float              # parte del riesgo de paro que elimina (supuesto)
    evitada: float = 0.0       # perdida esperada evitada (US$)
    contagio: float = 0.0      # costo de que otras comunidades lo tomen como referencia
    neto: float = 0.0
    equidad: str = ""


@dataclass
class Analisis:
    riesgo: Riesgo
    costo_dia: float
    soluciones: list[dict]
    costo_catalogo: float | None
    monto_pedido: float | None
    precedentes: pd.DataFrame
    referencia_precedentes: float | None
    referencia: float | None
    ancla: str
    banda_alta: float | None
    opciones: list[Opcion]
    recomendada: Opcion
    por_que: str
    mandato: dict
    nivel: int
    rol: str
    en_terreno: bool
    via_rapida: bool
    sla_h: float
    vence: datetime
    horas_restantes: float
    escalamientos: int
    oxi: bool
    supera_fondo: bool
    notas: list[str] = field(default_factory=list)


def _equidad(ratio: float | None) -> str:
    if ratio is None:
        return "Sin referencia comparable"
    if ratio < 0.7:
        return "Bajo la referencia: la solución quedaría desfinanciada"
    if ratio <= 1.3:
        return "Consistente con la referencia"
    if ratio <= 2.0:
        return "Sobre la referencia: requiere justificación"
    return "Fuera de rango: riesgo de contagio a otras comunidades"


def soluciones_costeadas(p: dict, familias: int) -> list[dict]:
    out = []
    for s in p.get("soluciones") or []:
        if not s.get("id") or s["id"] not in cat.catalogo():
            continue
        sol = cat.solucion(s["id"])
        cantidad = float(s.get("cantidad") or cat.cantidad_para(s["id"], familias, p.get("beneficiarios"),
                                                                 p.get("monto_pedido_usd")))
        c = cat.costo(s["id"], cantidad)
        out.append({"id": s["id"], "nombre": sol.nombre, "icono": sol.icono, "categoria": sol.categoria,
                    "cantidad": cantidad, "unidad": cat.UNIDADES.get(sol.unidad, sol.unidad),
                    "detalle": s.get("descripcion", ""), "costo": c, "oxi": sol.oxi,
                    "plazo_meses": sol.plazo_meses, "ejecutor": sol.ejecutor,
                    "beneficiarios": cat.beneficiarios(s["id"], cantidad, familias)})
    return out


def precedentes_similares(p: dict, solucion_ids: list[str], k: int = 4) -> pd.DataFrame:
    prec = db.precedentes()
    if prec.empty:
        return prec
    cats = {cat.solucion(i).categoria for i in solucion_ids if i in cat.catalogo()}
    palabras = {w for w in normalizar(f"{p.get('titulo', '')} {p.get('resumen', '')}").split() if len(w) > 4}
    prec = prec.copy()
    prec["sim"] = (prec["solucion_id"].isin(solucion_ids) * 1.0 + prec["categoria"].isin(cats) * 0.5
                   + prec["descripcion"].map(lambda d: len(palabras & set(normalizar(d).split())) * 0.1)
                   + (prec["comunidad"] == p.get("comunidad")) * 0.3)
    prec["usd_por_beneficiario"] = prec["monto_usd"] / prec["beneficiarios"].clip(lower=1)
    return prec[prec["sim"] >= 0.5].sort_values("sim", ascending=False).head(k)


def niveles() -> list[dict]:
    """Matriz de delegacion de la empresa: nivel 1, 2, ... con su cargo y su tope (el ultimo, sin tope)."""
    return [{"nivel": i, "rol": n["rol"], "max_usd": n.get("max_usd")}
            for i, n in enumerate(db.empresa()["aprobacion"]["niveles"], start=1)]


def tope_terreno() -> float:
    return float(db.empresa()["aprobacion"]["tope_terreno_usd"])


def quien_decide(monto: float) -> tuple[int, str]:
    ns = niveles()
    for n in ns:
        if n["max_usd"] is None or monto <= n["max_usd"]:
            return n["nivel"], n["rol"]
    return ns[-1]["nivel"], ns[-1]["rol"]


def rol_de(nivel: int) -> str:
    ns = niveles()
    return next((n["rol"] for n in ns if n["nivel"] == nivel), ns[-1]["rol"])


def fondo_disponible(mina_id: str) -> float:
    """Fondo social anual de la unidad menos lo aprobado en los ultimos 12 meses."""
    m = db.mina(mina_id)
    df = db.peticiones("WHERE mina = ? AND monto_aprobado_usd IS NOT NULL", (mina_id,))
    if not df.empty:
        df = df[df["decidido"] >= pd.Timestamp(db.ahora() - timedelta(days=365))]
    return float(m["fondo_social_anual_usd"]) - float(df["monto_aprobado_usd"].sum() if not df.empty else 0)


def _recomendar(ops: dict[str, Opcion], p: dict, r: Riesgo, costo_cat: float | None, ref_prec: float | None,
                pedido: float | None) -> tuple[Opcion, str]:
    """Regla explicable: el merito y el costo real deciden; el valor neto solo respalda."""
    alto = r.nivel in ("Crítico", "Alto")
    if p.get("base") == "Incumplimiento de un acuerdo previo":
        o = ops.get("B") if "B" in ops and (not pedido or ops["B"].costo <= pedido) else ops.get("A") or ops.get("B")
        if o:
            return o, ("Es un compromiso que la empresa ya firmó y no cumplió: se cumple, sin renegociarlo. "
                       "Los incumplimientos son el detonante más común de nuevos paros.")
    if costo_cat:
        ratio = (pedido / costo_cat) if pedido else None
        if ratio is None:
            return ops["B"], "No dieron un monto: se ofrece la solución del catálogo a su costo real."
        if ratio < 0.7:
            return ops["B"], (f"Lo pedido ({usd(pedido)}) no alcanza para el costo real ({usd(costo_cat)}): "
                              "si se acepta el monto, la obra quedaría a medias. Se ofrece la solución completa.")
        if ratio <= 1.3:
            return ops["A"], (f"Lo pedido es consistente con el costo real de la solución "
                              f"({ratio:.1f} veces el catálogo): se acepta.")
        if "C" in ops and (ratio > 2.0 and alto):
            return ops["C"], (f"Lo pedido es {ratio:.1f} veces el costo real y el riesgo es {r.nivel.lower()}: "
                              "se negocia en la mesa con un mandato anclado en el costo real.")
        return ops["B"], (f"Lo pedido es {ratio:.1f} veces el costo real: se entrega la obra (en especie) con su "
                          "mantenimiento, no el dinero, para que otras comunidades no lo tomen como precio.")
    if ref_prec and pedido:
        ratio = pedido / ref_prec
        if ratio <= 1.3:
            return ops["A"], "Lo pedido es consistente con lo que se acordó antes en casos parecidos."
        if "C" in ops:
            return ops["C"], (f"Lo pedido es {ratio:.1f} veces lo acordado antes en casos parecidos: "
                              "contrapropuesta con mandato.")
    return ops["D"], "Falta información para costear la petición: se instala la mesa y se pide lo que falta."


def analizar(p: dict, ahora: datetime | None = None) -> Analisis:
    ahora = ahora or db.ahora()
    cfg = load_config()
    com = db.comunidad(p["comunidad_id"])
    costo_dia = db.costo_dia(p["mina"])
    pesos = db.ajuste("pesos_riesgo", None)
    reg = pd.Timestamp(p["registrado"]).to_pydatetime()
    dec = pd.Timestamp(p["decidido"]).to_pydatetime() if pd.notna(p.get("decidido")) else None
    plazo = p.get("plazo") if isinstance(p.get("plazo"), str) and p.get("plazo") else None
    r = evaluar({**p, "registrado": reg, "decidido": dec, "plazo": plazo}, com, costo_dia, ahora, pesos)

    sols = soluciones_costeadas(p, int(com["familias"]))
    costo_cat = sum(s["costo"]["total"] for s in sols) if sols else None
    monto = float(p["monto_pedido_usd"]) if pd.notna(p.get("monto_pedido_usd")) and p.get("monto_pedido_usd") else None
    ben = int(p.get("beneficiarios") or 0) or int(com["familias"])

    prec = precedentes_similares(p, [s["id"] for s in sols])
    ref_prec = None
    if not prec.empty:
        w = prec["sim"] ** 2
        ref_prec = float((prec["usd_por_beneficiario"] * w).sum() / w.sum() * ben)

    referencia, ancla = (costo_cat, "catálogo") if costo_cat else (ref_prec, "precedentes") if ref_prec \
        else (None, "sin referencia")
    banda = 1.3 * referencia if referencia else None
    pedido = monto or costo_cat or 0.0
    contagio_f = float(cfg.riesgo["factor_contagio"])

    def opcion(letra, nombre, detalle, costo, reduce, equidad=None) -> Opcion:
        o = Opcion(letra, nombre, detalle, costo, reduce)
        o.evitada = reduce * r.exposicion
        o.contagio = max(0.0, costo - banda) * contagio_f if banda else 0.0
        o.neto = o.evitada - costo - o.contagio
        o.equidad = equidad or _equidad(costo / referencia if referencia else None)
        return o

    ops: dict[str, Opcion] = {}
    if pedido:
        ops["A"] = opcion("A", "Aceptar lo pedido", "Firmar acta por lo que pide la comunidad.", pedido, 0.90)
    if costo_cat:
        nombres = " + ".join(s["nombre"].lower() for s in sols)
        ops["B"] = opcion("B", "Ejecutar la solución del catálogo",
                          f"La mina ejecuta {nombres}, con {cfg.decision['anios_horizonte']} años de operación y "
                          "mantenimiento. Se entrega la obra, no el dinero.", costo_cat, 0.85)
    if referencia and pedido > banda:
        apertura, objetivo = redondear(0.9 * referencia), redondear(1.1 * referencia)
        techo = redondear(min(pedido, banda * (1.15 if p.get("base") in BASES_FUERTES else 1.0)))
        ops["C"] = opcion("C", "Contrapropuesta con mandato",
                          f"Abrir en {usd(apertura)}, objetivo {usd(objetivo)}, techo {usd(techo)}: "
                          "cerrar en la misma reunión dentro del rango.", objetivo,
                          0.65 + 0.3 * min(1.0, techo / pedido))
        mandato = {"apertura": apertura, "objetivo": objetivo, "techo": techo}
    else:
        base_m = referencia or pedido or 0.0
        mandato = {"apertura": redondear(0.9 * base_m), "objetivo": redondear(base_m),
                   "techo": redondear(max(base_m, pedido if pedido and banda and pedido <= banda else base_m))}
    gesto = min(0.05 * pedido, 50_000.0) if pedido else 10_000.0
    ops["D"] = opcion("D", "Mesa de diálogo y pedido de información",
                      "Instalar mesa con cronograma y actas, y pedir lo que falta para costear. Gana tiempo, "
                      "no resuelve.", gesto, 0.35, "No resuelve el fondo: solo gana tiempo")
    nada = opcion("E", "No responder (referencia)", "Lo que cuesta no decidir.", 0.0, 0.0, "—")
    rec, por_que = _recomendar(ops, p, r, costo_cat, ref_prec, monto)

    # Plazo por riesgo; quien decide por monto; el relacionista resuelve lo chico en terreno.
    d = cfg.decision
    sla = float(d["sla_por_riesgo_h"][r.nivel])
    via_rapida = r.nivel == "Crítico"
    categoria = sols[0]["categoria"] if sols else p.get("categoria", "")
    en_terreno = (rec.letra in ("A", "B") and rec.costo <= tope_terreno() and not via_rapida
                  and normalizar(categoria) in {normalizar(c) for c in d["categorias_terreno"]})
    disponible = fondo_disponible(p["mina"])
    supera = rec.costo > disponible
    tope_nivel = len(niveles())
    if en_terreno:
        nivel, rol, sla = 0, "Relacionista en terreno (fondo pre-aprobado)", 0.0
        escal, vence, restantes = 0, reg, 0.0
    else:
        nivel, rol = quien_decide(rec.costo)
        if supera:
            nivel, rol = tope_nivel, rol_de(tope_nivel)
        # Escalamiento automatico: cada plazo vencido sube un nivel (hasta el ultimo).
        transcurridas = ((dec or ahora) - reg).total_seconds() / 3600
        escal = 0 if p.get("estado") in ("Información solicitada",) or dec else int(transcurridas // sla)
        nivel_ef = min(tope_nivel, nivel + escal)
        if nivel_ef != nivel:
            nivel, rol = nivel_ef, rol_de(nivel_ef)
        vence = reg + timedelta(hours=sla * (escal + 1))
        restantes = float("inf") if p.get("estado") == "Información solicitada" else \
            (vence - ahora).total_seconds() / 3600

    notas = []
    if any(s["oxi"] for s in sols):
        notas.append("Se puede ejecutar por **Obras por Impuestos** (Ley 29230): la mina adelanta la obra pública y "
                     "lo recupera como crédito contra su impuesto a la renta. Requiere que la municipalidad o el "
                     "gobierno regional prioricen el proyecto, lo que toma meses.")
    if supera:
        notas.append(f"Supera lo que queda del fondo social anual de la unidad ({usd(disponible)}): decide el comité "
                     "y conviene un plan multianual u Obras por Impuestos.")
    if ref_prec and costo_cat and abs(ref_prec / costo_cat - 1) > 0.5:
        notas.append(f"Los precedentes ({usd(ref_prec)}) y el costo real ({usd(costo_cat)}) difieren mucho: revisar "
                     "si los acuerdos anteriores pagaron de más o de menos.")
    return Analisis(riesgo=r, costo_dia=costo_dia, soluciones=sols, costo_catalogo=costo_cat, monto_pedido=monto,
                    precedentes=prec, referencia_precedentes=ref_prec, referencia=referencia, ancla=ancla,
                    banda_alta=banda, opciones=list(ops.values()) + [nada], recomendada=rec, por_que=por_que,
                    mandato=mandato, nivel=nivel, rol=rol, en_terreno=en_terreno, via_rapida=via_rapida, sla_h=sla,
                    vence=vence, horas_restantes=restantes, escalamientos=escal,
                    oxi=any(s["oxi"] for s in sols), supera_fondo=supera, notas=notas)


def en_una_linea(p: dict, a: Analisis) -> str:
    """La frase que lee el gerente primero."""
    pide = p["titulo"][:1].lower() + p["titulo"][1:] if p.get("titulo") else "una petición"
    texto = f"**{p['comunidad']}** pide {pide}"
    if a.monto_pedido:
        texto += f" ({usd(a.monto_pedido)})"
    texto += ". "
    if a.costo_catalogo:
        texto += (f"Según el catálogo, cuesta **{usd(a.costo_catalogo)}** con "
                  f"{load_config().decision['anios_horizonte']} años de operación. ")
    texto += f"Cada día sin respuesta suma **{usd(a.riesgo.costo_demora_dia)}** de pérdida esperada. "
    texto += f"Recomendamos **{a.recomendada.letra} · {a.recomendada.nombre.lower()}**"
    if a.recomendada.letra == "C":
        texto += f" (techo {usd(a.mandato['techo'])})"
    texto += f". Decide: **{a.rol}**"
    if a.sla_h:
        texto += f", antes del {a.vence:%d/%m a las %H:%M}"
    return texto + "."
