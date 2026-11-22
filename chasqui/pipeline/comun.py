"""
Utilidades del pipeline: descarga con reintentos y escritura atomica.

Version reducida de garita/red.py: una pausa entre peticiones (somos un proyecto
academico, no un robot agresivo), reintentos con espera creciente y escritura a un
archivo temporal que se renombra al final, para que un corte no deje un ZIP a medias
que la siguiente corrida tomaria por bueno.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor.config import Config, load_config  # noqa: E402

log = logging.getLogger("chasqui.red")


class Cliente:
    def __init__(self, cfg: Config | None = None, espera: float | None = None):
        self.cfg = cfg or load_config()
        r = self.cfg.red
        self.espera = float(r["segundos_entre_peticiones"] if espera is None else espera)
        self.timeout = float(r["timeout_seg"])
        self.reintentos = int(r["reintentos"])
        self.s = requests.Session()
        self.s.headers["User-Agent"] = r["user_agent"]
        self._ultima = 0.0

    def _pausa(self) -> None:
        falta = self.espera - (time.monotonic() - self._ultima)
        if falta > 0:
            time.sleep(falta)
        self._ultima = time.monotonic()

    def get(self, url: str, **kw) -> requests.Response:
        ultimo: Exception | None = None
        for intento in range(1, self.reintentos + 1):
            self._pausa()
            try:
                r = self.s.get(url, timeout=self.timeout, **kw)
                r.raise_for_status()
                return r
            except requests.RequestException as e:
                ultimo = e
                log.warning("  intento %d/%d fallo (%s): %s", intento, self.reintentos, url[:90], e)
                time.sleep(2 * intento)
        raise RuntimeError(f"No se pudo descargar {url}: {ultimo}")

    def descargar(self, url: str, destino: Path) -> Path:
        """Descarga a destino salvo que ya exista (cache). Escritura atomica."""
        if destino.exists() and destino.stat().st_size > 0:
            return destino
        destino.parent.mkdir(parents=True, exist_ok=True)
        r = self.get(url)
        tmp = destino.with_suffix(destino.suffix + ".part")
        tmp.write_bytes(r.content)
        tmp.replace(destino)
        return destino
