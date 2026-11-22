"""
Cliente del LLM: DeepSeek con salida JSON validada por Pydantic, costo y tope de gasto.

Es el mismo patron de garita/llm.py y garita/costos.py (en este repositorio), reducido a
lo que Chasqui necesita:

1. **JSON + Pydantic, no prosa.** `response_format={"type": "json_object"}` y validacion
   contra el esquema. Si no valida, se le devuelve el error al modelo una sola vez.
2. **Cada llamada queda registrada** (tokens, segundos, dolares, exito o error) en
   logs/costos_llm.csv, y antes de cada llamada se revisa el tope de gasto
   (CHASQUI_TOPE_USD). Si se alcanzo, la app sigue con las reglas.
3. **Sin clave, modo demo.** `disponible()` dice si hay clave y saldo. La clave se lee de
   .env (local) o de Secrets (Streamlit Cloud) y nunca se imprime.
"""

from __future__ import annotations

import csv
import json
import threading
import time
from datetime import datetime, timezone
from typing import TypeVar

import pandas as pd
from pydantic import BaseModel, ValidationError

from .config import Config, load_config

T = TypeVar("T", bound=BaseModel)
_CANDADO = threading.Lock()
COLUMNAS = ["timestamp_utc", "tarea", "modelo", "franja", "tokens_entrada", "tokens_salida",
            "latencia_seg", "costo_usd", "exito", "error"]


class SinClave(RuntimeError):
    """No hay DEEPSEEK_API_KEY: la app sigue en modo demo."""


class TopeAlcanzado(RuntimeError):
    """Se alcanzo el tope de gasto en LLM."""


class RegistroCostos:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.ruta = cfg.root / cfg.costos["archivo_log"]

    def _asegurar(self) -> None:
        if not self.ruta.exists():
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with open(self.ruta, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow(COLUMNAS)

    def registrar(self, tarea: str, modelo: str, entrada: int, salida: int, latencia: float,
                  exito: bool = True, error: str = "", cache_hit: int = 0) -> float:
        momento = datetime.now(timezone.utc)
        franja, p = self.cfg.tarifa_vigente(momento)
        costo = (cache_hit / 1e6 * p["entrada_cache_hit"] + max(entrada - cache_hit, 0) / 1e6
                 * p["entrada_cache_miss"] + salida / 1e6 * p["salida"])
        try:
            self._asegurar()
            with _CANDADO, open(self.ruta, "a", newline="", encoding="utf-8") as fh:
                csv.writer(fh).writerow([momento.isoformat(timespec="seconds"), tarea, modelo, franja, entrada,
                                         salida, round(latencia, 3), round(costo, 8), exito, error[:200]])
        except OSError:
            pass
        return costo

    def total_usd(self) -> float:
        if not self.ruta.exists():
            return 0.0
        df = pd.read_csv(self.ruta)
        return float(df["costo_usd"].sum()) if len(df) else 0.0


# ===== HERRAMIENTA 08 · LLMs con salidas estructuradas =====
# --- 08.3 Cliente: DeepSeek con el SDK de OpenAI, JSON, validacion y un reintento
class ClienteLLM:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or load_config()
        self.p = self.cfg.llm
        self.costos = RegistroCostos(self.cfg)
        self._cliente = None

    def disponible(self) -> tuple[bool, str]:
        if not Config.credencial("DEEPSEEK_API_KEY"):
            return False, "Sin clave de DeepSeek: la extracción usa reglas."
        gastado, tope = self.costos.total_usd(), self.cfg.tope_usd()
        if gastado >= tope:
            return False, f"Se alcanzó el tope de US$ {tope:.2f} en IA: la extracción usa reglas."
        return True, ""

    def _api(self):
        if self._cliente is None:
            clave = Config.credencial("DEEPSEEK_API_KEY")
            if not clave:
                raise SinClave("Falta DEEPSEEK_API_KEY.")
            from openai import OpenAI

            self._cliente = OpenAI(api_key=clave, base_url=self.p["base_url"])
        return self._cliente

    def estructurado(self, sistema: str, usuario: str, esquema: type[T], tarea: str) -> tuple[T, dict]:
        ok, motivo = self.disponible()
        if not ok:
            raise TopeAlcanzado(motivo) if "tope" in motivo else SinClave(motivo)
        mensajes = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
        uso = {"tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0, "intentos": 0, "segundos": 0.0}
        ultimo = ""
        for intento in (1, 2):
            uso["intentos"] = intento
            t0 = time.perf_counter()
            try:
                r = self._api().chat.completions.create(
                    model=self.p["modelo"], messages=mensajes, temperature=float(self.p["temperatura"]),
                    max_tokens=int(self.p["max_tokens"]), timeout=float(self.p["timeout_seg"]),
                    response_format={"type": "json_object"})
            except Exception as e:  # noqa: BLE001 - red o API
                self.costos.registrar(tarea, self.p["modelo"], 0, 0, time.perf_counter() - t0, False,
                                      f"{type(e).__name__}: {e}")
                raise RuntimeError(f"La API falló: {type(e).__name__}: {str(e)[:160]}") from e
            lat = time.perf_counter() - t0
            u = r.usage
            det = getattr(u, "prompt_tokens_details", None)
            hit = int(getattr(det, "cached_tokens", 0) or 0) if det else 0
            crudo = (r.choices[0].message.content or "").strip()
            uso["tokens_entrada"] += u.prompt_tokens
            uso["tokens_salida"] += u.completion_tokens
            uso["segundos"] += lat
            try:
                obj = esquema.model_validate(json.loads(crudo))
                uso["costo_usd"] += self.costos.registrar(tarea, self.p["modelo"], u.prompt_tokens,
                                                          u.completion_tokens, lat, True, "", hit)
                return obj, uso
            except (json.JSONDecodeError, ValidationError) as e:
                ultimo = str(e)[:600]
                uso["costo_usd"] += self.costos.registrar(tarea, self.p["modelo"], u.prompt_tokens,
                                                          u.completion_tokens, lat, False, "validacion: " + ultimo,
                                                          hit)
                mensajes += [{"role": "assistant", "content": crudo},
                             {"role": "user", "content": "Tu JSON no cumple el esquema. Error de validación:\n"
                                                         f"{ultimo}\nDevuelve el JSON corregido, solo el JSON."}]
        raise RuntimeError(f"El JSON no validó tras 2 intentos: {ultimo[:200]}")
