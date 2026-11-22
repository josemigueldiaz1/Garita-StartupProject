"""
Catalogo de soluciones con sus costos (4.1 del encargo).

El catalogo vive en ``data/manual/catalogo.yaml`` y se resuelve aqui, en cada arranque:

- Las soluciones que son obras (losa, coliseo, agua, posta, camino...) toman su
  inversion de la **mediana de obras reales contratadas por el Estado** en 12 meses
  (``data/processed/costos_obras.parquet``, del pipeline OECE). Tipo de dato: calculado.
- El resto trae una cifra con fuente citada o un supuesto con su razonamiento.
- Todo se pasa a dolares con el tipo de cambio del BCRP (``tipo_cambio.json``).

**Las cuentas las hace Python, no el modelo.** El LLM solo dice que solucion del
catalogo corresponde a una peticion y en que cantidad; el costo sale de aqui.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

import pandas as pd
import yaml

from .config import Config, load_config
from .texto import normalizar


@dataclass
class Componente:
    pen: float                     # soles por unidad (inversion/equipamiento) o por anio (operacion)
    tipo: str                      # fuente | calculado | supuesto
    nota: str = ""
    url: str | None = None
    n: int | None = None           # casos OECE detras de la mediana
    p25: float | None = None
    p75: float | None = None


@dataclass
class Solucion:
    id: str
    categoria: str
    icono: str
    nombre: str
    incluye: str
    unidad: str
    inversion: Componente
    equipamiento: Componente
    operacion: Componente
    anios: int
    plazo_meses: int
    ejecutor: str
    oxi: bool = False
    familias_por_unidad: int | None = None
    palabras: list[str] = field(default_factory=list)
    referencia: dict | None = None
    compuesto: list[dict] | None = None
    oculto: bool = False

    @property
    def etiqueta(self) -> str:
        return f"{self.icono} {self.nombre}"


ETIQUETAS_CATEGORIA = {"Educacion": "Educación", "Deporte y recreacion": "Deporte y recreación",
                       "Empleo y desarrollo economico": "Empleo y desarrollo económico",
                       "Tierras y compensacion": "Tierras y compensación"}


def etiqueta_categoria(c: str) -> str:
    """Las claves van sin tildes (las usa el esquema del LLM); en pantalla, con tildes."""
    return ETIQUETAS_CATEGORIA.get(c, c)


UNIDADES = {"obra": "obra", "familia": "familia", "persona": "persona", "hectarea": "hectárea", "km": "km",
            "programa": "programa", "campana": "campaña", "equipo": "equipo", "sol": "sol",
            "paquete": "paquete de 100 familias"}


@lru_cache(maxsize=1)
def tipo_cambio() -> dict:
    cfg = load_config()
    ruta = cfg.processed_dir / "tipo_cambio.json"
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8"))
    return {"tipo_cambio": float(cfg.bcrp["tipo_cambio_respaldo"]), "tipo_dato": "supuesto",
            "fuente": cfg.bcrp["pagina"]}


def tc() -> float:
    return float(tipo_cambio()["tipo_cambio"])


@lru_cache(maxsize=1)
def costos_obras() -> pd.DataFrame:
    ruta = load_config().processed_dir / "costos_obras.parquet"
    return pd.read_parquet(ruta) if ruta.exists() else pd.DataFrame()


def _componente(d: dict | None, inversion_pen: float, cfg: Config) -> Componente:
    d = d or {"pen": 0}
    if "oece" in d:
        est = costos_obras()
        fila = est[(est["tipo"] == d["oece"]) & (est["alcance"] == "NACIONAL")] if not est.empty else est
        if fila.empty:
            return Componente(0.0, "supuesto", f"Falta correr el pipeline OECE ({d['oece']}).")
        f = fila.iloc[0]
        return Componente(float(f["mediana"]), "calculado",
                          f"Mediana de {int(f['n'])} obras de este tipo contratadas por el Estado entre "
                          f"{cfg.oece['meses'][0]['mes']}/{cfg.oece['meses'][0]['anio']} y "
                          f"{cfg.oece['meses'][-1]['mes']}/{cfg.oece['meses'][-1]['anio']} (OECE).",
                          url=cfg.oece["api_base"] + "/files", n=int(f["n"]),
                          p25=float(f["p25"]), p75=float(f["p75"]))
    if "pct_inversion" in d:
        return Componente(inversion_pen * float(d["pct_inversion"]), "supuesto",
                          f"{float(d['pct_inversion']) * 100:g} % de la inversión. {d.get('nota', '')}".strip())
    pen = float(d.get("pen", 0) or 0)
    if d.get("fuente"):
        return Componente(pen, "fuente", d.get("nota", ""), url=d["fuente"])
    return Componente(pen, "supuesto" if pen else "supuesto", d.get("nota", ""))


@lru_cache(maxsize=1)
def catalogo() -> dict[str, Solucion]:
    cfg = load_config()
    y = yaml.safe_load((cfg.manual_dir / "catalogo.yaml").read_text(encoding="utf-8"))
    iconos = y["categorias"]
    out: dict[str, Solucion] = {}
    for s in y["soluciones"]:
        inv = _componente(s.get("inversion"), 0.0, cfg)
        out[s["id"]] = Solucion(
            id=s["id"], categoria=s["categoria"], icono=iconos.get(s["categoria"], "•"), nombre=s["nombre"],
            incluye=" ".join(str(s.get("incluye", "")).split()), unidad=s["unidad"], inversion=inv,
            equipamiento=_componente(s.get("equipamiento"), inv.pen, cfg),
            operacion=_componente(s.get("operacion"), inv.pen, cfg),
            anios=int(s.get("anios", 5)), plazo_meses=int(s.get("plazo_meses", 6)),
            ejecutor=s.get("ejecutor", ""), oxi=bool(s.get("oxi", False)),
            familias_por_unidad=s.get("familias_por_unidad"), palabras=s.get("palabras", []),
            referencia=s.get("referencia"), compuesto=s.get("compuesto"), oculto=bool(s.get("oculto", False)))
    return out


def solucion(id_: str) -> Solucion:
    return catalogo()[id_]


def categorias() -> dict[str, str]:
    cfg = load_config()
    return yaml.safe_load((cfg.manual_dir / "catalogo.yaml").read_text(encoding="utf-8"))["categorias"]


# --- Costo de una solucion -------------------------------------------------------
def costo(id_: str, cantidad: float = 1.0, anios: int | None = None) -> dict:
    """
    Costo en dolares de `cantidad` unidades de una solucion.

    total = cantidad x (inversion + equipamiento + operacion anual x anios de operacion)
    Una solucion compuesta (la "nueva ciudad") suma el costo de sus partes.
    """
    s = solucion(id_)
    cambio = tc()
    if s.compuesto:
        partes = [costo(p["id"], p["cantidad"] * cantidad, anios) for p in s.compuesto]
        r = {k: sum(p[k] for p in partes) for k in ("inversion", "equipamiento", "operacion_anual", "total")}
        r |= {"tipos": {"inversion": "calculado", "equipamiento": "calculado", "operacion": "calculado"},
              "partes": [{"id": p["id"], "cantidad": p["cantidad"] * cantidad,
                          "nombre": solucion(p["id"]).nombre, "total": c["total"]}
                         for p, c in zip(s.compuesto, partes)]}
    else:
        n = anios if anios is not None else s.anios
        inv = s.inversion.pen * cantidad / cambio
        eq = s.equipamiento.pen * cantidad / cambio
        op = s.operacion.pen * cantidad / cambio
        r = {"inversion": inv, "equipamiento": eq, "operacion_anual": op, "total": inv + eq + op * n,
             "tipos": {"inversion": s.inversion.tipo, "equipamiento": s.equipamiento.tipo,
                       "operacion": s.operacion.tipo}}
    r |= {"id": id_, "cantidad": cantidad, "anios": anios if anios is not None else s.anios,
          "unidad": s.unidad}
    return r


def cantidad_para(id_: str, familias: int, beneficiarios: int | None = None, monto_usd: float | None = None) -> float:
    """Cantidad razonable de una solucion para una comunidad, si nadie la dijo."""
    s = solucion(id_)
    if s.unidad == "sol":
        return float(monto_usd or 0) * tc()
    if s.unidad == "familia":
        return float(beneficiarios or familias)
    if s.unidad == "persona":
        return float(beneficiarios or max(5, round(familias * 0.05)))
    if s.unidad == "paquete":
        return max(1.0, round((beneficiarios or familias) / 100))
    if s.unidad == "obra" and s.familias_por_unidad:
        return float(max(1, round((beneficiarios or familias) / s.familias_por_unidad)))
    if s.unidad == "hectarea":
        return float(beneficiarios or 20)
    if s.unidad == "km":
        return 5.0
    return 1.0


def beneficiarios(id_: str, cantidad: float, familias: int) -> int:
    s = solucion(id_)
    if s.unidad in ("familia", "persona"):
        return int(cantidad)
    if s.unidad == "paquete":
        return int(cantidad * 100)
    if s.unidad == "obra" and s.familias_por_unidad:
        return int(min(familias, cantidad * s.familias_por_unidad))
    return int(familias)


# --- Emparejar texto -> soluciones (respaldo sin LLM) ----------------------------
def sugerir(texto: str, k: int = 3) -> list[tuple[str, float]]:
    """Soluciones del catalogo que calzan con un texto, por palabras clave (modo sin IA)."""
    t = normalizar(texto)
    puntajes = {}
    for s in catalogo().values():
        if s.oculto:
            continue
        p = 0.0
        for w in s.palabras:
            w = normalizar(w)
            n = len(re.findall(r"\b" + re.escape(w), t))
            p += n * (1 + 0.5 * (len(w.split()) - 1))
        if p:
            puntajes[s.id] = p
    return sorted(puntajes.items(), key=lambda x: -x[1])[:k]


def tabla() -> pd.DataFrame:
    """Una fila por solucion, con sus costos en dolares y el tipo de dato de cada componente."""
    filas = []
    for s in catalogo().values():
        if s.oculto:
            continue
        c = costo(s.id)
        filas.append({
            "id": s.id, "categoria": s.categoria, "icono": s.icono, "solucion": s.nombre, "unidad": UNIDADES.get(s.unidad, s.unidad),
            "inversion_usd": c["inversion"], "equipamiento_usd": c["equipamiento"],
            "operacion_anual_usd": c["operacion_anual"], "anios": c["anios"], "total_usd": c["total"],
            "tipo_inversion": c["tipos"]["inversion"], "tipo_equipamiento": c["tipos"]["equipamiento"],
            "tipo_operacion": c["tipos"]["operacion"], "plazo_meses": s.plazo_meses, "ejecutor": s.ejecutor,
            "oxi": s.oxi, "n_oece": s.inversion.n,
            "p25_usd": (s.inversion.p25 or 0) / tc() if s.inversion.p25 else None,
            "p75_usd": (s.inversion.p75 or 0) / tc() if s.inversion.p75 else None,
            "incluye": s.incluye,
        })
    return pd.DataFrame(filas)


def lista_para_llm() -> str:
    """El catalogo en texto compacto para el prompt: id, nombre y unidad."""
    return "\n".join(f"{s.id} | {s.nombre} | unidad: {s.unidad}" for s in catalogo().values() if not s.oculto)
