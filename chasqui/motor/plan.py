"""
Plan de soluciones por zona de cada mina (4.2 del encargo) y soluciones sugeridas (4.3).

Para cada comunidad de una unidad minera, el plan junta tres fuentes de soluciones:

1. **Compromisos vencidos**: lo que la empresa firmo y no cumplio. Van primero siempre.
2. **Peticiones abiertas**: la solucion del catalogo que corresponde a lo que pidieron.
3. **Brechas de la linea base**: lo que falta aunque nadie lo haya pedido todavia (agua,
   luz, senal, estudios). Llegar con una propuesta antes del reclamo es la forma mas
   barata de evitar un conflicto.

Cada fila trae su costo completo (inversion + equipamiento + operacion), sus familias
beneficiadas y el riesgo de paralizacion que ayuda a evitar. El plan se ordena por
prioridad y se compara con el fondo social anual de la unidad: lo que no entra se
marca para el anio siguiente o para Obras por Impuestos.

📐 Supuestos editables: una solucion a una brecha reduce 15 % del riesgo latente de la
comunidad; cumplir un compromiso vencido, 60 %.
"""

from __future__ import annotations

import math

import pandas as pd

from . import catalogo as cat
from . import db, decision
from .riesgo import riesgo_latente

REDUCE_BRECHA = 0.15
REDUCE_COMPROMISO = 0.60


def brechas(c: dict) -> list[tuple[str, float, str]]:
    """(solucion, cantidad, motivo) que sugiere la linea base de una comunidad."""
    fam = int(c["familias"])
    out = []
    if c["agua_segura_pct"] < 60:
        sin = fam * (1 - c["agua_segura_pct"] / 100)
        out.append(("AGU-POTABLE", max(1, math.ceil(sin / 150)), f"{c['agua_segura_pct']:.0f} % de viviendas con agua segura"))
    if not c["senal_4g"]:
        out.append(("CON-ANTENA" if fam >= 200 else "CON-WIFI", 1, "Sin señal de telefonía 4G"))
    if c["electricidad_pct"] < 80:
        out.append(("INF-SOLAR", round(fam * (1 - c["electricidad_pct"] / 100)),
                    f"{c['electricidad_pct']:.0f} % de viviendas con electricidad"))
    if c["jovenes_sin_estudios"] >= 30:
        out.append(("EDU-BECA-TEC", max(5, round(c["jovenes_sin_estudios"] * 0.15)),
                    f"{c['jovenes_sin_estudios']} jóvenes sin estudios superiores"))
    if c["km_establecimiento_salud"] > 15:
        out.append(("SAL-TELEMED", 1, f"Posta más cercana a {c['km_establecimiento_salud']:.0f} km"))
    if not c["losa_deportiva"]:
        out.append(("DEP-LOSA", 1, "Sin losa deportiva"))
    if not c["local_comunal"]:
        out.append(("INF-LOCAL", 1, "Sin local comunal"))
    return out


