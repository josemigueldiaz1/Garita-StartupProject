"""
Base de datos del demo (SQLite) y datos del territorio.

**Por que SQLite.** En Streamlit Community Cloud todos los que abren la app comparten
el mismo contenedor, y por lo tanto la misma base: si el relacionista registra una
peticion desde su celular, el gerente la ve al instante en su laptop. Eso es justo lo
que hay que mostrar en el demo. Cuando la nube reinicia la app, la base vuelve a los
datos de demostracion (semilla.py). Para un piloto real se cambia por PostgreSQL.

**Trazabilidad.** Cada paso queda en la tabla `eventos` con su hora: registro,
transcripcion, analisis, envio, decision, escalamiento. De ahi sale el indicador que
importa: horas entre el registro en terreno y la decision.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from .config import load_config

LIMA = ZoneInfo("America/Lima")
_CANDADO = threading.Lock()

ESQUEMA = """
CREATE TABLE IF NOT EXISTS peticiones (
    codigo TEXT PRIMARY KEY,
    mina TEXT, comunidad_id TEXT, comunidad TEXT,
    registrado_por TEXT, canal TEXT, entrada TEXT,
    ocurrido TEXT, registrado TEXT, procesado TEXT, segundos_proceso REAL,
    titulo TEXT, resumen TEXT, texto TEXT, segmentos TEXT, citas TEXT, archivo TEXT,
    categoria TEXT, soluciones TEXT, monto_pedido_usd REAL, beneficiarios INTEGER, plazo TEXT,
    medida TEXT, tension INTEGER, base TEXT, externos INTEGER, actores TEXT,
    extractor TEXT, costo_ia_usd REAL, faltantes TEXT,
    estado TEXT, opcion TEXT, monto_aprobado_usd REAL, techo_usd REAL,
    decidido_por TEXT, decidido TEXT, comunicado TEXT, nota TEXT
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT, ts TEXT, actor TEXT, accion TEXT, detalle TEXT
);
CREATE TABLE IF NOT EXISTS precedentes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anio INTEGER, mina TEXT, comunidad TEXT, categoria TEXT, solucion_id TEXT,
    descripcion TEXT, beneficiarios INTEGER, monto_usd REAL, resultado TEXT
);
CREATE TABLE IF NOT EXISTS compromisos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    origen TEXT, mina TEXT, comunidad_id TEXT, descripcion TEXT, responsable TEXT,
    vence TEXT, estado TEXT, avance INTEGER, monto_usd REAL
);
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT);
"""

ABIERTOS = ("Pendiente de decisión", "Información solicitada", "Escalada")
DECIDIDOS = ("Decidida", "Comprometida en terreno", "En ejecución", "Cerrada")
JSON_COLS = ("segmentos", "citas", "soluciones", "actores", "faltantes")


def ahora() -> datetime:
    """Hora de Lima sin zona (la nube corre en UTC; las comunidades y la mina, no)."""
    return datetime.now(LIMA).replace(tzinfo=None, microsecond=0)


def ruta_db():
    return load_config().db_dir / "chasqui.db"


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(ruta_db(), timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def ejecutar(sql: str, params: tuple = ()) -> None:
    with _CANDADO:
        con = conectar()
        try:
            con.execute(sql, params)
            con.commit()
        finally:
            con.close()


def consulta(sql: str, params: tuple = ()) -> pd.DataFrame:
    con = conectar()
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


def iniciar(forzar: bool = False) -> None:
    """Crea la base y, si esta vacia (o se fuerza), la llena con los datos de ejemplo.

    Los datos de ejemplo solo se cargan si las comunidades del demo existen en la empresa en
    uso: una empresa propia empieza con la bandeja vacia.
    """
    from . import semilla

    with _CANDADO:
        ruta = ruta_db()
        nueva = not ruta.exists()
        if forzar and ruta.exists():
            for sufijo in ("", "-wal", "-shm"):
                p = ruta.with_name(ruta.name + sufijo)
                if p.exists():
                    p.unlink()
        con = conectar()
        try:
            con.executescript(ESQUEMA)
            vacia = con.execute("SELECT COUNT(*) FROM peticiones").fetchone()[0] == 0
            con.commit()
        finally:
            con.close()
    if vacia and (forzar or nueva) and semilla.compatible():
        semilla.sembrar()


def vaciar() -> None:
    """Borra peticiones, bitacora, compromisos y precedentes (se conservan los ajustes del modelo)."""
    import shutil

    with _CANDADO:
        con = conectar()
        try:
            for t in ("peticiones", "eventos", "compromisos", "precedentes"):
                con.execute(f"DELETE FROM {t}")
            con.execute("DELETE FROM ajustes WHERE clave = 'inicio_piloto'")
            con.commit()
        finally:
            con.close()
    shutil.rmtree(ruta_db().parent / "audios", ignore_errors=True)


# ------------------------------------------------------------------ peticiones
def _decodificar(df: pd.DataFrame) -> pd.DataFrame:
    for c in JSON_COLS:
        if c in df.columns:
            df[c] = df[c].map(lambda v: json.loads(v) if isinstance(v, str) and v else [])
    for c in ("ocurrido", "registrado", "procesado", "decidido", "comunicado"):
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def peticiones(where: str = "", params: tuple = ()) -> pd.DataFrame:
    return _decodificar(consulta(f"SELECT * FROM peticiones {where}", params))


def peticion(codigo: str) -> dict | None:
    df = peticiones("WHERE codigo = ?", (codigo,))
    return None if df.empty else df.iloc[0].to_dict()


def insertar_peticion(p: dict) -> None:
    fila = {}
    for k, v in p.items():
        if k in JSON_COLS:
            v = json.dumps(v or [], ensure_ascii=False)
        elif isinstance(v, (datetime, pd.Timestamp)):
            v = pd.Timestamp(v).isoformat(sep=" ", timespec="seconds")
        elif hasattr(v, "isoformat"):
            v = v.isoformat()
        fila[k] = v
    cols = ", ".join(fila)
    marcas = ", ".join("?" * len(fila))
    ejecutar(f"INSERT OR REPLACE INTO peticiones ({cols}) VALUES ({marcas})", tuple(fila.values()))


def actualizar(codigo: str, **campos) -> None:
    sets, vals = [], []
    for k, v in campos.items():
        if k in JSON_COLS:
            v = json.dumps(v or [], ensure_ascii=False)
        elif isinstance(v, (datetime, pd.Timestamp)):
            v = pd.Timestamp(v).isoformat(sep=" ", timespec="seconds")
        sets.append(f"{k} = ?")
        vals.append(v)
    ejecutar(f"UPDATE peticiones SET {', '.join(sets)} WHERE codigo = ?", (*vals, codigo))


def siguiente_codigo() -> str:
    df = consulta("SELECT codigo FROM peticiones")
    n = 0
    for c in df["codigo"]:
        try:
            n = max(n, int(str(c).split("-")[-1]))
        except ValueError:
            pass
    return f"PET-{ahora():%y}-{n + 1:03d}"


def evento(codigo: str, actor: str, accion: str, detalle: str = "", ts: datetime | None = None) -> None:
    ejecutar("INSERT INTO eventos (codigo, ts, actor, accion, detalle) VALUES (?, ?, ?, ?, ?)",
             (codigo, (ts or ahora()).isoformat(sep=" ", timespec="seconds"), actor, accion, detalle))


def eventos(codigo: str | None = None) -> pd.DataFrame:
    df = consulta("SELECT * FROM eventos" + (" WHERE codigo = ?" if codigo else "") + " ORDER BY ts",
                  (codigo,) if codigo else ())
    df["ts"] = pd.to_datetime(df["ts"], errors="coerce")
    return df


def precedentes() -> pd.DataFrame:
    return consulta("SELECT * FROM precedentes")


def compromisos() -> pd.DataFrame:
    df = consulta("SELECT * FROM compromisos")
    df["vence"] = pd.to_datetime(df["vence"], errors="coerce")
    return df


def ajuste(clave: str, defecto=None):
    df = consulta("SELECT valor FROM ajustes WHERE clave = ?", (clave,))
    return defecto if df.empty else json.loads(df.iloc[0]["valor"])


def guardar_ajuste(clave: str, valor) -> None:
    ejecutar("INSERT OR REPLACE INTO ajustes (clave, valor) VALUES (?, ?)", (clave, json.dumps(valor)))


# ------------------------------------------------------------------ territorio
# La empresa de demostracion vive en data/processed (versionada). Una empresa configurada en
# "Mi empresa" vive junto a la base, en data/db/empresa, y tiene prioridad. Las tablas se leen
# una vez y se vuelven a leer solas si el territorio cambia (la firma es la fecha de minas.json).
def dir_empresa() -> Path:
    return ruta_db().parent / "empresa"


def dir_territorio() -> Path:
    d = dir_empresa()
    return d if (d / "minas.json").exists() else load_config().processed_dir


def _firma() -> tuple[str, float]:
    d = dir_territorio()
    try:
        return str(d), (d / "minas.json").stat().st_mtime
    except OSError:
        return str(d), 0.0


@lru_cache(maxsize=4)
def _comunidades(firma: tuple[str, float]) -> pd.DataFrame:
    return pd.read_parquet(Path(firma[0]) / "comunidades.parquet")


@lru_cache(maxsize=4)
def _minas(firma: tuple[str, float]) -> list[dict]:
    return json.loads((Path(firma[0]) / "minas.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def _geojson(firma: tuple[str, float]) -> dict:
    return json.loads((Path(firma[0]) / "distritos_zona.geojson").read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def _empresa(firma: tuple[str, float]) -> dict:
    ruta = Path(firma[0]) / "empresa.json"
    if ruta.exists():
        return json.loads(ruta.read_text(encoding="utf-8"))
    cfg = load_config()
    return {"nombre": cfg.proyecto["empresa_demo"],
            "aprobacion": {"niveles": [{"rol": n["rol"], "max_usd": n["max_usd"]} for n in cfg.decision["niveles"]],
                           "tope_terreno_usd": float(cfg.decision["tope_terreno_usd"])}}


def comunidades() -> pd.DataFrame:
    return _comunidades(_firma())


def minas() -> list[dict]:
    return _minas(_firma())


def empresa() -> dict:
    """Nombre de la empresa y su matriz de aprobacion (quien decide segun el monto)."""
    return _empresa(_firma())


def mina(id_: str) -> dict:
    return next(m for m in minas() if m["id"] == id_)


def comunidad(id_: str) -> dict:
    c = comunidades()
    return c[c["id"] == id_].iloc[0].to_dict()


def relacionistas(mina_id: str | None = None) -> list[str]:
    return [r for m in minas() if mina_id in (None, m["id"]) for s in m["sectores"].values()
            for r in s["relacionistas"]]


def nombres_propios() -> list[str]:
    """Nombres que Whisper debe escribir bien: unidades, sectores, relacionistas y comunidades."""
    cortos = [n.replace("C.C. ", "").replace("Centro Poblado ", "").replace("Anexo ", "")
              .replace("Caserío ", "").replace("Asociación de Regantes ", "") for n in comunidades()["nombre"]]
    unidades = [m["nombre"] for m in minas()]
    sectores = [s["nombre"].replace("Sector ", "") for m in minas() for s in m["sectores"].values()]
    return unidades + sectores + relacionistas() + cortos


def costo_dia(mina_id: str) -> float:
    """Costo por dia de paralizacion de la unidad (se edita en Mi empresa)."""
    return float(mina(mina_id)["costo_dia_usd"])


def distritos_geojson() -> dict:
    return _geojson(_firma())


@lru_cache(maxsize=8)
def _meta(ruta: str, _mtime: float) -> dict:
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def meta(nombre: str) -> dict:
    base = dir_territorio() if nombre == "territorio" else load_config().processed_dir
    ruta = base / f"meta_{nombre}.json"
    try:
        return _meta(str(ruta), ruta.stat().st_mtime)
    except OSError:
        return {}
