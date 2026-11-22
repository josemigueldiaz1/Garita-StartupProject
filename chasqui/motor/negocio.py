"""
Caso de negocio: cuanto ahorra la mina si responde mas rapido.

La logica, en palabras (la misma curva de riesgo de riesgo.py):

- Cada peticion sin respuesta tiene un riesgo diario de convertirse en paro (lambda,
  segun su indice de riesgo). Si se responde en T dias, la probabilidad de que escale
  es 1 - e^(-lambda T).
- Con las peticiones reales del demo se calcula cuantos paros se esperan respondiendo en
  30 dias (hoy, supuesto) y cuantos respondiendo en el tiempo que mide Chasqui.
- Esa reduccion se aplica solo a la parte de los dias de paro que la mina ya presupuesta
  y que se origina en respuestas tardias (supuesto: la mitad; la otra mitad son conflictos
  politicos o de fondo que la velocidad no resuelve).
- Ahorro = dias evitados x costo por dia promedio de las unidades.
"""

from __future__ import annotations

import math

import pandas as pd

from . import db, decision
from .config import load_config


def ciclo_medido() -> dict:
    """Horas entre registro y decision, antes y despues del piloto (datos del demo)."""
    dec = db.peticiones("WHERE decidido IS NOT NULL")
    if dec.empty:
        return {"antes_dias": None, "despues_horas": None, "n_antes": 0, "n_despues": 0}
    inicio = pd.Timestamp(db.ajuste("inicio_piloto", str(db.ahora())))
    dec["horas"] = (dec["decidido"] - dec["registrado"]).dt.total_seconds() / 3600
    dec["horas_desde_ocurrido"] = (dec["decidido"] - dec["ocurrido"]).dt.total_seconds() / 3600
    antes = dec[dec["registrado"] < inicio]
    despues = dec[dec["registrado"] >= inicio]
    return {"antes_dias": float(antes["horas"].median() / 24) if len(antes) else None,
            "antes_total_dias": float(antes["horas_desde_ocurrido"].median() / 24) if len(antes) else None,
            "despues_horas": float(despues["horas"].median()) if len(despues) else None,
            "despues_total_horas": float(despues["horas_desde_ocurrido"].median()) if len(despues) else None,
            "n_antes": int(len(antes)), "n_despues": int(len(despues)), "inicio_piloto": inicio}


def lambdas() -> list[float]:
    ab = db.peticiones("WHERE estado IN (?, ?, ?)", db.ABIERTOS)
    return [decision.analizar(p.to_dict()).riesgo.lam for _, p in ab.iterrows()]


def caso(dias_hoy: float | None = None, dias_chasqui: float | None = None, dias_paro: float | None = None,
         fraccion: float | None = None, costo_chasqui: float | None = None, costo_dia: float | None = None) -> dict:
    n = load_config().negocio
    dias_hoy = float(dias_hoy if dias_hoy is not None else n["dias_respuesta_hoy"])
    medido = ciclo_medido()
    if dias_chasqui is None:
        dias_chasqui = (medido["despues_horas"] or 36) / 24
    dias_paro = float(dias_paro if dias_paro is not None else n["dias_paralizacion_previstos"])
    fraccion = float(fraccion if fraccion is not None else n["fraccion_por_demora"])
    costo_chasqui = float(costo_chasqui if costo_chasqui is not None else n["costo_chasqui_anual_usd"])
    if costo_dia is None:
        costo_dia = sum(db.costo_dia(m["id"]) for m in db.minas()) / len(db.minas())
    lams = lambdas() or [0.02]
    esc_hoy = sum(1 - math.exp(-lam * dias_hoy) for lam in lams)
    esc_chasqui = sum(1 - math.exp(-lam * dias_chasqui) for lam in lams)
    reduccion = 1 - esc_chasqui / esc_hoy if esc_hoy else 0.0
    evitados = dias_paro * fraccion * reduccion
    ahorro = evitados * costo_dia
    return {"dias_hoy": dias_hoy, "dias_chasqui": dias_chasqui, "dias_paro": dias_paro, "fraccion": fraccion,
            "reduccion_escalamiento": reduccion, "dias_evitados": evitados, "costo_dia": costo_dia,
            "ahorro_usd": ahorro, "costo_chasqui": costo_chasqui,
            "retorno": ahorro / costo_chasqui if costo_chasqui else None,
            "horas_que_pagan": costo_chasqui / (costo_dia / 24) if costo_dia else None,
            "escalamientos_hoy": esc_hoy, "escalamientos_chasqui": esc_chasqui, "peticiones": len(lams),
            "medido": medido}


def curva(dias_max: int = 40) -> pd.DataFrame:
    """Dias de paro evitados segun el tiempo de respuesta (para el grafico)."""
    base = caso()
    filas = []
    for d in [0.25, 0.5, 1, 2, 3, 5, 7, 10, 14, 20, 30, 40][: dias_max]:
        c = caso(dias_chasqui=d)
        filas.append({"dias_respuesta": d, "dias_evitados": c["dias_evitados"], "ahorro_usd": c["ahorro_usd"]})
    _ = base
    return pd.DataFrame(filas)
