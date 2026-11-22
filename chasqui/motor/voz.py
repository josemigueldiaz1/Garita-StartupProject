"""
De la nota de voz al texto, sin que nadie transcriba (sesion 13: de la voz al texto).

El relacionista graba en la asamblea o reenvia la nota de voz de WhatsApp del
dirigente; Chasqui la transcribe en el servidor con **Whisper** (modelo abierto de
OpenAI, licencia MIT) a traves de **faster-whisper** (los mismos pesos en CTranslate2,
cuantizados a int8 para correr rapido en CPU). Es la misma herramienta de
``sessions/13-audio-a-texto/voz.py`` del curso.

Tres decisiones que conviene saber defender:

1. **Modelo abierto en el propio servidor, no una API de pago.** El audio de una
   asamblea es informacion sensible (nombres de dirigentes, amenazas de paro). Aqui no
   sale del servidor de la app hacia otro proveedor y no cuesta por minuto.
2. **Detector de voz (VAD) activado.** Whisper "inventa" frases cuando le llega silencio
   (alucinaciones, vistas en la sesion 13). El VAD solo le pasa los tramos con voz.
3. **Vocabulario como contexto.** Se le da a Whisper un parrafo con los nombres de las
   comunidades y la jerga del sector (servidumbre, memorial, Frente de Defensa) para que
   los escriba bien.

Sobre quechua y aimara: Whisper no los transcribe bien. El flujo del demo es la nota de
voz del relacionista en castellano. El modelo MMS de Meta (sesion 13) cubre quechua y
aimara, pero su licencia no permite uso comercial: queda en la hoja de ruta.
"""

from __future__ import annotations

import io
import os
import threading
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

from .config import load_config

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

FORMATOS = ["wav", "mp3", "m4a", "ogg", "opus", "oga", "webm", "mp4", "aac", "flac", "amr", "3gp"]
SR = 16_000


@dataclass
class Segmento:
    inicio: float
    fin: float
    texto: str


@dataclass
class Transcripcion:
    texto: str
    segmentos: list[Segmento]
    duracion_seg: float
    segundos_proceso: float
    modelo: str
    idioma: str
    prob_idioma: float

    def a_dict(self) -> dict:
        return {**asdict(self), "segmentos": [asdict(s) for s in self.segmentos]}


# ===== HERRAMIENTA 13 · De la voz al texto (Whisper) =====
# --- 13.1 Modelo: faster-whisper en CPU con int8, cargado una sola vez
_CANDADO = threading.Lock()


@lru_cache(maxsize=2)
def _cargar(nombre: str):
    from faster_whisper import WhisperModel

    return WhisperModel(nombre, device="cpu", compute_type="int8")


def modelo(nombre: str | None = None):
    """El modelo se baja de Hugging Face la primera vez (~480 MB el small) y queda en memoria.
    El candado evita cargarlo dos veces si la app lo precalienta mientras alguien ya transcribe."""
    with _CANDADO:
        return _cargar(nombre or load_config().voz["modelo"])


def vocabulario(nombres: list[str] | None = None) -> str:
    """Contexto para Whisper: jerga del sector y nombres propios que debe escribir bien."""
    base = " ".join(load_config().voz["vocabulario"].split())
    # Los nombres van primero: Whisper solo mira unos 220 tokens de contexto y lo que
    # mas falla son los nombres propios (Llaqta, Sabaino, Ccahua), no la jerga.
    if nombres:
        base = "Nombres: " + ", ".join(nombres) + ". " + base
    return base[:900]


# --- 13.2 Lectura: cualquier audio (WhatsApp .opus, iPhone .m4a, .mp3, .wav) a 16 kHz mono
def decodificar(audio: bytes | str | Path):
    """faster-whisper trae PyAV, que lee casi cualquier formato sin instalar ffmpeg."""
    from faster_whisper import decode_audio

    fuente = io.BytesIO(audio) if isinstance(audio, (bytes, bytearray)) else str(audio)
    return decode_audio(fuente, sampling_rate=SR)


# --- 13.3 Transcripcion con VAD y vocabulario, con tiempos por segmento
def transcribir(audio: bytes | str | Path, nombres: list[str] | None = None,
                nombre_modelo: str | None = None) -> Transcripcion:
    v = load_config().voz
    t0 = time.perf_counter()
    x = decodificar(audio)
    maximo = int(float(v["max_minutos"]) * 60 * SR)
    x = x[:maximo]
    m = modelo(nombre_modelo or v["modelo"])
    segs, info = m.transcribe(x, language=v["idioma"], beam_size=int(v["beam_size"]),
                              vad_filter=bool(v["vad"]), initial_prompt=vocabulario(nombres),
                              vad_parameters={"min_silence_duration_ms": 500},
                              condition_on_previous_text=False)
    segmentos = [Segmento(round(s.start, 2), round(s.end, 2), s.text.strip()) for s in segs if s.text.strip()]
    return Transcripcion(texto=" ".join(s.texto for s in segmentos), segmentos=segmentos,
                         duracion_seg=round(len(x) / SR, 1), segundos_proceso=round(time.perf_counter() - t0, 1),
                         modelo=f"Whisper {nombre_modelo or v['modelo']} (faster-whisper, int8)",
                         idioma=info.language, prob_idioma=round(float(info.language_probability), 2))


def mmss(seg: float) -> str:
    m, s = divmod(int(seg), 60)
    return f"{m:02d}:{s:02d}"
