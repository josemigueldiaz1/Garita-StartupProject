"""
Donde hace falta mas personal en terreno (4.4 del encargo).

La pregunta: ¿en que zonas faltan relacionistas para que la informacion llegue rapido?
La informacion de una comunidad tarda en registrarse, en promedio, la mitad del tiempo
entre dos visitas, mas lo que la visita espera en cola si los relacionistas estan
saturados. Se calcula por sector:

1. **Demanda** (horas por semana): cada comunidad necesita visitas segun su riesgo
   (critico 3 por semana, alto 2, medio 1, bajo 0.5). Cada visita cuesta ida y vuelta,
   la reunion y el registro. Con Chasqui el registro baja de 2 h (pasar a limpio el
   cuaderno y escribir el informe) a 12 minutos (grabar el audio y revisar la ficha).
2. **Oferta**: relacionistas del sector x 40 horas de campo por semana.
3. **Utilizacion** = demanda / oferta. Sobre 85 % la cola de visitas crece sin control.
4. **Espera en cola**: formula de Erlang C (teoria de colas M/M/c, la misma de los call
   centers): con c relacionistas, ¿cuanto espera una visita a que alguien este libre?
5. **Recomendacion**: el minimo de relacionistas que deja la utilizacion bajo 75 % y la
   latencia de las comunidades criticas en 3 dias o menos.

📐 Todos los parametros son supuestos editables en la app.
"""

from __future__ import annotations

import math

import pandas as pd

from . import db, decision
from .config import load_config
from .riesgo import nivel as nivel_riesgo


def erlang_c(c: int, a: float) -> float:
    """Probabilidad de esperar en una cola M/M/c con carga a = lambda/mu (en servidores)."""
    if c <= 0:
        return 1.0
    if a >= c:
        return 1.0
    suma = sum(a ** k / math.factorial(k) for k in range(c))
    ultimo = a ** c / math.factorial(c) * c / (c - a)
    return ultimo / (suma + ultimo)


def espera_cola_dias(c: int, visitas_semana: float, horas_visita: float, horas_semana: float) -> float:
    """Espera promedio en cola (dias) de una visita, con c relacionistas (Erlang C)."""
    if visitas_semana <= 0:
        return 0.0
    mu = horas_semana / max(horas_visita, 0.1)          # visitas que atiende un relacionista por semana
    a = visitas_semana / mu                              # carga en "relacionistas ocupados"
    if a >= c:
        return float("inf")
    wq_semanas = erlang_c(c, a) / (c * mu - visitas_semana)
    return wq_semanas * 7


def nivel_comunidades(mina_id: str | None = None) -> pd.DataFrame:
    """Nivel de riesgo vigente de cada comunidad: el de su peticion abierta mas riesgosa o el latente."""
    coms = db.comunidades()
    if mina_id:
        coms = coms[coms["mina"] == mina_id]
    abiertas = db.peticiones("WHERE estado IN (?, ?, ?)", db.ABIERTOS)
    irp = {}
    for _, p in abiertas.iterrows():
        if p["comunidad_id"] in set(coms["id"]):
            a = decision.analizar(p.to_dict())
            irp[p["comunidad_id"]] = max(irp.get(p["comunidad_id"], 0), a.riesgo.irp)
    coms = coms.copy()
    # Sin peticion abierta: riesgo de fondo por historial de paros y control de activos
    base = 15 + 12 * coms["paros_24m"] + 15 * coms["fraccion_operacion"]
    coms["irp"] = [irp.get(i, b) for i, b in zip(coms["id"], base)]
    coms["nivel"] = coms["irp"].map(nivel_riesgo)
    return coms


