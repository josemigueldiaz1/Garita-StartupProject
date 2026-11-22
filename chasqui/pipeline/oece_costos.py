"""
Costo real de las obras que piden las comunidades, leido de los contratos del Estado.

    python pipeline/oece_costos.py            # 12 meses de la API OCDS del OECE (~120 MB, con cache)

**La idea (la misma de Garita, aplicada a otra pregunta).** Cuando una comunidad pide
"un coliseo" o "agua potable", el gerente no sabe cuanto cuesta y pide cotizaciones:
eso solo ya toma semanas. Pero el Estado contrata cada mes cientos de obras iguales
(losas deportivas, coliseos, sistemas de agua, postas, caminos vecinales) y publica el
monto de cada contrato. Chasqui lee 12 meses de esos contratos, clasifica cada obra en
una solucion del catalogo y calcula la mediana y el rango tipico. Asi el costo de una
solucion se conoce el mismo dia en que llega la peticion.

Reutiliza la descarga de garita/oece.py (mismo endpoint `/files`, un ZIP por mes con
los CSV de los compiled releases). Lo nuevo es el clasificador de obras por tipo.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor.config import Config, configurar_logging, load_config  # noqa: E402
from motor.texto import normalizar  # noqa: E402
from pipeline.comun import Cliente  # noqa: E402

log = configurar_logging("chasqui.oece")

# Tipo de obra -> patron sobre la descripcion normalizada (sin tildes, minusculas).
# El orden importa: la primera regla que calza gana. Los nombres siguen la
# nomenclatura de Invierte.pe ("servicio de practica deportiva", "transitabilidad vial
# interurbana"), que es como las entidades titulan sus obras.
TIPOS_OBRA: list[tuple[str, str, str | None]] = [
    # (tipo, patron, exclusion)
    # Pistas primero: "movilidad urbana en la calle hacia el coliseo" es una pista, no un coliseo.
    ("pistas", r"movilidad urbana|transitabilidad vehicular y peatonal|pistas y veredas|transitabilidad peatonal",
     None),
    ("coliseo", r"coliseo|polideportiv", None),
    ("grass", r"grass|gras sintetic|cesped sintetic|cesped artificial", None),
    ("parque", r"juegos infantiles|espacios? publicos?|\bparque\b|plaza principal|plazuela|servicio de recreacion",
     r"practica deportiva"),
    ("losa", r"losa (deportiva|multiuso|multideportiva|recreativa)|loza deportiva|practica deportiva|campo deportivo|"
             r"estadio", None),
    ("salud", r"puesto de salud|centro de salud|atencion de salud|servicios de salud|establecimiento de salud|"
              r"centro medico", r"hospital"),
    ("educacion", r"servicio de educacion|institucion educativa|educacion (inicial|primaria|secundaria|basica)|"
                  r"\baulas?\b|colegio", r"universid|instituto superior"),
    ("agua", r"agua potable|saneamiento basico|saneamiento rural|servicio de saneamiento|alcantarillado",
     r"riego|pluvial"),
    ("riego", r"riego|reservorio|irrigacion|canal de (irrigacion|riego)|qocha|cosecha de agua", None),
    ("electrificacion", r"energia electrica|electrificacion|redes? de distribucion|sistema de utilizacion|"
                        r"electrico rural|alumbrado publico", None),
    ("puente", r"\bpuente\b|pontones?", None),
    ("camino", r"transitabilidad vial interurbana|camino vecinal|via vecinal|trocha carrozable|carretera vecinal",
     None),
    ("local_comunal", r"local comunal|salon comunal|usos multiples|casa comunal|centro comunal|local social", None),
    ("vivienda", r"vivienda rural|mejoramiento de vivienda|modulo de vivienda", r"asociacion de vivienda"),
]


def _col(df: pd.DataFrame, *fragmentos: str) -> str:
    for c in df.columns:
        nc = normalizar(c)
        if all(normalizar(f) in nc for f in fragmentos):
            return c
    raise KeyError(f"No hay columna con {fragmentos}")


def clasificar_obra(texto: str) -> str | None:
    t = normalizar(texto)
    for tipo, patron, exclusion in TIPOS_OBRA:
        if re.search(patron, t) and not (exclusion and re.search(exclusion, t)):
            return tipo
    return None


# ===== HERRAMIENTA 03 · Scraping y APIs =====
# --- 03.1 Descarga: catalogo de meses y ZIP mensual de la API OCDS del OECE
def descargar_meses(cfg: Config, cli: Cliente) -> list[Path]:
    o = cfg.oece
    d = cli.get(f"{o['api_base']}/files", params={"page": 1, "paginateBy": 60},
                headers={"Accept": "application/json"}).json()
    catalogo = {(r["year"], r["month"]): r["files"] for r in d.get("results", [])
                if r.get("source") == o["fuente"]}
    rutas = []
    for m in o["meses"]:
        clave = (str(m["anio"]), m["mes"])
        if clave not in catalogo:
            raise RuntimeError(f"El mes {clave} no esta en el catalogo del OECE.")
        destino = cfg.raw_dir / "oece" / f"{clave[0]}-{clave[1]}_{o['formato']}.zip"
        existia = destino.exists()
        cli.descargar(catalogo[clave][o["formato"]], destino)
        log.info("  %s-%s %s (%.1f MB)", *clave, "en cache" if existia else "descargado",
                 destino.stat().st_size / 1e6)
        rutas.append(destino)
    return rutas


# --- 03.2 Lectura: una fila por obra con su monto contratado y el departamento
def obras_del_mes(zip_path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as zf:
        reg = pd.read_csv(zf.open("Registros.csv"), dtype=str, low_memory=False)
        con = pd.read_csv(zf.open("Ent_Contratos.csv"), dtype=str, low_memory=False)
        par = pd.read_csv(zf.open("Ent_PartesInvolucradas.csv"), dtype=str, low_memory=False)
    OCID = "Open Contracting ID"
    c_cat = _col(reg, "Licitacion:Categoria principal")
    obras = reg[reg[c_cat] == "works"].copy()
    if obras.empty:
        return pd.DataFrame()
    c_des = _col(reg, "Licitacion:Descripcion de la licitacion")
    c_proy = _col(reg, "Presupuesto:Titulo del Proyecto")
    texto = obras[c_des].fillna("") + " | " + obras[c_proy].fillna("")
    obras["tipo"] = texto.map(clasificar_obra)
    obras = obras[obras["tipo"].notna()]

    c_monto = _col(con, "Contratos:Valor:Monto")
    c_firma = _col(con, "Contratos:Fecha de firma")
    con[c_monto] = pd.to_numeric(con[c_monto], errors="coerce")
    montos = con.groupby(OCID).agg(monto_contrato=(c_monto, "sum"), fecha_firma=(c_firma, "min"))

    c_rol = _col(par, "Partes involucradas:Roles de las partes")
    c_dep = _col(par, "Partes involucradas:Direccion:Departamento")
    comp = (par[par[c_rol].fillna("").str.contains("buyer", case=False)]
            .drop_duplicates(OCID).set_index(OCID)[c_dep])

    out = pd.DataFrame({
        "ocid": obras[OCID].values,
        "tipo": obras["tipo"].values,
        "descripcion": obras[c_des].fillna("").str.slice(0, 400).values,
        "entidad": obras[_col(reg, "Comprador:Nombre de la Organizacion")].values,
        "valor_referencial": pd.to_numeric(obras[_col(reg, "Licitacion:Valor:Monto")], errors="coerce").values,
    })
    out = out.join(montos, on="ocid").join(comp.rename("departamento"), on="ocid")
    out["mes_archivo"] = zip_path.name[:7]
    return out


# --- 03.3 Limpieza: monto contratado (o referencial), rango valido y departamento canonico
def limpiar(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    o = cfg.oece
    df = df.sort_values("mes_archivo").drop_duplicates("ocid", keep="last").copy()
    df["con_contrato"] = df["monto_contrato"].fillna(0) > 0
    df["monto_pen"] = df["monto_contrato"].where(df["con_contrato"], df["valor_referencial"])
    df = df[df["monto_pen"].between(o["monto_min_pen"], o["monto_max_pen"])].copy()
    df["departamento"] = (df["departamento"].map(normalizar).str.upper()
                          .replace({"LIMA METROPOLITANA": "LIMA", "PROV. CONST. DEL CALLAO": "CALLAO",
                                    "PROVINCIA CONSTITUCIONAL DEL CALLAO": "CALLAO"}))
    df["fecha_firma"] = pd.to_datetime(df["fecha_firma"], errors="coerce", utc=True).dt.tz_localize(None)
    df["url_registro"] = df["ocid"].map(lambda x: o["registro"].format(ocid=x))
    return df.reset_index(drop=True)


def estadisticas(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Mediana y rango tipico por tipo de obra: nacional y por departamento (si hay casos)."""
    filas = []
    for tipo, g in df.groupby("tipo"):
        filas.append({"tipo": tipo, "alcance": "NACIONAL", "n": len(g),
                      "n_con_contrato": int(g["con_contrato"].sum()),
                      "p25": g["monto_pen"].quantile(0.25), "mediana": g["monto_pen"].median(),
                      "p75": g["monto_pen"].quantile(0.75)})
        for dep, gd in g.groupby("departamento"):
            if len(gd) >= cfg.oece["minimo_casos_departamento"]:
                filas.append({"tipo": tipo, "alcance": dep, "n": len(gd),
                              "n_con_contrato": int(gd["con_contrato"].sum()),
                              "p25": gd["monto_pen"].quantile(0.25), "mediana": gd["monto_pen"].median(),
                              "p75": gd["monto_pen"].quantile(0.75)})
    return pd.DataFrame(filas)


