"""
Territorio de la empresa: unidades mineras, sectores, relacionistas, comunidades y quien aprueba.

Cualquier minera del Peru se configura en la pagina "Mi empresa" o con un Excel: cada unidad
y cada comunidad se ubican en uno de los 1,873 distritos del pais, y Chasqui arma el resto
sin internet, con la referencia nacional de ``pipeline/territorio.py``:

- ubica cada comunidad (en el centro de su distrito o en las coordenadas que de la empresa),
- le asigna la pobreza real del distrito (INEI) y los conflictos de su departamento (Defensoria),
- calcula el tiempo de viaje desde la oficina de Relaciones Comunitarias,
- recorta el mapa de distritos de la zona.

Donde vive cada cosa:

- Empresa de demostracion: ``data/manual/territorio.yaml``, construida en ``data/processed``.
- Empresa propia: ``data/db/empresa/`` (``perfil.yaml`` y las tablas construidas). No se versiona;
  en Streamlit Cloud se borra cuando la app se reinicia, por eso se descarga y se vuelve a subir
  en Excel.
"""

from __future__ import annotations

import copy
import io
import json
import math
import os
import re
import shutil
import string
import zlib
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from . import db
from .config import load_config
from .texto import normalizar

TIPOS_COMUNIDAD = ["Comunidad campesina", "Comunidad nativa", "Anexo comunal", "Centro poblado", "Caserío",
                   "Usuarios de agua", "Asociación", "Otro"]
PERU = {"lat": (-18.6, 0.2), "lon": (-81.6, -68.4)}
MAX_UNIDADES = 15
MAX_COMUNIDADES = 400
ROLES_RESERVADOS = {"ver todo", "relacionista en terreno"}
_PALABRAS_ID = {"unidad", "minera", "mina", "proyecto", "operacion", "de", "del", "la", "el", "los", "las", "san",
                "santa", "sa", "saa", "sac", "s"}


def clave(*partes) -> str:
    return "|".join(normalizar(x).upper() for x in partes)


