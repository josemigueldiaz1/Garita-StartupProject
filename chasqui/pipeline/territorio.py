"""
Territorio del demo: unidades mineras y comunidades (ficticias) en distritos reales.

    python pipeline/territorio.py

Une cuatro fuentes:

1. ``data/manual/territorio.yaml``: la empresa, sus tres unidades, las comunidades y los
   relacionistas. 🧪 Todo ficticio, pero cada comunidad esta en un distrito real.
2. Pobreza monetaria por distrito del INEI, tomada del dataset del curso en Hugging Face
   (``aquiro1994/ds-python-up``, el mismo de la sesion 06). ✅ Real.
3. Conflictos sociales por departamento del reporte de la Defensoria del Pueblo, ya leido
   por Garita en este mismo repositorio (``../data/processed``). ✅ Real.
4. Limites distritales simplificados de la sesion 06 (GitHub del curso). ✅ Real.

Los indicadores de linea base de cada comunidad (acceso a agua, luz, senal 4G) son
🧪 sinteticos, pero se calibran con la pobreza real del distrito: una comunidad en un
distrito con 60 % de pobreza parte con menos servicios que una en uno con 20 %.
"""

from __future__ import annotations

import json
import math
import sys
import zlib
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor.config import Config, configurar_logging, load_config  # noqa: E402
from motor.texto import normalizar  # noqa: E402
from pipeline.comun import Cliente  # noqa: E402

log = configurar_logging("chasqui.territorio")
GARITA = RAIZ.parent / "data" / "processed"
HF_REPO = "aquiro1994/ds-python-up"
HF_POBREZA = "_data/Folium/Poverty.csv"
URL_DISTRITOS = ("https://raw.githubusercontent.com/d2cml-ai/Data-Science-Python/main/sessions/"
                 "06-geoespacial/lab/Data/peru_distrital_simple.geojson")


def _clave(dep, prov, dist) -> str:
    return "|".join(normalizar(x).upper() for x in (dep, prov, dist))


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ===== HERRAMIENTA 09 · Hugging Face Hub =====
# --- 09.1 Datos: la pobreza distrital del dataset del curso, con cache local
def pobreza_distrital(cfg: Config) -> pd.DataFrame:
    from huggingface_hub import hf_hub_download

    ruta = hf_hub_download(HF_REPO, HF_POBREZA, repo_type="dataset", local_dir=cfg.raw_dir / "hf")
    p = pd.read_csv(ruta, encoding="utf-8-sig")
    p["clave"] = [_clave(a, b, c) for a, b, c in zip(p["DEPARTAMENTO"], p["PROVINCIA"], p["DISTRITO"])]
    return p.rename(columns={"UBIGEO1": "ubigeo", "POVERTY_RATE": "pobreza_pct"})[["clave", "ubigeo", "pobreza_pct"]]


# ===== HERRAMIENTA 06 · Geoespacial =====
# --- 06.1 Capa: distritos de las provincias del demo con su pobreza, en GeoJSON liviano
def distritos_zona(cfg: Config, provincias: set[tuple[str, str]], pobreza: pd.DataFrame) -> dict:
    destino = cfg.raw_dir / "peru_distrital_simple.geojson"
    Cliente(cfg).descargar(URL_DISTRITOS, destino)
    g = json.loads(destino.read_text(encoding="utf-8"))
    pob = pobreza.set_index("clave")["pobreza_pct"].to_dict()
    feats = []
    for f in g["features"]:
        p = f["properties"]
        if (normalizar(p["NOMBDEP"]).upper(), normalizar(p["NOMBPROV"]).upper()) not in provincias:
            continue
        clave = _clave(p["NOMBDEP"], p["NOMBPROV"], p["NOMBDIST"])
        feats.append({"type": "Feature", "geometry": _redondear(f["geometry"]),
                      "properties": {"departamento": p["NOMBDEP"], "provincia": p["NOMBPROV"],
                                     "distrito": p["NOMBDIST"], "ubigeo": p["IDDIST"],
                                     "pobreza_pct": round(float(pob.get(clave, np.nan)), 1)
                                     if not pd.isna(pob.get(clave, np.nan)) else None}})
    return {"type": "FeatureCollection", "features": feats}


def _redondear(geom: dict, dec: int = 4) -> dict:
    """Coordenadas a 4 decimales (~11 m): el GeoJSON pesa la mitad y el mapa se ve igual."""
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], list) else [round(c[0], dec), round(c[1], dec)]
    return {"type": geom["type"], "coordinates": r(geom["coordinates"])}


def centroides(geo: dict) -> pd.DataFrame:
    """Centroide de cada distrito (promedio de vertices del anillo exterior: basta para ubicar)."""
    filas = []
    for f in geo["features"]:
        coords = f["geometry"]["coordinates"]
        anillo = coords[0] if f["geometry"]["type"] == "Polygon" else max((p[0] for p in coords), key=len)
        lon = float(np.mean([c[0] for c in anillo]))
        lat = float(np.mean([c[1] for c in anillo]))
        p = f["properties"]
        filas.append({"clave": _clave(p["departamento"], p["provincia"], p["distrito"]),
                      "distrito": p["distrito"], "lat": lat, "lon": lon})
    return pd.DataFrame(filas)