# --- 03.4 Salida: obras_oece.parquet (cada obra con su link) y costos_obras.parquet
def ejecutar(cfg: Config | None = None) -> dict:
    cfg = cfg or load_config()
    cli = Cliente(cfg)
    log.info("OECE: %d meses de contratos", len(cfg.oece["meses"]))
    partes = []
    for z in descargar_meses(cfg, cli):
        p = obras_del_mes(z)
        log.info("  %s: %d obras clasificadas", z.name[:7], len(p))
        partes.append(p)
    obras = limpiar(pd.concat(partes, ignore_index=True), cfg)
    est = estadisticas(obras, cfg)
    obras.to_parquet(cfg.processed_dir / "obras_oece.parquet", index=False)
    est.to_parquet(cfg.processed_dir / "costos_obras.parquet", index=False)
    meses = [f"{m['anio']}-{m['mes']}" for m in cfg.oece["meses"]]
    resumen = {"fuente": "OECE · contrataciones abiertas (OCDS)", "meses": f"{meses[0]} a {meses[-1]}",
               "obras": int(len(obras)), "con_contrato": int(obras["con_contrato"].sum()),
               "por_tipo": obras["tipo"].value_counts().to_dict(), "fecha_corte": date.today().isoformat(),
               "url": cfg.oece["api_base"] + "/files"}
    (cfg.processed_dir / "meta_oece.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
    log.info("OECE listo: %s", resumen)
    return resumen


if __name__ == "__main__":
    ejecutar()
