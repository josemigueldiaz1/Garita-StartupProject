"""
Notas de voz y un memorial de ejemplo para el demo (🧪 sinteticos).

    python pipeline/demo_medios.py

**Por que sinteticos.** Una nota de voz real de una asamblea tiene nombres, amenazas y
datos de personas: no se sube a un repositorio publico. Para probar el flujo completo
(audio -> texto -> peticion -> decision) se generan notas de voz con texto escrito para
el demo y una voz sintetica peruana (sesion 15: del texto a la voz).

- Voces: Microsoft Edge TTS (``es-PE-AlexNeural``, ``es-PE-CamilaNeural``) con el paquete
  ``edge-tts``. Necesita internet solo al generar; los .mp3 quedan versionados.
- Como conocemos el texto exacto de cada audio, sirven tambien para **medir el error de
  Whisper** (WER, sesion 13) en ``eval/evaluar.py``.
- El memorial es una imagen generada con Pillow, ladeada y con ruido como una foto de
  celular, para probar el OCR (sesion 10). Dice SINTETICO en el pie.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor.config import configurar_logging, load_config  # noqa: E402

log = configurar_logging("chasqui.demo")

NOTAS = [
    {
        "archivo": "nota_hatun_ayllu.mp3", "voz": "es-PE-AlexNeural", "uso": "semilla",
        "titulo": "Asamblea en C.C. Hatun Ayllu (Unidad Wayra)",
        "texto": (
            "Buenas tardes. Les habla Rubén Chipana, relacionista del sector Sabaino de la Unidad Wayra. "
            "Acabo de salir de la asamblea extraordinaria de la comunidad campesina Hatun Ayllu, con unos "
            "doscientos comuneros. La junta directiva entregó un memorial: exigen renegociar la servidumbre del "
            "tramo de seis kilómetros de la ruta de concentrado que pasa por su territorio, porque el contrato "
            "venció en octubre. Piden siete millones y medio de soles por cinco años, y además la construcción "
            "de un coliseo techado. Dan un plazo de cuatro días; si no hay respuesta, el lunes bloquean la vía. "
            "Estuvo presente el presidente del Frente de Defensa de Antabamba y una radio local transmitió la "
            "asamblea. El ambiente estuvo muy tenso. El presidente dijo, y lo cito: si la empresa no viene a "
            "negociar, nosotros cerramos la carretera. Recomiendo atender esto hoy."),
    },
    {
        "archivo": "nota_nueva_esperanza.mp3", "voz": "es-PE-CamilaNeural", "uso": "semilla",
        "titulo": "Reunión con el caserío Nueva Esperanza (Unidad Qori)",
        "texto": (
            "Hola, soy Doris Rebaza, relacionista del sector Parcoy. Reporte de la reunión con la junta directiva "
            "del caserío Nueva Esperanza. Reclaman el incumplimiento del acuerdo de marzo de 2025: la empresa se "
            "comprometió a contratar a cuarenta pobladores en las contratistas y solo se contrataron quince. Piden "
            "que se contrate a los veinticinco que faltan y que se les capacite como operadores de maquinaria, más "
            "o menos trescientos mil soles. Están muy molestos. Dieron un plazo de seis días; si no, harán un paro "
            "en la vía de acceso principal. El teniente gobernador respalda el reclamo. Me dijeron: ya no creemos "
            "en las actas, queremos ver a la gente trabajando."),
    },
    {
        "archivo": "nota_puka_rumi.mp3", "voz": "es-PE-AlexNeural", "uso": "demo",
        "titulo": "Asamblea en el Anexo Puka Rumi (Unidad Wayra)",
        "texto": (
            "Buenos días, habla Edwin Ccahua, relacionista del sector Antabamba. Estoy saliendo de la asamblea "
            "comunal del anexo Puka Rumi, unas ochenta y cinco familias. Piden dos cosas. Primero, un coliseo "
            "techado, porque la losa que tienen está rota y los jóvenes no tienen dónde hacer deporte. Segundo, "
            "becas de estudios técnicos para doce jóvenes que terminaron el colegio. Ellos calculan unos tres "
            "millones de soles en total. Dicen que la empresa le dio un coliseo a otra comunidad y a ellos no. "
            "Dieron un plazo de diez días; si no hay respuesta, van a marchar hasta la garita de la mina. Estuvo "
            "el teniente alcalde del distrito. La tensión es media, pero hay molestia porque se sienten olvidados."),
    },
    {
        "archivo": "nota_llaqta_sumaq_whatsapp.mp3", "voz": "es-PE-AlexNeural", "uso": "demo",
        "titulo": "Audio de WhatsApp del presidente de C.C. Llaqta Sumaq (Unidad Yuraq)",
        "texto": (
            "Buenas tardes, ingeniera Norma. Le saluda Florencio, presidente de la comunidad campesina Llaqta "
            "Sumaq. Le mando este audio porque la gente está preocupada. Desde hace tres semanas el agua del "
            "manantial que usamos para tomar sale turbia, y creemos que es por los trabajos de la nueva cancha de "
            "relaves. Queremos un monitoreo del agua con un laboratorio que no sea de la empresa, y un sistema de "
            "agua potable para las doscientas sesenta familias. En la asamblea del domingo acordamos que si no hay "
            "una respuesta hasta el treinta de noviembre, vamos a tomar medidas. Le pido que venga a la comunidad "
            "con un ingeniero. Gracias."),
    },
]

MEMORIAL = """MEMORIAL N.° 014-2026-CC-MP

