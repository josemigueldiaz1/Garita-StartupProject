"""
Evaluacion de Chasqui (sesion 12: despliegue y evaluacion).

    python eval/evaluar.py              # WER de Whisper + extraccion por reglas (y con IA si hay clave)
    python eval/evaluar.py --sin-voz    # solo la extraccion

Dos preguntas, medidas con datos que conocemos de antemano:

1. **¿Que tan bien transcribe Whisper?** Las notas de voz del demo se generaron desde un
   texto escrito (voz sintetica peruana), asi que sabemos exactamente lo que dicen. Se
   mide la tasa de error por palabra (WER, sesion 13) de Whisper base y small. Antes de
   comparar, los numeros se escriben igual en los dos lados ("ochenta y cinco" -> 85),
   porque Whisper escribe cifras y el texto original palabras: eso no es un error.
2. **¿Que tan bien se entiende la peticion?** 13 casos etiquetados a mano (las 4 notas de
   voz, el memorial escaneado y 8 textos) y siete campos por caso: comunidad, monto,
   moneda, plazo, medida de fuerza, base del reclamo y solucion principal. Se comparan tres
   extractores: reglas, el LLM solo y el LLM corregido por Python (fechas y amenazas), que es
   el que usa la app. Los dos ultimos solo si hay DEEPSEEK_API_KEY.

Salidas en eval/resultados/.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor import db, documentos, extraccion, reglas, voz  # noqa: E402
from motor.config import Config, load_config  # noqa: E402
from motor.texto import normalizar  # noqa: E402
from pipeline.demo_medios import NOTAS  # noqa: E402

HOY = date(2026, 11, 21)  # fecha fija: los plazos "hasta el 15 de diciembre" se cuentan desde aqui
SALIDA = RAIZ / "eval" / "resultados"
CAMPOS = ["comunidad", "monto", "moneda", "plazo_dias", "medida", "base", "solucion"]


# ===== HERRAMIENTA 12 · Evaluacion =====
# --- 12.1 WER de Whisper con numeros normalizados
def _comparable(t: str) -> str:
    t = reglas.palabras_a_numeros(normalizar(t))
    t = re.sub(r"(\d)[.,](\d{3})", r"\1\2", t)
    return re.sub(r"[^\w\s]", " ", t)


def wer_whisper(modelos: list[str]) -> pd.DataFrame:
    import jiwer

    cfg = load_config()
    cache = SALIDA / "transcripciones_eval.json"
    previas = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    filas = []
    for n in NOTAS:
        for m in modelos:
            clave = f"{n['archivo']}|{m}"
            if clave not in previas:
                t = voz.transcribir(cfg.demo_dir / n["archivo"], db.nombres_propios(), m)
                previas[clave] = {"texto": t.texto, "segundos": t.segundos_proceso, "duracion": t.duracion_seg}
                cache.write_text(json.dumps(previas, ensure_ascii=False, indent=2), encoding="utf-8")
            h = previas[clave]
            filas.append({"nota": n["archivo"], "modelo": f"whisper-{m}", "duracion_seg": h["duracion"],
                          "segundos_proceso": h["segundos"],
                          "wer": jiwer.wer(_comparable(n["texto"]), _comparable(h["texto"])),
                          "cer": jiwer.cer(_comparable(n["texto"]), _comparable(h["texto"]))})
    return pd.DataFrame(filas)


# --- 12.2 Extraccion: reglas contra LLM, campo por campo
def _texto_caso(c: dict, cfg: Config) -> str:
    if c["fuente"].startswith("audio:"):
        tr = json.loads((cfg.demo_dir / "transcripciones.json").read_text(encoding="utf-8"))
        archivo = c["fuente"].split(":", 1)[1]
        return next(v["texto"] for k, v in tr.items() if k.startswith(archivo))
    if c["fuente"].startswith("ocr:"):
        ruta = cfg.demo_dir / c["fuente"].split(":", 1)[1]
        return documentos.leer(ruta.read_bytes(), ruta.name)["texto"]
    return " ".join(c["texto"].split())


def _acierto(campo: str, esperado, obtenido) -> bool:
    if campo == "monto":
        if esperado is None or obtenido is None:
            return esperado is None and obtenido is None
        return abs(obtenido - esperado) <= 0.05 * esperado
    if campo == "plazo_dias":
        if esperado is None or obtenido is None:
            return esperado is None and obtenido is None
        return abs(obtenido - esperado) <= 1
    if campo == "solucion":
        return esperado in (obtenido or [])
    return esperado == obtenido


def evaluar_extraccion(usar_ia: bool, reconciliar: bool = True) -> pd.DataFrame:
    cfg = load_config()
    casos = yaml.safe_load((RAIZ / "eval" / "casos.yaml").read_text(encoding="utf-8"))["casos"]
    coms = db.comunidades()
    filas = []
    for c in casos:
        texto = _texto_caso(c, cfg)
        e, com, meta = extraccion.extraer(texto, coms, db.mina(c["mina"])["nombre"], hoy=HOY, usar_ia=usar_ia,
                                          reconciliar_ia=reconciliar)
        obtenido = {"comunidad": com, "monto": e.monto_pedido, "moneda": e.moneda if e.monto_pedido else None,
                    "plazo_dias": e.plazo_dias, "medida": e.medida, "base": e.base,
                    "solucion": [p.solucion_id for p in e.pedidos]}
        fila = {"caso": c["id"], "fuente": c["fuente"].split(":")[0], "extractor": meta["extractor"],
                "costo_usd": meta.get("costo_usd", 0.0)}
        for campo in CAMPOS:
            fila[campo] = _acierto(campo, c["esperado"].get(campo), obtenido[campo])
            fila[f"{campo}_obtenido"] = obtenido[campo]
        filas.append(fila)
    return pd.DataFrame(filas)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sin-voz", action="store_true", help="no recalcula el WER de Whisper")
    ap.add_argument("--modelos", default="base,small")
    args = ap.parse_args()
    SALIDA.mkdir(parents=True, exist_ok=True)
    db.iniciar()

    if not args.sin_voz:
        w = wer_whisper(args.modelos.split(","))
        w.to_csv(SALIDA / "wer_whisper.csv", index=False)
        r = w.groupby("modelo").agg(wer=("wer", "mean"), cer=("cer", "mean"), segundos=("segundos_proceso", "sum"),
                                    audio=("duracion_seg", "sum"))
        print("\nWhisper (4 notas de voz sintéticas, números normalizados):")
        for m, x in r.iterrows():
            print(f"  {m:15s} WER {x['wer']:.1%} · CER {x['cer']:.1%} · {x['audio']:.0f} s de audio en "
                  f"{x['segundos']:.0f} s")

    resultados = [evaluar_extraccion(False)]
    if Config.credencial("DEEPSEEK_API_KEY"):
        # La IA sola y la IA corregida por Python (fechas y medidas): lo que usa la app.
        resultados.append(evaluar_extraccion(True, reconciliar=False))
        resultados.append(evaluar_extraccion(True, reconciliar=True))
    ex = pd.concat(resultados, ignore_index=True)
    ex.to_csv(SALIDA / "extraccion_por_caso.csv", index=False)
    resumen = ex.groupby("extractor")[CAMPOS].mean().assign(promedio=lambda d: d.mean(axis=1),
                                                            casos=ex.groupby("extractor").size(),
                                                            costo_usd=ex.groupby("extractor")["costo_usd"].sum())
    resumen.to_csv(SALIDA / "extraccion_resumen.csv")
    print("\nExtracción (13 casos, % de aciertos por campo):")
    print((resumen[CAMPOS + ["promedio"]] * 100).round(0).to_string())
    if len(resultados) == 1:
        print("\n(Sin DEEPSEEK_API_KEY: solo se evaluó la extracción por reglas.)")


if __name__ == "__main__":
    main()
