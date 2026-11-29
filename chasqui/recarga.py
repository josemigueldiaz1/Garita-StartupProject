"""
Recarga los modulos de Chasqui cuando su codigo cambia, sin reiniciar la app.

**El problema.** Streamlit vuelve a correr app.py y las paginas desde el disco en cada
interaccion, pero los modulos importados (``ui``, ``motor.*``) quedan en memoria. Tras un push,
Streamlit Community Cloud trae el codigo nuevo y las paginas nuevas llaman funciones que los
modulos viejos todavia no tienen: AttributeError en varias paginas hasta reiniciar la app a mano.

**La solucion.** ``motor/__init__.py`` anota cuando se cargo el codigo. Si algun archivo .py es
mas nuevo que eso (o si el modulo cargado es tan viejo que no tiene la marca), se recargan los
modulos en orden de dependencia y se limpia la cache de datos de Streamlit.
"""

from __future__ import annotations

import importlib
import sys
import threading
import time
from pathlib import Path
from types import ModuleType

# Orden de dependencia: primero lo que no importa nada del proyecto, al final la interfaz.
ORDEN = ["motor.config", "motor.texto", "motor.catalogo", "motor.db", "motor.territorio", "motor.riesgo",
         "motor.esquemas",
         "motor.llm", "motor.reglas", "motor.extraccion", "motor.decision", "motor.plan", "motor.personal",
         "motor.negocio", "motor.voz", "motor.documentos", "motor.salidas", "motor.semilla", "motor.flujo", "ui"]
# Modulos que guardan modelos pesados en memoria (Whisper, OCR): recargarlos sin necesidad dejaria
# dos copias del modelo en la RAM. Solo se recargan si su propio archivo cambio.
PESADOS = {"motor.voz", "motor.documentos"}
_CANDADO = threading.Lock()


def firma(raiz: Path) -> float:
    """Fecha de modificacion del archivo de codigo mas reciente."""
    archivos = [*raiz.glob("*.py"), *(raiz / "motor").glob("*.py")]
    return max(p.stat().st_mtime for p in archivos) if archivos else 0.0


def si_cambio(motor: ModuleType, raiz: Path) -> bool:
    """Recarga si hace falta. Devuelve True si recargo."""
    cargado = getattr(motor, "CARGADO_EN", None)
    if cargado is not None and firma(raiz) <= cargado:
        return False
    with _CANDADO:
        cargado = getattr(motor, "CARGADO_EN", None)
        if cargado is not None and firma(raiz) <= cargado:
            return False  # otra sesion ya recargo mientras esperabamos
        for nombre in ORDEN:
            modulo = sys.modules.get(nombre)
            if modulo is None:
                continue
            if nombre in PESADOS and (cargado is None or Path(modulo.__file__).stat().st_mtime <= cargado):
                continue
            importlib.reload(modulo)
        motor.CARGADO_EN = time.time()
        try:
            import streamlit as st

            st.cache_data.clear()
        except Exception:  # noqa: BLE001 - fuera de Streamlit no hay cache que limpiar
            pass
    return True