def linea_base(familias: int, pobreza: float, semilla: int) -> dict:
    """🧪 Indicadores sinteticos calibrados con la pobreza real del distrito."""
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


def ejecutar(cfg: Config | None = None) -> dict:
    cfg = cfg or load_config()
    t = yaml.safe_load((cfg.manual_dir / "territorio.yaml").read_text(encoding="utf-8"))
    pobreza = pobreza_distrital(cfg)
    provincias = {(m["departamento"], m["provincia"]) for m in t["minas"]}
    geo = distritos_zona(cfg, provincias, pobreza)
    cen = centroides(geo).set_index("clave")
    pob = pobreza.set_index("clave")

    # Conflictos oficiales por departamento (Defensoria, leidos por Garita)
    conf = pd.read_parquet(GARITA / "conflictos_departamento.parquet").set_index("departamento")
    meta_garita = json.loads((GARITA / "metadatos.json").read_text(encoding="utf-8"))
    defensoria = meta_garita.get("defensoria", {})

    vel = float(cfg.personal["velocidad_kmh"])
    sin = float(cfg.personal["sinuosidad"])
    filas, minas = [], []
    for m in t["minas"]:
        dep, prov = m["departamento"], m["provincia"]
        c_centro = cen.loc[_clave(dep, prov, m["centro_distrito"])]
        c_ofi = cen.loc[_clave(dep, prov, m["oficina_distrito"])]
        cd = conf.loc[dep] if dep in conf.index else None
        minas.append({k: v for k, v in m.items() if k != "comunidades"} | {
            "lat": float(c_centro["lat"]), "lon": float(c_centro["lon"]),
            "oficina_lat": float(c_ofi["lat"]), "oficina_lon": float(c_ofi["lon"]),
            "conflictos_departamento": int(cd["conflictos"]) if cd is not None else None,
            "conflictos_activos": int(cd["activos"]) if cd is not None else None})
        for i, c in enumerate(m["comunidades"]):
            clave = _clave(dep, prov, c["distrito"])
            base = cen.loc[clave]
            # dx, dy en km desde el centroide del distrito (1 grado ~ 111 km)
            lat = float(base["lat"]) + c.get("dy", 0) / 111.0
            lon = float(base["lon"]) + c.get("dx", 0) / (111.0 * math.cos(math.radians(lat)))
            km_recta = haversine_km(lat, lon, float(c_ofi["lat"]), float(c_ofi["lon"]))
            horas = km_recta * sin / vel + t["acceso_horas_extra"].get(c.get("acceso", "trocha"), 0.5)
            pobreza_pct = float(pob.loc[clave, "pobreza_pct"]) if clave in pob.index else None
            fila = {
                "id": f"{m['id']}-{i + 1:02d}", "nombre": c["nombre"], "mina": m["id"], "mina_nombre": m["nombre"],
                "tipo": c["tipo"], "familias": int(c["familias"]), "control": c["control"],
                "fraccion_operacion": float(t["controles"][c["control"]]), "paros_24m": int(c["paros_24m"]),
                "sector": c["sector"], "sector_nombre": m["sectores"][c["sector"]]["nombre"],
                "acceso": c.get("acceso", "trocha"), "departamento": dep, "provincia": prov,
                "distrito": c["distrito"], "ubigeo": str(int(pob.loc[clave, "ubigeo"])).zfill(6)
                if clave in pob.index else None,
                "lat": round(lat, 5), "lon": round(lon, 5), "km_oficina": round(km_recta, 1),
                "horas_viaje": round(horas, 2), "pobreza_pct": round(pobreza_pct, 1) if pobreza_pct else None,
                "conflictos_departamento": int(cd["conflictos"]) if cd is not None else None,
            }
            fila |= linea_base(fila["familias"], pobreza_pct, semilla=zlib.crc32(fila["id"].encode()))
            filas.append(fila)

    com = pd.DataFrame(filas)
    com.to_parquet(cfg.processed_dir / "comunidades.parquet", index=False)
    (cfg.processed_dir / "minas.json").write_text(json.dumps(minas, ensure_ascii=False, indent=2), encoding="utf-8")
    (cfg.processed_dir / "distritos_zona.geojson").write_text(json.dumps(geo, ensure_ascii=False), encoding="utf-8")
    meta = {
        "comunidades": int(len(com)), "minas": len(minas), "distritos_en_mapa": len(geo["features"]),
        "pobreza": {"fuente": "INEI · pobreza monetaria distrital (dataset del curso, sesión 06)",
                    "url": f"https://huggingface.co/datasets/{HF_REPO}/blob/main/{HF_POBREZA}",
                    "tipo_dato": "fuente"},
        "defensoria": defensoria | {"tipo_dato": "fuente"},
        "limites": {"fuente": "Límites distritales simplificados (sesión 06 del curso)", "url": URL_DISTRITOS,
                    "tipo_dato": "fuente"},
        "fecha_corte": date.today().isoformat(),
    }
    (cfg.processed_dir / "meta_territorio.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                            encoding="utf-8")
    log.info("Territorio listo: %d comunidades en %d minas; %d distritos en el mapa",
             len(com), len(minas), len(geo["features"]))
    return meta


if __name__ == "__main__":
    ejecutar()