def plan_mina(mina_id: str, max_brechas: int = 2) -> pd.DataFrame:
    coms = db.comunidades()
    coms = coms[coms["mina"] == mina_id]
    costo_dia = db.costo_dia(mina_id)
    abiertas = db.peticiones("WHERE mina = ? AND estado IN (?, ?, ?)", (mina_id, *db.ABIERTOS))
    compromisos = db.compromisos()
    compromisos = compromisos[(compromisos["mina"] == mina_id) & (compromisos["estado"] == "Vencido")]
    filas = []
    for _, c in coms.iterrows():
        cd = c.to_dict()
        lat = riesgo_latente(cd, costo_dia)
        cubiertas = set()
        for _, k in compromisos[compromisos["comunidad_id"] == c["id"]].iterrows():
            filas.append({"comunidad_id": c["id"], "comunidad": c["nombre"], "origen": "Compromiso vencido",
                          "referencia": k["origen"], "solucion_id": None, "solucion": k["descripcion"],
                          "categoria": "Cumplimiento de acuerdos", "icono": "📜", "cantidad": 1.0,
                          "inversion": float(k["monto_usd"] or 0) * (1 - (k["avance"] or 0) / 100),
                          "equipamiento": 0.0, "operacion_anual": 0.0,
                          "total": float(k["monto_usd"] or 0) * (1 - (k["avance"] or 0) / 100),
                          "beneficiarios": int(c["familias"]), "riesgo_evitado": REDUCE_COMPROMISO * lat["esperada_anual"],
                          "motivo": f"Vencido el {pd.Timestamp(k['vence']):%d/%m/%Y} · avance {k['avance']} %",
                          "prioridad": 1})
        for _, p in abiertas[abiertas["comunidad_id"] == c["id"]].iterrows():
            a = decision.analizar(p.to_dict())
            for s in a.soluciones:
                cubiertas.add(s["categoria"])
                filas.append({"comunidad_id": c["id"], "comunidad": c["nombre"], "origen": "Petición abierta",
                              "referencia": p["codigo"], "solucion_id": s["id"], "solucion": s["nombre"],
                              "categoria": s["categoria"], "icono": s["icono"], "cantidad": s["cantidad"],
                              "inversion": s["costo"]["inversion"], "equipamiento": s["costo"]["equipamiento"],
                              "operacion_anual": s["costo"]["operacion_anual"], "total": s["costo"]["total"],
                              "beneficiarios": s["beneficiarios"],
                              "riesgo_evitado": a.recomendada.reduce * a.riesgo.exposicion * s["costo"]["total"]
                              / max(a.costo_catalogo or 1, 1),
                              "motivo": f"{a.riesgo.icono} riesgo {a.riesgo.nivel.lower()} · {p['titulo'][:60]}",
                              "prioridad": 2 if a.riesgo.nivel in ("Crítico", "Alto") else 3})
        sugeridas = 0
        for sid, cantidad, motivo in brechas(cd):
            sol = cat.solucion(sid)
            if sol.categoria in cubiertas or sugeridas >= max_brechas:
                continue
            k = cat.costo(sid, cantidad)
            filas.append({"comunidad_id": c["id"], "comunidad": c["nombre"], "origen": "Brecha (línea base)",
                          "referencia": "", "solucion_id": sid, "solucion": sol.nombre, "categoria": sol.categoria,
                          "icono": sol.icono, "cantidad": float(cantidad), "inversion": k["inversion"],
                          "equipamiento": k["equipamiento"], "operacion_anual": k["operacion_anual"],
                          "total": k["total"], "beneficiarios": cat.beneficiarios(sid, cantidad, int(c["familias"])),
                          "riesgo_evitado": REDUCE_BRECHA * lat["esperada_anual"], "motivo": motivo, "prioridad": 4})
            cubiertas.add(sol.categoria)
            sugeridas += 1
    plan = pd.DataFrame(filas)
    if plan.empty:
        return plan
    plan = plan.merge(coms[["id", "distrito", "pobreza_pct", "familias", "lat", "lon", "sector_nombre"]],
                      left_on="comunidad_id", right_on="id", how="left").drop(columns="id")
    plan["costo_por_familia"] = plan["total"] / plan["beneficiarios"].clip(lower=1)
    plan["riesgo_por_dolar"] = plan["riesgo_evitado"] / plan["total"].clip(lower=1)
    plan = plan.sort_values(["prioridad", "riesgo_por_dolar"], ascending=[True, False]).reset_index(drop=True)
    fondo = float(db.mina(mina_id)["fondo_social_anual_usd"])
    plan["acumulado"] = plan["total"].cumsum()
    plan["tramo"] = ["Fondo del próximo año" if a <= fondo else "Plan multianual u Obras por Impuestos"
                     for a in plan["acumulado"]]
    return plan


def resumen(plan: pd.DataFrame) -> pd.DataFrame:
    if plan.empty:
        return plan
    return (plan.groupby("comunidad", sort=False)
                .agg(distrito=("distrito", "first"), pobreza_pct=("pobreza_pct", "first"),
                     familias=("familias", "first"), soluciones=("solucion", lambda s: " · ".join(s)),
                     iconos=("icono", lambda s: "".join(dict.fromkeys(s))), total=("total", "sum"),
                     riesgo_evitado=("riesgo_evitado", "sum"), lat=("lat", "first"), lon=("lon", "first"))
                .reset_index())


def sugeridas_global(top: int = 12) -> pd.DataFrame:
    """Las soluciones que mas riesgo evitan por dolar en las tres unidades (4.3)."""
    planes = [plan_mina(m["id"]).assign(mina=m["nombre"]) for m in db.minas()]
    todo = pd.concat([p for p in planes if not p.empty], ignore_index=True)
    return todo.sort_values(["prioridad", "riesgo_por_dolar"], ascending=[True, False]).head(top)
