"""
Territorio: la referencia de todos los distritos del Peru y el territorio del demo.

    python pipeline/territorio.py

1. **Referencia nacional** (con ella se configura cualquier empresa desde la app, sin internet):

   - ``distritos_peru.parquet``: los 1,873 distritos con su ubigeo, su pobreza monetaria
     (INEI, dataset ``aquiro1994/ds-python-up`` en Hugging Face) y su centroide. ✅ Real.
   - ``distritos_peru.geojson``: limites distritales simplificados (INEI) con la pobreza,
     para el mapa. ✅ Real.
   - ``conflictos_departamento.json``: conflictos sociales por departamento del reporte de
     la Defensoria del Pueblo, ya leido por Garita en este repositorio. ✅ Real.

2. **Territorio del demo**: ``data/manual/territorio.yaml`` (empresa, unidades, comunidades y
   relacionistas 🧪 ficticios en distritos reales), construido con ``motor/territorio.py``,
   el mismo codigo que arma el territorio de una empresa real.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor import territorio  # noqa: E402
from motor.config import Config, configurar_logging, load_config  # noqa: E402
from pipeline.comun import Cliente  # noqa: E402

log = configurar_logging("chasqui.territorio")
GARITA = RAIZ.parent / "data" / "processed"
HF_REPO = "aquiro1994/ds-python-up"
HF_POBREZA = "_data/Folium/Poverty.csv"
URL_DISTRITOS = ("https://raw.githubusercontent.com/d2cml-ai/Data-Science-Python/main/sessions/"
                 "06-geoespacial/lab/Data/peru_distrital_simple.geojson")


# ===== HERRAMIENTA 09 · Hugging Face Hub =====
# --- 09.1 Datos: la pobreza distrital del INEI, con cache local
def pobreza_distrital(cfg: Config) -> pd.DataFrame:
    from huggingface_hub import hf_hub_download

    ruta = hf_hub_download(HF_REPO, HF_POBREZA, repo_type="dataset", local_dir=cfg.raw_dir / "hf")
    p = pd.read_csv(ruta, encoding="utf-8-sig")
    for c in ("DEPARTAMENTO", "PROVINCIA", "DISTRITO"):
        p[c] = p[c].astype(str).str.strip()
    p["clave"] = [territorio.clave(a, b, c) for a, b, c in zip(p["DEPARTAMENTO"], p["PROVINCIA"], p["DISTRITO"])]
    p["ubigeo"] = p["UBIGEO1"].astype(int).astype(str).str.zfill(6)
    return p.rename(columns={"DEPARTAMENTO": "departamento", "PROVINCIA": "provincia", "DISTRITO": "distrito",
                             "POVERTY_RATE": "pobreza_pct"})[
        ["clave", "ubigeo", "departamento", "provincia", "distrito", "pobreza_pct"]]


# ===== HERRAMIENTA 06 · Geoespacial =====
# --- 06.1 Capa: limites distritales de todo el pais, livianos y con la pobreza
def _redondear(geom: dict, dec: int = 4) -> dict:
    """Coordenadas a 4 decimales (~11 m): el GeoJSON pesa la mitad y el mapa se ve igual."""
    def r(c):
        return [r(x) for x in c] if isinstance(c[0], list) else [round(c[0], dec), round(c[1], dec)]
    return {"type": geom["type"], "coordinates": r(geom["coordinates"])}


def _centroide(geom: dict) -> tuple[float, float]:
    """Promedio de los vertices del anillo exterior (del poligono mas grande): basta para ubicar."""
    coords = geom["coordinates"]
    anillo = coords[0] if geom["type"] == "Polygon" else max((p[0] for p in coords), key=len)
    return float(np.mean([c[1] for c in anillo])), float(np.mean([c[0] for c in anillo]))


def referencia_nacional(cfg: Config) -> dict:
    pob = pobreza_distrital(cfg)
    destino = cfg.raw_dir / "peru_distrital_simple.geojson"
    Cliente(cfg).descargar(URL_DISTRITOS, destino)
    g = json.loads(destino.read_text(encoding="utf-8"))

    por_clave = pob.set_index("clave")
    por_ubigeo = pob.set_index("ubigeo")["clave"].to_dict()
    feats, centros = [], {}
    for f in g["features"]:
        if not f.get("geometry"):
            continue
        p = f["properties"]
        k = territorio.clave(p["NOMBDEP"], p["NOMBPROV"], p["NOMBDIST"])
        if k not in por_clave.index:  # nombre distinto entre fuentes: se empareja por ubigeo
            k = por_ubigeo.get(str(p["IDDIST"]).zfill(6), k)
        geom = _redondear(f["geometry"])
        centros[k] = _centroide(geom)
        fila = por_clave.loc[k] if k in por_clave.index else None
        pobreza = None if fila is None or pd.isna(fila["pobreza_pct"]) else round(float(fila["pobreza_pct"]), 1)
        feats.append({"type": "Feature", "geometry": geom, "properties": {
            "departamento": fila["departamento"] if fila is not None else p["NOMBDEP"],
            "provincia": fila["provincia"] if fila is not None else p["NOMBPROV"],
            "distrito": fila["distrito"] if fila is not None else p["NOMBDIST"],
            "ubigeo": str(p["IDDIST"]).zfill(6), "pobreza_pct": pobreza,
            "clave_prov": territorio.clave(p["NOMBDEP"], p["NOMBPROV"])}})

    ref = pob.copy()
    ref["lat"] = ref["clave"].map(lambda k: centros.get(k, (np.nan, np.nan))[0])
    ref["lon"] = ref["clave"].map(lambda k: centros.get(k, (np.nan, np.nan))[1])
    ref["con_limites"] = ref["lat"].notna()
    # Distritos nuevos o sin poligono: se ubican en el centro de su provincia
    ref["clave_prov"] = [territorio.clave(a, b) for a, b in zip(ref["departamento"], ref["provincia"])]
    for c in ("lat", "lon"):
        ref[c] = ref[c].fillna(ref.groupby("clave_prov")[c].transform("mean"))
    ref = ref.dropna(subset=["lat", "lon"]).drop(columns="clave_prov")

    conf = pd.read_parquet(GARITA / "conflictos_departamento.parquet")
    meta_garita = json.loads((GARITA / "metadatos.json").read_text(encoding="utf-8"))
    conflictos = {"por_departamento": {territorio.clave(r.departamento): {"conflictos": int(r.conflictos),
                                                                         "activos": int(r.activos)}
                                       for r in conf.itertuples()},
                  "defensoria": meta_garita.get("defensoria", {})}

    out = cfg.processed_dir
    ref.to_parquet(out / "distritos_peru.parquet", index=False)
    (out / "distritos_peru.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    (out / "conflictos_departamento.json").write_text(json.dumps(conflictos, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
    meta = {
        "distritos": int(len(ref)), "distritos_con_limites": int(ref["con_limites"].sum()),
        "pobreza": {"fuente": "INEI · pobreza monetaria distrital",
                    "url": f"https://huggingface.co/datasets/{HF_REPO}/blob/main/{HF_POBREZA}", "tipo_dato": "fuente"},
        "defensoria": conflictos["defensoria"] | {"tipo_dato": "fuente"},
        "limites": {"fuente": "Límites distritales simplificados (INEI)", "url": URL_DISTRITOS, "tipo_dato": "fuente"},
        "fecha_corte": date.today().isoformat(),
    }
    (out / "meta_peru.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Referencia nacional: %d distritos (%d con limites)", len(ref), int(ref["con_limites"].sum()))
    return meta


def ejecutar(cfg: Config | None = None) -> dict:
    cfg = cfg or load_config()
    referencia_nacional(cfg)
    territorio.limpiar_caches()
    meta = territorio.construir(territorio.perfil_demo(), cfg.processed_dir)
    log.info("Territorio del demo: %d comunidades en %d unidades; %d distritos en el mapa",
             meta["comunidades"], meta["minas"], meta["distritos_en_mapa"])
    return meta


if __name__ == "__main__":
    ejecutar()