Señor
Gerente de Asuntos Corporativos
Unidad Yuraq - Andes Minerales S.A.

ASUNTO: Solicitamos antena de telefonía e internet
y mejoramiento del camino vecinal

La Comunidad Campesina Mayu Pata, representada por su
junta directiva, se dirige a usted para solicitar:

1. La instalación de una antena de telefonía móvil con
   internet, porque nuestra comunidad de 150 familias no
   tiene señal.

2. El mejoramiento de 8 km del camino vecinal Mayu Pata -
   La Primavera, que usan los camiones de la empresa.

Estimamos un costo total de S/ 4,500,000.
Solicitamos una respuesta en un plazo de 15 días.

Mayu Pata, 18 de noviembre de 2026

Presidente comunal          Secretario          Fiscal

DOCUMENTO SINTÉTICO PARA DEMOSTRACIÓN"""


# ===== HERRAMIENTA 15 · Del texto a la voz (TTS) =====
# --- 15.1 Voz sintetica peruana para las notas de ejemplo
async def _tts(texto: str, voz: str, destino: Path) -> None:
    import edge_tts

    await edge_tts.Communicate(texto, voz, rate="+4%").save(str(destino))


def generar_audios(cfg) -> list[dict]:
    salida = []
    for n in NOTAS:
        destino = cfg.demo_dir / n["archivo"]
        if not destino.exists():
            asyncio.run(_tts(n["texto"], n["voz"], destino))
            log.info("  audio %s (%.0f KB)", n["archivo"], destino.stat().st_size / 1e3)
        salida.append({k: v for k, v in n.items()})
    return salida


def generar_memorial(cfg) -> Path:
    """Foto simulada de un memorial: papel, texto, leve giro y ruido."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    destino = cfg.demo_dir / "memorial_mayu_pata.jpg"
    if destino.exists():
        return destino
    w, h = 1240, 1650
    img = Image.new("RGB", (w, h), (246, 243, 236))
    d = ImageDraw.Draw(img)
    fuentes = ["C:/Windows/Fonts/times.ttf", "C:/Windows/Fonts/arial.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]
    ruta = next((f for f in fuentes if Path(f).exists()), None)
    letra = ImageFont.truetype(ruta, 34) if ruta else ImageFont.load_default()
    titulo = ImageFont.truetype(ruta, 40) if ruta else letra
    y = 110
    for i, linea in enumerate(MEMORIAL.splitlines()):
        d.text((110, y), linea, fill=(28, 28, 32), font=titulo if i == 0 else letra)
        y += 54 if i == 0 else 46
    for x0 in (120, 520, 880):  # firmas
        d.line([(x0, h - 330), (x0 + 220, h - 345)], fill=(40, 50, 120), width=3)
    rnd = random.Random(14)
    pix = img.load()
    for _ in range(9000):  # granulado de foto
        x, yy = rnd.randrange(w), rnd.randrange(h)
        g = rnd.randrange(170, 235)
        pix[x, yy] = (g, g, g - 6)
    img = img.rotate(1.6, expand=True, fillcolor=(205, 200, 190)).filter(ImageFilter.GaussianBlur(0.6))
    img.save(destino, quality=82)
    log.info("  memorial %s", destino.name)
    return destino


def transcribir_notas(cfg, notas: list[dict]) -> dict:
    """Transcripcion con Whisper de cada nota (la usan la semilla y la evaluacion)."""
    from motor import db, voz

    destino = cfg.demo_dir / "transcripciones.json"
    previas = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else {}
    modelo = cfg.voz["modelo"]
    for n in notas:
        clave = f"{n['archivo']}|{modelo}"
        if clave in previas:
            continue
        t = voz.transcribir(cfg.demo_dir / n["archivo"], db.nombres_propios(), nombre_modelo=modelo)
        previas[clave] = t.a_dict()
        log.info("  transcrito %s en %.1f s", n["archivo"], t.segundos_proceso)
    destino.write_text(json.dumps(previas, ensure_ascii=False, indent=2), encoding="utf-8")
    return previas


def ejecutar() -> dict:
    cfg = load_config()
    notas = generar_audios(cfg)
    generar_memorial(cfg)
    (cfg.demo_dir / "notas.json").write_text(json.dumps(notas, ensure_ascii=False, indent=2), encoding="utf-8")
    transcribir_notas(cfg, notas)
    return {"audios": len(notas)}


if __name__ == "__main__":
    ejecutar()
