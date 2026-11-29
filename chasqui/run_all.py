"""
Regenera Chasqui de punta a punta en una sola corrida.

    python run_all.py                    # todo: datos, demo, pruebas y evaluacion
    python run_all.py --rapido           # sin la evaluacion de Whisper (la mas lenta)
    python run_all.py --pasos oece,territorio

Es reanudable: lo ya descargado (ZIP del OECE, dataset de Hugging Face, audios) no se
vuelve a descargar, y lo ya transcrito no se vuelve a transcribir. La primera corrida
baja unos 140 MB del OECE y el modelo de Whisper; la segunda toma segundos.

Pasos:
  bcrp        tipo de cambio del BCRP (API)                    -> data/processed/tipo_cambio.json
  oece        costo real de obras del Estado (API OCDS)        -> data/processed/costos_obras.parquet
  territorio  distritos del Peru (pobreza, limites, conflictos) y la empresa del demo -> data/processed/
  demo        notas de voz sinteticas, memorial y transcripcion -> data/demo/
  base        base SQLite del demo con su semilla              -> data/db/chasqui.db
  pruebas     pytest (motor, flujo y servidor MCP)
  evaluacion  WER de Whisper y extraccion reglas vs IA         -> eval/resultados/
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}
PASOS = ["bcrp", "oece", "territorio", "demo", "base", "pruebas", "evaluacion"]
NECESARIOS = ["streamlit", "pandas", "pyarrow", "folium", "streamlit_folium", "pydantic", "openai", "yaml", "docx",
              "openpyxl", "faster_whisper", "rapidocr_onnxruntime", "pymupdf", "rapidfuzz", "requests"]
DESARROLLO = {"fastmcp": "pruebas del MCP", "pytest": "pruebas", "jiwer": "evaluacion (WER)",
              "edge_tts": "audios de ejemplo", "huggingface_hub": "pobreza distrital (dataset del curso)"}


def revisar_entorno() -> None:
    if sys.version_info < (3, 11):
        sys.exit(f"Hace falta Python 3.11 o superior (tienes {sys.version.split()[0]}).")
    faltan = [m for m in NECESARIOS if importlib.util.find_spec(m) is None]
    if faltan:
        sys.exit("Faltan paquetes: " + ", ".join(faltan) + "\nInstala con:  pip install -r requirements-dev.txt")
    for m, para in DESARROLLO.items():
        if importlib.util.find_spec(m) is None:
            print(f"  aviso: falta {m} (para {para}); pip install -r requirements-dev.txt")


def paso(nombre: str) -> dict:
    if nombre == "bcrp":
        from pipeline import tipo_cambio
        return tipo_cambio.ejecutar()
    if nombre == "oece":
        from pipeline import oece_costos
        return {k: v for k, v in oece_costos.ejecutar().items() if k != "por_tipo"}
    if nombre == "territorio":
        from pipeline import territorio
        return {k: v for k, v in territorio.ejecutar().items() if k in ("comunidades", "minas", "distritos_en_mapa")}
    if nombre == "demo":
        from pipeline import demo_medios
        return demo_medios.ejecutar()
    if nombre == "base":
        from motor import db
        db.iniciar(forzar=True)
        return {"peticiones": len(db.peticiones()), "abiertas": len(db.peticiones("WHERE estado IN (?, ?, ?)",
                                                                                   db.ABIERTOS))}
    if nombre == "pruebas":
        r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=RAIZ, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=ENV)
        ultima = (r.stdout.strip().splitlines() or ["(sin salida)"])[-1]
        if r.returncode != 0:
            print(r.stdout[-3000:])
            raise RuntimeError(f"Fallaron pruebas: {ultima}")
        return {"resultado": ultima}
    if nombre == "evaluacion":
        args = [sys.executable, str(RAIZ / "eval" / "evaluar.py")] + (["--sin-voz"] if RAPIDO else [])
        r = subprocess.run(args, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=ENV)
        print(r.stdout)
        if r.returncode != 0:
            raise RuntimeError(r.stderr[-1500:])
        return {"resultados": "eval/resultados/"}
    raise ValueError(nombre)


RAPIDO = False


def main() -> None:
    global RAPIDO
    ap = argparse.ArgumentParser(description="Regenera Chasqui de punta a punta.")
    ap.add_argument("--pasos", default=",".join(PASOS), help="pasos separados por comas: " + ", ".join(PASOS))
    ap.add_argument("--rapido", action="store_true", help="evalua sin volver a transcribir con Whisper")
    a = ap.parse_args()
    RAPIDO = a.rapido
    pedidos = [p.strip() for p in a.pasos.split(",") if p.strip()]
    desconocidos = set(pedidos) - set(PASOS)
    if desconocidos:
        sys.exit(f"Pasos desconocidos: {', '.join(desconocidos)}. Opciones: {', '.join(PASOS)}")
    print("Revisando el entorno…")
    revisar_entorno()
    resumen, t0 = {}, time.time()
    for nombre in pedidos:
        t = time.time()
        print(f"\n▶ {nombre}")
        try:
            resumen[nombre] = {"ok": True, "segundos": round(time.time() - t, 1)} | paso(nombre)
            resumen[nombre]["segundos"] = round(time.time() - t, 1)
        except Exception as e:  # noqa: BLE001 - se informa y se sigue con el resto
            resumen[nombre] = {"ok": False, "error": str(e)[:300]}
            print(f"  ✗ {nombre}: {str(e)[:300]}")
    print("\n" + "=" * 70 + "\nResumen")
    for nombre, r in resumen.items():
        estado = "✓" if r.get("ok") else "✗"
        detalle = {k: v for k, v in r.items() if k not in ("ok",)}
        print(f"  {estado} {nombre:11s} {json.dumps(detalle, ensure_ascii=False, default=str)[:160]}")
    print(f"\nTotal: {time.time() - t0:.0f} s. Para abrir la app:  streamlit run app.py")
    if not all(r.get("ok") for r in resumen.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
