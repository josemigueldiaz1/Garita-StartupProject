"""
Tipo de cambio del BCRP para pasar a dolares los costos en soles del OECE.

    python pipeline/tipo_cambio.py

La API de series estadisticas del BCRP es la misma de la sesion 04 (el MCP del BCRP).
Se toma el promedio de los ultimos 30 dias del tipo de cambio interbancario venta
(serie PD04640PD). Si la API no responde, se usa el valor de respaldo de config.yaml
y queda marcado como supuesto.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor.config import Config, configurar_logging, load_config  # noqa: E402
from pipeline.comun import Cliente  # noqa: E402

log = configurar_logging("chasqui.bcrp")


# ===== HERRAMIENTA 03 · Scraping y APIs =====
# --- 03.5 Descarga y limpieza: serie diaria del BCRP en JSON
def ejecutar(cfg: Config | None = None) -> dict:
    cfg = cfg or load_config()
    b = cfg.bcrp
    hasta = date.today()
    desde = hasta - timedelta(days=45)
    url = b["api"].format(desde=desde.isoformat(), hasta=hasta.isoformat())
    try:
        d = Cliente(cfg).get(url).json()
        valores = []
        for p in d.get("periods", []):
            try:
                valores.append((p["name"], float(p["values"][0])))
            except (ValueError, TypeError, IndexError, KeyError):
                continue  # "n.d." en feriados
        if not valores:
            raise RuntimeError("la serie vino vacia")
        ultimos = valores[-30:]
        tc = round(sum(v for _, v in ultimos) / len(ultimos), 4)
        res = {"tipo_cambio": tc, "tipo_dato": "fuente", "serie": b["serie"],
               "periodo": f"{ultimos[0][0]} a {ultimos[-1][0]}", "dias": len(ultimos),
               "ultimo": {"fecha": valores[-1][0], "valor": valores[-1][1]},
               "fuente": b["pagina"], "fecha_corte": hasta.isoformat()}
    except Exception as e:  # noqa: BLE001 - sin red: respaldo marcado como supuesto
        log.warning("BCRP no respondio (%s); se usa el respaldo", e)
        res = {"tipo_cambio": float(b["tipo_cambio_respaldo"]), "tipo_dato": "supuesto",
               "serie": b["serie"], "fuente": b["pagina"], "fecha_corte": hasta.isoformat()}
    (cfg.processed_dir / "tipo_cambio.json").write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                                        encoding="utf-8")
    log.info("Tipo de cambio: %s", res)
    return res


if __name__ == "__main__":
    ejecutar()