def _txt(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def _num(v) -> float | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        x = float(str(v).replace(",", "").replace("US$", "").replace("$", "").strip()) if isinstance(v, str) \
            else float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def separar_nombres(v) -> list[str]:
    """'Ana Quispe, Luis Mamani; Rosa Huamán' -> tres nombres, sin repetir ni vacios."""
    vistos, out = set(), []
    for n in re.split(r"[,;/\n]+", _txt(v).replace(" | ", ",")):
        n = _txt(n)
        if n and normalizar(n) not in vistos:
            vistos.add(normalizar(n))
            out.append(n)
    return out


# ------------------------------------------------------------------ referencia nacional
@lru_cache(maxsize=1)
def referencia() -> pd.DataFrame:
    """Los distritos del Peru con ubigeo, pobreza (INEI) y centroide, indexados por su clave."""
    df = pd.read_parquet(load_config().processed_dir / "distritos_peru.parquet")
    df["_dep"] = df["departamento"].map(normalizar)
    df["_prov"] = df["provincia"].map(normalizar)
    return df.set_index("clave", drop=False)


@lru_cache(maxsize=1)
def _geometria() -> dict:
    return json.loads((load_config().processed_dir / "distritos_peru.geojson").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _conflictos() -> dict:
    return json.loads((load_config().processed_dir / "conflictos_departamento.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _meta_peru() -> dict:
    ruta = load_config().processed_dir / "meta_peru.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def limpiar_caches() -> None:
    for f in (referencia, _geometria, _conflictos, _meta_peru, _departamentos, _provincias):
        f.cache_clear()


@lru_cache(maxsize=1)
def _departamentos() -> tuple[str, ...]:
    return tuple(sorted(referencia()["departamento"].unique(), key=normalizar))


def departamentos() -> list[str]:
    return list(_departamentos())


@lru_cache(maxsize=64)
def _provincias(dep_norm: str) -> tuple[str, ...]:
    r = referencia()
    return tuple(sorted(r.loc[r["_dep"] == dep_norm, "provincia"].unique(), key=normalizar))


def provincias(dep: str) -> list[str]:
    return list(_provincias(normalizar(dep)))


def distritos(dep: str, prov: str | None = None) -> pd.DataFrame:
    r = referencia()
    df = r[r["_dep"] == normalizar(dep)]
    if prov:
        df = df[df["_prov"] == normalizar(prov)]
    return df.sort_values(["_prov", "distrito"])


def buscar(dep, prov, dist) -> pd.Series | None:
    r = referencia()
    k = clave(dep, prov, dist)
    return r.loc[k] if k in r.index else None


def sugerencia(dep, prov, dist) -> str:
    """'¿Quisiste decir HUAQUIRCA?' para un distrito mal escrito."""
    from rapidfuzz import fuzz, process

    cands = distritos(dep, prov) if len(distritos(dep, prov)) else distritos(dep)
    if cands.empty or not _txt(dist):
        return ""
    opciones = {f"{r.distrito} ({r.provincia.title()})": normalizar(r.distrito) for r in cands.itertuples()}
    mejor = process.extractOne(normalizar(dist), opciones, scorer=fuzz.WRatio, score_cutoff=70)
    return f" ¿Quisiste decir {mejor[2]}?" if mejor else ""


def _canon_dep(dep) -> str:
    r = referencia()
    fila = r[r["_dep"] == normalizar(dep)]
    return fila.iloc[0]["departamento"] if len(fila) else _txt(dep).upper()


def _canon_prov(dep, prov) -> str:
    if not _txt(prov):
        return ""
    fila = distritos(dep, prov)
    return fila.iloc[0]["provincia"] if len(fila) else _txt(prov).upper()


def _canon_dist(dep, prov, dist) -> str:
    fila = buscar(dep, prov, dist)
    return fila["distrito"] if fila is not None else _txt(dist).upper()


# ------------------------------------------------------------------ perfil de la empresa
def perfil_demo() -> dict:
    return yaml.safe_load((load_config().manual_dir / "territorio.yaml").read_text(encoding="utf-8"))


def ruta_perfil() -> Path:
    return db.dir_empresa() / "perfil.yaml"


def es_propia() -> bool:
    """True si la empresa en uso se configuro en la app (y no es la de demostracion)."""
    return ruta_perfil().exists() and (db.dir_empresa() / "minas.json").exists()


def perfil_activo() -> dict:
    if es_propia():
        return completar(yaml.safe_load(ruta_perfil().read_text(encoding="utf-8")))
    return completar(perfil_demo())


def nuevo_id(nombre, existentes) -> str:
    """'Unidad Minera Santa Rosa' -> 'ROSA'; si ya existe, 'ROSA2'."""
    palabras = [w for w in re.findall(r"[a-z0-9]+", normalizar(nombre)) if w not in _PALABRAS_ID]
    base = (palabras[0] if palabras else "UNIDAD")[:10].upper()
    cand, i = base, 2
    while cand in existentes:
        cand, i = f"{base}{i}", i + 1
    return cand


def _letra(usadas: set) -> str:
    for a in string.ascii_uppercase:
        if a not in usadas:
            return a
    i = 1
    while f"S{i}" in usadas:
        i += 1
    return f"S{i}"


def unidad_nueva(nombre: str, dep: str, prov: str, existentes) -> dict:
    dists = distritos(dep, prov)
    capital = dists.iloc[0]["distrito"] if len(dists) else ""
    # La capital de la provincia suele llamarse como ella: es el mejor punto de partida para la oficina
    cap = dists[dists["distrito"].map(normalizar) == normalizar(prov)]
    if len(cap):
        capital = cap.iloc[0]["distrito"]
    return {"id": nuevo_id(nombre, existentes), "nombre": _txt(nombre), "mineral": "", "departamento": dep,
            "provincia": prov, "centro_distrito": capital, "oficina_provincia": prov, "oficina_distrito": capital,
            "costo_dia_usd": 1_000_000, "costo_dia_nota": "", "fondo_social_anual_usd": 2_000_000,
            "sectores": {"A": {"nombre": "Sector 1", "relacionistas": []}}, "comunidades": []}


def completar(p: dict | None) -> dict:
    """Llena lo que falta (ids, valores por defecto) y escribe los lugares como en la referencia del INEI."""
    cfg = load_config()
    p = copy.deepcopy(p or {})
    demo = perfil_demo()
    p["empresa"] = _txt(p["empresa"]) if "empresa" in p else cfg.proyecto["empresa_demo"]
    ap = p.get("aprobacion") or {}
    niveles = ap.get("niveles") if ap.get("niveles") is not None else \
        [{"rol": n["rol"], "max_usd": n["max_usd"]} for n in cfg.decision["niveles"]]
    tope = _num(ap.get("tope_terreno_usd"))
    p["aprobacion"] = {"niveles": [{"rol": _txt(n.get("rol")), "max_usd": _num(n.get("max_usd"))} for n in niveles
                                   if _txt(n.get("rol")) or _num(n.get("max_usd")) is not None],
                       "tope_terreno_usd": float(cfg.decision["tope_terreno_usd"] if tope is None else tope)}
    p["controles"] = p.get("controles") or demo["controles"]
    p["acceso_horas_extra"] = p.get("acceso_horas_extra") or demo["acceso_horas_extra"]
    controles, accesos = list(p["controles"]), list(p["acceso_horas_extra"])

    ids_u: set[str] = set()
    ids_c: set[str] = set()
    minas = []
    for m in p.get("minas") or []:
        m = dict(m)
        mid = _txt(m.get("id")).upper()
        m["id"] = mid if mid and mid not in ids_u else nuevo_id(m.get("nombre"), ids_u)
        ids_u.add(m["id"])
        m["nombre"] = _txt(m.get("nombre"))
        m["mineral"] = _txt(m.get("mineral"))
        dep = m["departamento"] = _canon_dep(m.get("departamento"))
        prov = m["provincia"] = _canon_prov(dep, m.get("provincia"))
        m["centro_distrito"] = _canon_dist(dep, prov, m.get("centro_distrito"))
        oprov = m["oficina_provincia"] = _canon_prov(dep, m.get("oficina_provincia") or prov)
        m["oficina_distrito"] = _canon_dist(dep, oprov, m.get("oficina_distrito"))
        m["costo_dia_usd"] = float(_num(m.get("costo_dia_usd")) or 0)
        m["costo_dia_nota"] = _txt(m.get("costo_dia_nota"))
        m["fondo_social_anual_usd"] = float(_num(m.get("fondo_social_anual_usd")) or 0)
        sectores = {}
        for k, s in (m.get("sectores") or {}).items():
            k = _txt(k).upper() or _letra(set(sectores))
            if k in sectores:
                k = _letra(set(sectores))
            rel = s.get("relacionistas") or []
            sectores[k] = {"nombre": _txt(s.get("nombre")),
                           "relacionistas": separar_nombres(", ".join(rel) if isinstance(rel, list) else rel)}
        m["sectores"] = sectores
        coms = []
        sufijos = [int(x.rsplit("-", 1)[1]) for c in m.get("comunidades") or []
                   if re.fullmatch(rf"{re.escape(m['id'])}-\d+", x := _txt(c.get("id")).upper())]
        siguiente = max(sufijos, default=0) + 1
        for c in m.get("comunidades") or []:
            c = dict(c)
            cid = _txt(c.get("id")).upper()
            if not cid or cid in ids_c:
                while (cid := f"{m['id']}-{siguiente:02d}") in ids_c:
                    siguiente += 1
                siguiente += 1
            ids_c.add(cid)
            c["id"] = cid
            c["nombre"] = _txt(c.get("nombre"))
            c["tipo"] = _txt(c.get("tipo")) or "Comunidad campesina"
            cdep = _canon_dep(c.get("departamento") or dep)
            cprov = _canon_prov(cdep, c.get("provincia") or prov)
            c["departamento"] = cdep if normalizar(cdep) != normalizar(dep) else None
            c["provincia"] = cprov
            c["distrito"] = _canon_dist(cdep, cprov, c.get("distrito"))
            c["familias"] = int(_num(c.get("familias")) or 0)
            c["paros_24m"] = int(_num(c.get("paros_24m")) or 0)
            c["control"] = _txt(c.get("control")) or controles[-1]
            c["acceso"] = _txt(c.get("acceso")) or "trocha"
            c["sector"] = _txt(c.get("sector")).upper() or (next(iter(sectores)) if sectores else "")
            for k in ("dx", "dy"):
                c[k] = float(_num(c.get(k)) or 0.0)
            for k in ("lat", "lon"):
                c[k] = _num(c.get(k))
            # Si el control o el acceso vienen escritos de otra forma (minusculas, sin tildes), se corrigen
            c["control"] = next((x for x in controles if normalizar(x) == normalizar(c["control"])), c["control"])
            c["acceso"] = next((x for x in accesos if normalizar(x) == normalizar(c["acceso"])), c["acceso"])
            coms.append({k: v for k, v in c.items() if v is not None or k in ("lat", "lon")})
        m["comunidades"] = coms
        minas.append(m)
    p["minas"] = minas
    return p


def validar(p: dict) -> list[str]:
    """Lo que impide construir el territorio, en palabras. Lista vacia = todo bien."""
    e: list[str] = []
    if not p["empresa"]:
        e.append("Falta el nombre de la empresa.")

    niveles = p["aprobacion"]["niveles"]
    roles = [n["rol"] for n in niveles]
    if not niveles:
        e.append("Define al menos un nivel de aprobación.")
    if any(not r for r in roles):
        e.append("Cada nivel de aprobación necesita el cargo de quien decide.")
    if len({normalizar(r) for r in roles}) < len(roles):
        e.append("Hay cargos repetidos en los niveles de aprobación.")
    if any(normalizar(r) in ROLES_RESERVADOS for r in roles):
        e.append("'Ver todo' y 'Relacionista en terreno' ya existen: usa otro nombre para el nivel de aprobación.")
    montos = [n["max_usd"] for n in niveles]
    if montos and montos[-1] is not None:
        e.append("El último nivel de aprobación debe quedar sin tope (vacío): alguien tiene que poder aprobar "
                 "cualquier monto.")
    if any(x is None for x in montos[:-1]):
        e.append("Solo el último nivel de aprobación puede quedar sin tope.")
    topes = [x for x in montos[:-1] if x is not None]
    if any(x <= 0 for x in topes) or any(b <= a for a, b in zip(topes, topes[1:])):
        e.append("Los topes de aprobación deben ser mayores que cero e ir de menor a mayor.")
    if p["aprobacion"]["tope_terreno_usd"] < 0:
        e.append("El monto que el relacionista compromete en terreno no puede ser negativo.")

    minas = p["minas"]
    if not minas:
        e.append("Agrega al menos una unidad minera.")
    if len(minas) > MAX_UNIDADES:
        e.append(f"Como máximo {MAX_UNIDADES} unidades.")
    if sum(len(m["comunidades"]) for m in minas) > MAX_COMUNIDADES:
        e.append(f"Como máximo {MAX_COMUNIDADES} comunidades en total.")
    vistos_u, vistos_c = set(), {}
    for m in minas:
        n = m["nombre"] or m["id"]
        if not m["nombre"]:
            e.append(f"La unidad {m['id']} no tiene nombre.")
        elif normalizar(n) in vistos_u:
            e.append(f"Hay dos unidades con el nombre «{n}».")
        vistos_u.add(normalizar(n))
        dep, prov = m["departamento"], m["provincia"]
        if not distritos(dep).shape[0]:
            e.append(f"{n}: el departamento «{dep}» no existe.")
            continue
        if not distritos(dep, prov).shape[0]:
            e.append(f"{n}: la provincia «{prov}» no está en {dep.title()}.")
        for campo, pv, etiqueta in (("centro_distrito", prov, "de la operación"),
                                    ("oficina_distrito", m["oficina_provincia"], "de la oficina")):
            if buscar(dep, pv, m[campo]) is None:
                e.append(f"{n}: el distrito {etiqueta} «{m[campo] or '(vacío)'}» no está en {pv.title()}."
                         + sugerencia(dep, pv, m[campo]))
        if m["costo_dia_usd"] <= 0:
            e.append(f"{n}: falta el costo de un día de paralización.")
        if m["fondo_social_anual_usd"] < 0:
            e.append(f"{n}: el fondo social no puede ser negativo.")
        if not m["sectores"]:
            e.append(f"{n}: agrega al menos un sector con sus relacionistas.")
        nombres_s = [s["nombre"] for s in m["sectores"].values()]
        if any(not s for s in nombres_s):
            e.append(f"{n}: hay un sector sin nombre.")
        if len({normalizar(s) for s in nombres_s}) < len(nombres_s):
            e.append(f"{n}: hay sectores con el mismo nombre.")
        if m["sectores"] and not any(s["relacionistas"] for s in m["sectores"].values()):
            e.append(f"{n}: agrega al menos un relacionista (registra las peticiones en terreno).")
        if not m["comunidades"]:
            e.append(f"{n}: agrega al menos una comunidad.")
        for c in m["comunidades"]:
            cn = c["nombre"]
            if not cn:
                e.append(f"{n}: hay una comunidad sin nombre.")
                continue
            if normalizar(cn) in vistos_c:
                e.append(f"«{cn}» aparece dos veces (en {vistos_c[normalizar(cn)]} y en {n}): Chasqui la reconoce "
                         "por su nombre en los audios, así que debe ser única.")
            vistos_c[normalizar(cn)] = n
            cdep = c.get("departamento") or dep
            if buscar(cdep, c["provincia"], c["distrito"]) is None:
                e.append(f"{cn}: el distrito «{c['distrito'] or '(vacío)'}» no está en {c['provincia'].title()}, "
                         f"{cdep.title()}." + sugerencia(cdep, c["provincia"], c["distrito"]))
            if c["familias"] <= 0:
                e.append(f"{cn}: indica cuántas familias tiene.")
            if c["paros_24m"] < 0:
                e.append(f"{cn}: los paros de los últimos 24 meses no pueden ser negativos.")
            if c["control"] not in p["controles"]:
                e.append(f"{cn}: «{c['control']}» no es una opción de lo que controla la comunidad.")
            if c["sector"] not in m["sectores"]:
                e.append(f"{cn}: elige uno de los sectores de {n}.")
            if c["acceso"] not in p["acceso_horas_extra"]:
                e.append(f"{cn}: el acceso debe ser {', '.join(p['acceso_horas_extra'])}.")
            if (c.get("lat") is None) != (c.get("lon") is None):
                e.append(f"{cn}: si das coordenadas, pon latitud y longitud.")
            elif c.get("lat") is not None and not (PERU["lat"][0] <= c["lat"] <= PERU["lat"][1]
                                                   and PERU["lon"][0] <= c["lon"] <= PERU["lon"][1]):
                e.append(f"{cn}: las coordenadas ({c['lat']}, {c['lon']}) quedan fuera del Perú.")
    return e


# ------------------------------------------------------------------ construir el territorio
def linea_base(familias: int, pobreza: float | None, semilla: int) -> dict:
    """🧪 Indicadores sinteticos calibrados con la pobreza real del distrito.

    Una comunidad en un distrito con 60 % de pobreza parte con menos servicios que una en uno
    con 20 %. La empresa los reemplaza con su propia linea base cuando la tiene.
    """
    rng = np.random.default_rng(semilla)
    pob = 35.0 if pobreza is None or pd.isna(pobreza) else float(pobreza)
    agua = float(np.clip(100 - 0.95 * pob + rng.normal(0, 8), 15, 95))
    luz = float(np.clip(100 - 0.55 * pob + rng.normal(0, 6), 30, 99))
    senal = bool(rng.random() > (pob / 100) * 1.2)
    return {"agua_segura_pct": round(agua), "electricidad_pct": round(luz), "senal_4g": senal,
            "escolares": int(familias * rng.uniform(0.8, 1.1)),
            "jovenes_sin_estudios": int(familias * rng.uniform(0.15, 0.3)),
            "km_establecimiento_salud": round(float(rng.uniform(2, 28)), 1),
            "losa_deportiva": bool(rng.random() > 0.55),
            "local_comunal": bool(rng.random() > 0.4)}


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _ubicar(c: dict, d: pd.Series, repetidos: int) -> tuple[float, float]:
    """Coordenadas dadas por la empresa; si no, el centro del distrito (desplazado si hay varias ahi)."""
    if c.get("lat") is not None and c.get("lon") is not None:
        return float(c["lat"]), float(c["lon"])
    dx, dy = c.get("dx", 0.0), c.get("dy", 0.0)
    if not dx and not dy and repetidos:  # varias comunidades en el mismo distrito: no se tapan en el mapa
        ang = repetidos * 2.4
        dx, dy = 2.5 * math.cos(ang), 2.5 * math.sin(ang)
    lat = float(d["lat"]) + dy / 111.0
    lon = float(d["lon"]) + dx / (111.0 * math.cos(math.radians(lat)))
    return lat, lon


def puntos(p: dict) -> pd.DataFrame:
    """Unidades, oficinas y comunidades con sus coordenadas, para la vista previa del mapa."""
    filas = []
    for m in p["minas"]:
        dep = m["departamento"]
        for tipo, prov, dist in (("Operación", m["provincia"], m["centro_distrito"]),
                                 ("Oficina", m["oficina_provincia"], m["oficina_distrito"])):
            d = buscar(dep, prov, dist)
            if d is not None:
                filas.append({"tipo": tipo, "nombre": f"{m['nombre']} · {tipo.lower()}", "unidad": m["nombre"],
                              "lat": float(d["lat"]), "lon": float(d["lon"])})
        usados: dict[str, int] = {}
        for c in m["comunidades"]:
            d = buscar(c.get("departamento") or dep, c["provincia"], c["distrito"])
            if d is None:
                continue
            k = d.name
            lat, lon = _ubicar(c, d, usados.get(k, 0))
            usados[k] = usados.get(k, 0) + 1
            filas.append({"tipo": "Comunidad", "nombre": c["nombre"], "unidad": m["nombre"], "lat": lat, "lon": lon})
    return pd.DataFrame(filas, columns=["tipo", "nombre", "unidad", "lat", "lon"])


def _escribir(ruta: Path, texto: str | None = None, df: pd.DataFrame | None = None) -> None:
    """Escribe en un temporal y lo reemplaza: quien lee nunca ve un archivo a medias."""
    tmp = ruta.with_name(ruta.name + ".tmp")
    if df is not None:
        df.to_parquet(tmp, index=False)
    else:
        tmp.write_text(texto or "", encoding="utf-8")
    os.replace(tmp, ruta)


def construir(p: dict, destino: Path) -> dict:
    """Arma las tablas que lee la app (comunidades, unidades, mapa, empresa) en ``destino``."""
    p = completar(p)
    errores = validar(p)
    if errores:
        raise ValueError(" · ".join(errores[:5]))
    cfg = load_config()
    conf = _conflictos()["por_departamento"]
    vel, sin = float(cfg.personal["velocidad_kmh"]), float(cfg.personal["sinuosidad"])
    filas, minas, provs = [], [], set()
    for m in p["minas"]:
        dep, prov = m["departamento"], m["provincia"]
        cen = buscar(dep, prov, m["centro_distrito"])
        ofi = buscar(dep, m["oficina_provincia"], m["oficina_distrito"])
        provs |= {clave(dep, prov), clave(dep, m["oficina_provincia"])}
        cd = conf.get(clave(dep))
        minas.append({k: v for k, v in m.items() if k != "comunidades"} | {
            "lat": float(cen["lat"]), "lon": float(cen["lon"]),
            "oficina_lat": float(ofi["lat"]), "oficina_lon": float(ofi["lon"]),
            "conflictos_departamento": cd["conflictos"] if cd else None,
            "conflictos_activos": cd["activos"] if cd else None})
        usados: dict[str, int] = {}
        for c in m["comunidades"]:
            cdep = c.get("departamento") or dep
            d = buscar(cdep, c["provincia"], c["distrito"])
            provs.add(clave(cdep, c["provincia"]))
            lat, lon = _ubicar(c, d, usados.get(d.name, 0))
            usados[d.name] = usados.get(d.name, 0) + 1
            km = haversine_km(lat, lon, float(ofi["lat"]), float(ofi["lon"]))
            horas = km * sin / vel + float(p["acceso_horas_extra"].get(c["acceso"], 0.5))
            pobreza = None if pd.isna(d["pobreza_pct"]) else float(d["pobreza_pct"])
            cdc = conf.get(clave(cdep))
            fila = {
                "id": c["id"], "nombre": c["nombre"], "mina": m["id"], "mina_nombre": m["nombre"],
                "tipo": c["tipo"], "familias": int(c["familias"]), "control": c["control"],
                "fraccion_operacion": float(p["controles"][c["control"]]), "paros_24m": int(c["paros_24m"]),
                "sector": c["sector"], "sector_nombre": m["sectores"][c["sector"]]["nombre"],
                "acceso": c["acceso"], "departamento": cdep, "provincia": c["provincia"], "distrito": c["distrito"],
                "ubigeo": d["ubigeo"], "lat": round(lat, 5), "lon": round(lon, 5), "km_oficina": round(km, 1),
                "horas_viaje": round(horas, 2), "pobreza_pct": round(pobreza, 1) if pobreza is not None else None,
                "conflictos_departamento": cdc["conflictos"] if cdc else None,
            }
            fila |= linea_base(fila["familias"], pobreza, semilla=zlib.crc32(fila["id"].encode()))
            filas.append(fila)

    geo = {"type": "FeatureCollection",
           "features": [f for f in _geometria()["features"] if f["properties"]["clave_prov"] in provs]}
    mp = _meta_peru()
    meta = {"empresa": p["empresa"], "comunidades": len(filas), "minas": len(minas),
            "distritos_en_mapa": len(geo["features"]),
            "pobreza": mp.get("pobreza", {}), "defensoria": mp.get("defensoria", {}), "limites": mp.get("limites", {}),
            "fecha_corte": mp.get("fecha_corte"), "construido": datetime.now().isoformat(timespec="seconds")}
    empresa = {"nombre": p["empresa"], "aprobacion": p["aprobacion"]}

    destino.mkdir(parents=True, exist_ok=True)
    _escribir(destino / "comunidades.parquet", df=pd.DataFrame(filas))
    _escribir(destino / "distritos_zona.geojson", json.dumps(geo, ensure_ascii=False, separators=(",", ":")))
    _escribir(destino / "meta_territorio.json", json.dumps(meta, ensure_ascii=False, indent=2))
    _escribir(destino / "empresa.json", json.dumps(empresa, ensure_ascii=False, indent=2))
    # minas.json al final: es la marca de que el territorio esta completo (db.dir_territorio la mira)
    _escribir(destino / "minas.json", json.dumps(minas, ensure_ascii=False, indent=2))
    return meta


# ------------------------------------------------------------------ aplicar en la app
def huerfanas(p: dict) -> dict:
    """Peticiones y compromisos que quedarian sin su comunidad o su unidad si se aplica el perfil."""
    p = completar(p)
    ids_c = {c["id"] for m in p["minas"] for c in m["comunidades"]}
    ids_m = {m["id"] for m in p["minas"]}
    out = {}
    for tabla in ("peticiones", "compromisos"):
        df = db.consulta(f"SELECT mina, comunidad_id FROM {tabla}")
        out[tabla] = int((~df["comunidad_id"].isin(ids_c) | ~df["mina"].isin(ids_m)).sum()) if len(df) else 0
    return out


def para_guardar(p: dict) -> dict:
    """El perfil tal como se guarda en perfil.yaml (sin valores vacios que estorben al leerlo)."""
    p = completar(p)
    for m in p["minas"]:
        for c in m["comunidades"]:
            for k in ("lat", "lon", "departamento"):
                if c.get(k) is None:
                    c.pop(k, None)
            for k in ("dx", "dy"):
                if not c.get(k):
                    c.pop(k, None)
    return p


def aplicar(p: dict) -> dict:
    """Construye el territorio de la empresa y lo deja en uso para toda la app.

    Si alguna peticion o compromiso queda sin su comunidad (por ejemplo, al pasar del demo a
    una empresa real), la bandeja empieza vacia: datos de comunidades que no existen confunden.
    """
    p = completar(p)
    errores = validar(p)
    if errores:
        raise ValueError(errores[0])
    h = huerfanas(p)
    d = db.dir_empresa()
    meta = construir(p, d)
    _escribir(d / "perfil.yaml", yaml.safe_dump(para_guardar(p), allow_unicode=True, sort_keys=False))
    vaciada = bool(h["peticiones"] or h["compromisos"])
    if vaciada:
        db.vaciar()
    return meta | {"vaciada": vaciada, **h}


def volver_al_demo() -> None:
    """Borra la empresa propia y vuelve a la de demostracion con sus datos de ejemplo."""
    shutil.rmtree(db.dir_empresa(), ignore_errors=True)
    db.iniciar(forzar=True)


def firma(p: dict) -> str:
    """Huella del perfil para saber si hay cambios sin aplicar."""
    return json.dumps(para_guardar(p), sort_keys=True, ensure_ascii=False, default=str)


# ------------------------------------------------------------------ Excel
COLS_UNIDADES = {"id": "Código", "nombre": "Nombre", "mineral": "Mineral", "departamento": "Departamento",
                 "provincia": "Provincia", "centro_distrito": "Distrito de la operación",
                 "oficina_provincia": "Provincia de la oficina", "oficina_distrito": "Distrito de la oficina",
                 "costo_dia_usd": "Costo de un día de paralización (US$)",
                 "costo_dia_nota": "De dónde sale ese costo", "fondo_social_anual_usd": "Fondo social anual (US$)"}
COLS_COMUNIDADES = {"id": "Código", "unidad": "Unidad", "nombre": "Nombre", "tipo": "Tipo",
                    "departamento": "Departamento", "provincia": "Provincia", "distrito": "Distrito",
                    "familias": "Familias", "control": "Qué controla", "paros_24m": "Paros en los últimos 24 meses",
                    "sector": "Sector", "acceso": "Acceso", "lat": "Latitud", "lon": "Longitud"}
LEEME = [
    "Chasqui · empresa, unidades y comunidades",
    "",
    "1. Unidades: una fila por unidad minera. Departamento, provincia y distrito como en la hoja Distritos.",
    "2. Sectores: los sectores de cada unidad y sus relacionistas, separados por coma.",
    "3. Comunidades: una fila por comunidad. 'Unidad' y 'Sector' deben coincidir con las hojas anteriores.",
    "   Latitud y longitud son opcionales: si están vacías, la comunidad se ubica en el centro de su distrito.",
    "4. Aprobación: quién decide según el monto. El último nivel va sin tope.",
    "5. Súbelo en Chasqui > Mi empresa > Cargar desde Excel, revisa y aplica.",
    "",
    "Deja vacía la columna Código en las filas nuevas: Chasqui la completa.",
]


def a_excel(p: dict) -> bytes:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    p = completar(p)
    nombre_u = {m["id"]: m["nombre"] for m in p["minas"]}
    empresa = pd.DataFrame([{"Campo": "Nombre de la empresa", "Valor": p["empresa"]},
                            {"Campo": "El relacionista compromete en terreno hasta (US$)",
                             "Valor": p["aprobacion"]["tope_terreno_usd"]}])
    aprob = pd.DataFrame([{"Quién decide": n["rol"], "Aprueba hasta (US$)": n["max_usd"]}
                          for n in p["aprobacion"]["niveles"]], columns=["Quién decide", "Aprueba hasta (US$)"])
    unidades = pd.DataFrame([{v: m.get(k) for k, v in COLS_UNIDADES.items()} for m in p["minas"]],
                            columns=list(COLS_UNIDADES.values()))
    sectores = pd.DataFrame([{"Unidad": m["nombre"], "Sector": s["nombre"],
                              "Relacionistas (separados por coma)": ", ".join(s["relacionistas"])}
                             for m in p["minas"] for s in m["sectores"].values()],
                            columns=["Unidad", "Sector", "Relacionistas (separados por coma)"])
    coms = []
    for m in p["minas"]:
        for c in m["comunidades"]:
            fila = {k: c.get(k) for k in COLS_COMUNIDADES}
            fila["unidad"] = nombre_u[m["id"]]
            fila["departamento"] = c.get("departamento") or m["departamento"]
            fila["sector"] = m["sectores"].get(c["sector"], {}).get("nombre", c["sector"])
            coms.append({COLS_COMUNIDADES[k]: v for k, v in fila.items()})
    comunidades = pd.DataFrame(coms, columns=list(COLS_COMUNIDADES.values()))
    listas = pd.DataFrame({"Tipo de comunidad": pd.Series(TIPOS_COMUNIDAD),
                           "Qué controla": pd.Series(list(p["controles"])),
                           "Acceso": pd.Series(list(p["acceso_horas_extra"])),
                           "Departamento": pd.Series(departamentos())})
    ref = referencia()
    dist = ref.sort_values(["_dep", "_prov", "distrito"])[["departamento", "provincia", "distrito", "ubigeo",
                                                           "pobreza_pct"]]
    dist.columns = ["Departamento", "Provincia", "Distrito", "Ubigeo", "Pobreza monetaria (%) · INEI"]

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame({"Chasqui": LEEME}).to_excel(w, sheet_name="Léeme", index=False, header=False)
        hojas = {"Empresa": empresa, "Aprobación": aprob, "Unidades": unidades, "Sectores": sectores,
                 "Comunidades": comunidades, "Listas": listas, "Distritos": dist}
        for nombre, df in hojas.items():
            df.to_excel(w, sheet_name=nombre, index=False)
        wb = w.book
        wb["Léeme"]["A1"].font = Font(bold=True, size=13)
        wb["Léeme"].column_dimensions["A"].width = 110
        cabecera = PatternFill("solid", fgColor="F3EFE8")
        for nombre, df in hojas.items():
            ws = wb[nombre]
            ws.freeze_panes = "A2"
            for j, col in enumerate(df.columns, start=1):
                celda = ws.cell(row=1, column=j)
                celda.font, celda.fill = Font(bold=True), cabecera
                celda.alignment = Alignment(wrap_text=True, vertical="top")
                largo = max([len(str(col))] + [len(str(x)) for x in df[col].head(200) if x is not None])
                ws.column_dimensions[get_column_letter(j)].width = min(max(12, largo + 2), 48)
        ws = wb["Comunidades"]
        for col, rango in (("D", "Listas!$A$2:$A$9"), ("I", f"Listas!$B$2:$B${len(p['controles']) + 1}"),
                           ("L", f"Listas!$C$2:$C${len(p['acceso_horas_extra']) + 1}"),
                           ("E", f"Listas!$D$2:$D${len(departamentos()) + 1}")):
            dv = DataValidation(type="list", formula1=rango, allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}2:{col}1000")
        ws = wb["Unidades"]
        dv = DataValidation(type="list", formula1=f"Listas!$D$2:$D${len(departamentos()) + 1}", allow_blank=True)
        ws.add_data_validation(dv)
        dv.add("D2:D200")
        for hoja, col in (("Unidades", ("I", "K")), ("Aprobación", ("B",)), ("Empresa", ())):
            for c in col:
                for fila in wb[hoja][f"{c}2:{c}400"]:
                    fila[0].number_format = '#,##0'
        wb["Empresa"]["B3"].number_format = '#,##0'
    return buf.getvalue()


def _hoja(hojas: dict, nombre: str) -> pd.DataFrame | None:
    for k, v in hojas.items():
        if normalizar(k).startswith(normalizar(nombre)):
            return v
    return None


def _col(df: pd.DataFrame, *nombres) -> str | None:
    for n in nombres:
        for c in df.columns:
            if normalizar(c).startswith(normalizar(n)):
                return c
    return None


def de_excel(contenido: bytes) -> tuple[dict | None, list[str]]:
    """Lee el Excel de la empresa. Devuelve (perfil, avisos); perfil None si no se pudo leer."""
    try:
        hojas = pd.read_excel(io.BytesIO(contenido), sheet_name=None, dtype=object)
    except Exception:  # noqa: BLE001 - cualquier archivo que no sea un Excel valido
        return None, ["No pude leer el archivo. Sube el Excel (.xlsx) que descargaste de esta página."]
    faltan = [h for h in ("Unidades", "Sectores", "Comunidades") if _hoja(hojas, h) is None]
    if faltan:
        return None, [f"Al Excel le falta la hoja {', '.join(faltan)}. Usa la plantilla que se descarga aquí."]

    p: dict = {"empresa": "", "minas": []}
    emp = _hoja(hojas, "Empresa")
    if emp is not None and len(emp.columns) >= 2:
        for _, r in emp.iterrows():
            campo = normalizar(r.iloc[0])
            if campo.startswith("nombre"):
                p["empresa"] = _txt(r.iloc[1])
            elif "terreno" in campo:
                p.setdefault("aprobacion", {})["tope_terreno_usd"] = _num(r.iloc[1])
    ap = _hoja(hojas, "Aprob")
    if ap is not None and _col(ap, "Quién"):
        cr, cm = _col(ap, "Quién"), _col(ap, "Aprueba", "Hasta")
        p.setdefault("aprobacion", {})["niveles"] = [
            {"rol": _txt(r[cr]), "max_usd": _num(r[cm]) if cm else None} for _, r in ap.iterrows() if _txt(r[cr])]

    avisos: list[str] = []
    u = _hoja(hojas, "Unidades")
    cols = {k: _col(u, v.split(" (")[0]) for k, v in COLS_UNIDADES.items()}
    cols["provincia"] = next((c for c in u.columns if normalizar(c) == "provincia"), cols["provincia"])
    cols["oficina_provincia"] = _col(u, "Provincia de la oficina")
    ref_u: dict[str, dict] = {}
    for _, r in u.iterrows():
        if not cols["nombre"] or not _txt(r[cols["nombre"]]):
            continue
        m = {k: (r[c] if c else None) for k, c in cols.items()}
        m["id"] = _txt(m.get("id")).upper() or nuevo_id(m["nombre"], {x["id"] for x in p["minas"]})
        m["sectores"], m["comunidades"] = {}, []
        p["minas"].append(m)
        ref_u[normalizar(m["id"])] = ref_u[normalizar(m["nombre"])] = m
    if not p["minas"]:
        return None, ["La hoja Unidades está vacía: agrega al menos una unidad minera."]

    def unidad(v) -> dict | None:
        return ref_u.get(normalizar(v)) or (p["minas"][0] if len(p["minas"]) == 1 and not _txt(v) else None)

    s = _hoja(hojas, "Sectores")
    cu, cs, cr = _col(s, "Unidad"), _col(s, "Sector"), _col(s, "Relacionista")
    for _, r in s.iterrows():
        if not cs or not _txt(r[cs]):
            continue
        m = unidad(r[cu] if cu else None)
        if m is None:
            avisos.append(f"Sectores: la unidad «{_txt(r[cu])}» no está en la hoja Unidades.")
            continue
        m["sectores"][_letra(set(m["sectores"]))] = {"nombre": _txt(r[cs]),
                                                      "relacionistas": separar_nombres(r[cr] if cr else "")}

    c = _hoja(hojas, "Comunidades")
    cc = {k: _col(c, v) for k, v in COLS_COMUNIDADES.items()}
    cc["paros_24m"] = _col(c, "Paros")
    for _, r in c.iterrows():
        if not cc["nombre"] or not _txt(r[cc["nombre"]]):
            continue
        val = {k: (r[col] if col else None) for k, col in cc.items()}
        m = unidad(val.pop("unidad"))
        if m is None:
            avisos.append(f"Comunidades: «{_txt(val['nombre'])}» tiene una unidad que no está en la hoja Unidades.")
            continue
        sector = next((k for k, x in m["sectores"].items() if normalizar(x["nombre"]) == normalizar(val["sector"])),
                      None)
        if sector is None and _txt(val["sector"]):
            avisos.append(f"Comunidades: el sector «{_txt(val['sector'])}» de «{_txt(val['nombre'])}» no está en la "
                          f"hoja Sectores para {m['nombre']}.")
        val["sector"] = sector or ""
        if normalizar(val.get("departamento")) == normalizar(m.get("departamento")):
            val["departamento"] = None
        m["comunidades"].append(val)
    p = completar(p)
    return p, avisos + validar(p)