def por_sector(params: dict | None = None, mina_id: str | None = None) -> pd.DataFrame:
    p = dict(load_config().personal) | (params or {})
    visitas = p["visitas_semana"]
    coms = nivel_comunidades(mina_id)
    abiertas = db.peticiones("WHERE estado IN (?, ?, ?)", db.ABIERTOS)["comunidad_id"].value_counts()
    comp = db.compromisos()
    vencidos = comp[comp["estado"] == "Vencido"]["comunidad_id"].value_counts()
    asignados = {(m["id"], k): len(s["relacionistas"]) for m in db.minas() for k, s in m["sectores"].items()}
    filas = []
    for (mina, sector), g in coms.groupby(["mina", "sector"]):
        c_actual = int(p.get("ajuste_personal", {}).get(f"{mina}-{sector}", asignados.get((mina, sector), 1)))
        base_v = g["nivel"].map(visitas).fillna(0.5)
        seguimiento = (g["id"].map(abiertas).fillna(0) + g["id"].map(vencidos).fillna(0)) * p["visitas_seguimiento"]
        v = base_v + seguimiento
        horas_visita = 2 * g["horas_viaje"] + p["horas_reunion"]
        dem_antes = float((v * (horas_visita + p["horas_registro_antes"])).sum())
        dem = float((v * (horas_visita + p["horas_registro_chasqui"])).sum())
        vis_sem = float(v.sum())
        h_prom = dem / max(vis_sem, 0.01)

        def latencia(c: int, demanda: float, horas_prom: float) -> tuple[float, float]:
            """(utilizacion, dias que tarda en registrarse lo que pasa en la comunidad critica peor atendida)."""
            oferta = c * p["horas_campo_semana"]
            rho = demanda / oferta if oferta else float("inf")
            # Si no alcanzan las horas, las visitas se espacian: cada una llega rho veces mas tarde.
            intervalo = (7 / v) * max(1.0, rho)
            cola = espera_cola_dias(c, vis_sem, horas_prom, p["horas_campo_semana"]) if rho < 1 else 7.0
            lat = intervalo / 2 + min(cola, 7.0)
            prioritarias = lat[g["nivel"].isin(["Crítico", "Alto"]).values]
            return float(rho), float(prioritarias.max() if len(prioritarias) else lat.max())

        h_prom_antes = dem_antes / max(vis_sem, 0.01)
        rho_antes, lat_antes = latencia(c_actual, dem_antes, h_prom_antes)
        rho, lat = latencia(c_actual, dem, h_prom)
        # Sin Chasqui, ¿cuantos harian falta? (para mostrar cuanto personal "libera" el audio)
        rec_antes = c_actual
        while latencia(rec_antes, dem_antes, h_prom_antes)[0] > p["utilizacion_objetivo"] and rec_antes < 20:
            rec_antes += 1
        recomendado = c_actual
        while latencia(recomendado, dem, h_prom)[0] > p["utilizacion_objetivo"] and recomendado < 20:
            recomendado += 1
        _, lat_rec = latencia(recomendado, dem, h_prom)
        m = db.mina(mina)
        filas.append({
            "mina": mina, "mina_nombre": m["nombre"], "sector": sector, "sector_nombre": m["sectores"][sector]["nombre"],
            "comunidades": len(g), "criticas_altas": int(g["nivel"].isin(["Crítico", "Alto"]).sum()),
            "familias": int(g["familias"].sum()), "horas_viaje_prom": float(g["horas_viaje"].mean()),
            "visitas_semana": vis_sem, "demanda_h_antes": dem_antes, "demanda_h": dem,
            "relacionistas": c_actual, "utilizacion_antes": rho_antes, "utilizacion": rho,
            "latencia_dias_antes": lat_antes, "latencia_dias": lat, "recomendados": recomendado,
            "faltan": recomendado - c_actual, "latencia_dias_recomendado": lat_rec,
            "costo_adicional_usd": (recomendado - c_actual) * p["costo_relacionista_anual_usd"],
            "horas_liberadas_chasqui": dem_antes - dem, "recomendados_sin_chasqui": rec_antes,
            "comunidades_lista": ", ".join(g["nombre"]),
        })
    return pd.DataFrame(filas).sort_values(["faltan", "latencia_dias"], ascending=False).reset_index(drop=True)
