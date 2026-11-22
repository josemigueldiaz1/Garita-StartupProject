"""
Foto o PDF de un memorial -> texto (sesion 10: Document AI).

Las comunidades presentan sus pedidos por escrito en "memoriales" y actas: muchas veces
el relacionista solo tiene una foto del celular. La regla de oro de la sesion 10 es el
**triaje**: si el PDF ya trae capa de texto, se usa; solo las paginas que son imagen
pasan por OCR. El OCR es RapidOCR (los modelos PP-OCR de PaddleOCR en ONNX), el mismo
que usa Garita en Streamlit Cloud porque PaddleOCR completo no cabe en la nube.
"""

from __future__ import annotations

import io
import time
from functools import lru_cache

UMBRAL_TEXTO = 80  # caracteres: menos que esto y la pagina se trata como imagen


# ===== HERRAMIENTA 10 · Document AI =====
# --- 10.1 Motor de OCR: RapidOCR (PP-OCR en ONNX), cargado una sola vez
@lru_cache(maxsize=1)
def motor_ocr():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def ocr_imagen(png: bytes) -> str:
    """Texto de una imagen, en orden de lectura (de arriba abajo, de izquierda a derecha)."""
    import numpy as np
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("RGB")
    if max(img.size) > 2200:  # las fotos de celular vienen enormes; el OCR no gana nada
        img.thumbnail((2200, 2200))
    res, _ = motor_ocr()(np.array(img))
    if not res:
        return ""
    cajas = [(min(p[1] for p in caja), min(p[0] for p in caja), texto) for caja, texto, _conf in res]
    lineas: list[list] = []
    for y, x, t in sorted(cajas):
        if lineas and abs(lineas[-1][0] - y) < 18:
            lineas[-1][1].append((x, t))
        else:
            lineas.append([y, [(x, t)]])
    return "\n".join(" ".join(t for _, t in sorted(partes)) for _, partes in lineas)


# --- 10.2 Triaje: capa de texto si existe; OCR solo en las paginas escaneadas
def leer(contenido: bytes, nombre: str, max_paginas: int = 6) -> dict:
    t0 = time.perf_counter()
    nombre = nombre.lower()
    if nombre.endswith(".pdf"):
        import pymupdf

        doc = pymupdf.open(stream=contenido, filetype="pdf")
        partes, ocr = [], 0
        for i, pag in enumerate(doc):
            if i >= max_paginas:
                break
            texto = pag.get_text().strip()
            if len(texto) < UMBRAL_TEXTO:
                texto = ocr_imagen(pag.get_pixmap(dpi=200).tobytes("png"))
                ocr += 1
            partes.append(texto)
        return {"texto": "\n\n".join(partes), "paginas": min(len(doc), max_paginas), "paginas_ocr": ocr,
                "motor": "PyMuPDF + RapidOCR" if ocr else "PyMuPDF (capa de texto)",
                "segundos": round(time.perf_counter() - t0, 1)}
    texto = ocr_imagen(contenido)
    return {"texto": texto, "paginas": 1, "paginas_ocr": 1, "motor": "RapidOCR (PP-OCR en ONNX)",
            "segundos": round(time.perf_counter() - t0, 1)}
