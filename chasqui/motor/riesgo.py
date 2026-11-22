"""
Riesgo de paralizacion y costo de esperar.

Tomado de PUENTE (la propuesta anterior) y ajustado en tres cosas:

1. **Un factor con datos reales de la zona**: los conflictos sociales que la Defensoria
   del Pueblo registra en el departamento.
2. **El costo por dia es de cada unidad minera**, no uno solo para toda la empresa.
3. **Cada numero dice que es**: los pesos y la curva son supuestos editables; la
   funcion `explicar()` devuelve el aporte de cada factor para mostrarlo en la ficha.

El modelo, en palabras:

- Indice de riesgo de paralizacion (IRP, 0 a 100) = suma ponderada de ocho factores.
- Probabilidad de paralizacion en 30 dias = curva logistica del IRP (tope 95 %).
- Esa probabilidad se convierte en un riesgo diario (lambda). Pasado el plazo que dio
  la comunidad, el riesgo diario se duplica.
- Perdida si ocurre = costo por dia de la unidad x parte de la operacion que la
  comunidad puede detener x duracion tipica del paro.
- Costo de esperar un dia = cuanto sube la perdida esperada si respondemos un dia despues.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime

from .config import load_config

MEDIDAS = {"Ninguna": 0.0, "Anuncio verbal": 0.5, "Ultimátum con fecha": 0.85, "Medida en curso": 1.0}
BASES = {
    "Incumplimiento de un acuerdo previo": 1.0,
    "Derecho territorial o servidumbre": 0.9,
    "Impacto ambiental percibido": 0.8,
    "Impacto social (empleo, tránsito, polvo)": 0.6,
    "Expectativa de beneficios o desarrollo": 0.4,
}
BASES_FUERTES = {"Incumplimiento de un acuerdo previo", "Derecho territorial o servidumbre"}
FACTORES = {
    "medida": "Medida de fuerza anunciada",
    "tension": "Tensión reportada en terreno",
    "plazo": "Cercanía del plazo de la comunidad",
    "base": "Base del reclamo",
    "historial": "Paralizaciones previas (24 meses)",
    "control": "Control sobre un activo crítico",
    "externos": "Actores externos involucrados",
    "zona": "Conflictos en el departamento (Defensoría)",
}
NIVELES = ["Crítico", "Alto", "Medio", "Bajo"]
ICONOS = {"Crítico": "🔴", "Alto": "🟠", "Medio": "🟡", "Bajo": "🟢"}
COLORES = {"Crítico": "#d03b3b", "Alto": "#ec835a", "Medio": "#fab219", "Bajo": "#0ca30c"}  # paleta de estado
MAX_CONFLICTOS_DEP = 20  # Puno, el departamento con mas conflictos en el reporte usado


@dataclass
class Riesgo:
    irp: float
    nivel: str
    factores: dict[str, float]      # valor 0-1 de cada factor
    aportes: dict[str, float]       # puntos de IRP que aporta cada factor
    p30: float                      # probabilidad de paralizacion en 30 dias sin respuesta
    lam: float                      # riesgo diario
    fraccion: float                 # parte de la operacion que se detiene
    duracion: float                 # dias que dura un paro tipico en esta comunidad
    perdida_si_ocurre: float        # US$
    exposicion: float               # US$ = p30 x perdida
    dias_al_plazo: int | None
    dias_esperando: float
    costo_demora_dia: float         # US$ por cada dia adicional sin respuesta

    @property
    def icono(self) -> str:
        return ICONOS[self.nivel]


def nivel(irp: float) -> str:
    r = load_config().riesgo
    if irp >= r["umbral_critico"]:
        return "Crítico"
    if irp >= r["umbral_alto"]:
        return "Alto"
    if irp >= r["umbral_medio"]:
        return "Medio"
    return "Bajo"


def _f_plazo(dias: int | None) -> float:
    if dias is None:
        return 0.1
    return 1.0 if dias <= 3 else 0.8 if dias <= 7 else 0.5 if dias <= 15 else 0.3 if dias <= 30 else 0.1


def prob_hasta(t: float, lam: float, dl: float | None) -> float:
    """Probabilidad de que el paro empiece antes del dia t sin respuesta. Pasado el plazo, riesgo x2."""
    t = max(0.0, t)
    if dl is None or t <= dl:
        h = lam * t
    else:
        d0 = max(dl, 0.0)
        h = lam * d0 + 2 * lam * (t - d0)
    return 1 - math.exp(-h)


def evaluar(p: dict, com: dict, costo_dia: float, ahora: datetime, pesos: dict | None = None) -> Riesgo:
    """
    Riesgo de una peticion.

    p: medida, tension (1-5), base, externos (n), plazo (date o None), registrado (datetime),
       decidido (datetime o None)
    com: paros_24m, fraccion_operacion, conflictos_departamento
    """
    cfg = load_config().riesgo
    pesos = pesos or cfg["pesos"]
    registrado = p["registrado"]
    ref = p.get("decidido") or ahora
    plazo = p.get("plazo")
    if isinstance(plazo, str) and plazo:
        plazo = date.fromisoformat(plazo[:10])
    dias_plazo = (plazo - ref.date()).days if isinstance(plazo, date) else None
    f = {
        "medida": MEDIDAS.get(p.get("medida") or "Ninguna", 0.0),
        "tension": (min(max(int(p.get("tension") or 2), 1), 5) - 1) / 4,
        "plazo": _f_plazo(dias_plazo),
        "base": BASES.get(p.get("base") or "", 0.4),
        "historial": min(int(com.get("paros_24m") or 0) / 3, 1.0),
        "control": float(com.get("fraccion_operacion") or 0.2),
        "externos": min(int(p.get("externos") or 0) / 3, 1.0),
        "zona": min(float(com.get("conflictos_departamento") or 0) / MAX_CONFLICTOS_DEP, 1.0),
    }
    total = sum(pesos.values()) or 1.0
    aportes = {k: 100 * pesos.get(k, 0) * f[k] / total for k in f}
    irp = sum(aportes.values())
    p30 = min(0.95, 1 / (1 + math.exp(-(irp - 60) / 8)))
    lam = -math.log(1 - p30) / 30
    fraccion = f["control"]
    duracion = float(cfg["duracion_media_paro_dias"]) * (0.5 + fraccion)
    perdida = costo_dia * fraccion * duracion
    dl = (plazo - registrado.date()).days if isinstance(plazo, date) else None
    esperando = max(0.0, (ref - registrado).total_seconds() / 86400)

    def esperada(t: float) -> float:
        return prob_hasta(t, lam, dl) * perdida

    demora = esperada(esperando + 1) - esperada(esperando)
    return Riesgo(irp=irp, nivel=nivel(irp), factores=f, aportes=aportes, p30=p30, lam=lam, fraccion=fraccion,
                  duracion=duracion, perdida_si_ocurre=perdida, exposicion=p30 * perdida,
                  dias_al_plazo=dias_plazo, dias_esperando=esperando, costo_demora_dia=demora)


def curva(r: Riesgo, dl: float | None, dias: int = 45) -> list[dict]:
    """Perdida esperada segun el dia en que respondemos (para el grafico de la ficha)."""
    return [{"dia": t, "perdida": prob_hasta(t, r.lam, dl) * r.perdida_si_ocurre} for t in range(0, dias + 1)]


def riesgo_latente(com: dict, costo_dia: float) -> dict:
    """
    Riesgo de fondo de una comunidad sin peticiones abiertas (para el plan territorial):
    perdida esperada en un anio segun su historial de paros, su control de activos y la
    pobreza del distrito. 📐 Supuesto simple: cada paro previo en 24 meses suma 15 % de
    probabilidad anual; la pobreza alta suma hasta 10 %.
    """
    cfg = load_config().riesgo
    pob = float(com.get("pobreza_pct") or 30) / 100
    p_anual = min(0.9, 0.05 + 0.15 * int(com.get("paros_24m") or 0) + 0.10 * pob)
    fraccion = float(com.get("fraccion_operacion") or 0.2)
    perdida = costo_dia * fraccion * float(cfg["duracion_media_paro_dias"]) * (0.5 + fraccion)
    return {"p_anual": p_anual, "perdida_si_ocurre": perdida, "esperada_anual": p_anual * perdida}
