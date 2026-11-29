"""Como funciona Chasqui (4.5 del encargo): el flujo, la idea, el modelo, los ajustes y los limites."""

from __future__ import annotations

import pandas as pd
import streamlit as st

import ui
from motor import db
from motor.config import load_config
from motor.llm import ClienteLLM
from motor.riesgo import FACTORES
from motor.texto import horas_txt, usd

cfg = load_config()
st.title("🔄 Cómo funciona")

st.markdown("""
### La idea en pocas líneas

**El tiempo no se pierde negociando: se pierde pasando la información de mano en mano** (cuaderno de campo →
transcripción → informe → análisis → cotizaciones → comité → respuesta) y **costeando cada pedido desde cero**.
Chasqui elimina esos pasos:

1. **El relacionista graba un audio en la asamblea** (o reenvía la nota de voz del dirigente, o fotografía el
   memorial). Nadie transcribe ni escribe informes: Whisper lo pasa a texto en el servidor.
2. **La IA lo convierte en una petición estructurada** (comunidad, qué piden, monto, plazo, amenaza, actores) y la
   liga al **catálogo de soluciones**, cuyos costos vienen de miles de obras reales del Estado: el costo de un
   coliseo o de un sistema de agua se conoce en segundos, no en semanas de cotizaciones.
3. **La ficha llega sola a quien tiene autoridad** según el monto, con un plazo según el riesgo; si vence, sube de
   nivel. Lo pequeño se compromete en la misma visita con un fondo pre-aprobado, y lo grande se negocia con un
   **mandato** (abrir, objetivo y techo) para cerrar en la misma reunión.

**El riesgo de paro ordena la fila; el mérito y el costo real deciden qué se ofrece.** Así el sistema no le enseña a
las comunidades que hay que amenazar para ser atendidas.
""")

# --- Diagrama del flujo con los tiempos medidos
med = ui.ciclo_medido()
st.subheader("El flujo: de terreno a la decisión")
st.graphviz_chart("""
digraph {
  rankdir=TB; bgcolor="transparent"; nodesep=0.35; ranksep=0.45;
  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, color="#c3c2b7", fillcolor="#ffffff"];
  edge [color="#898781", fontname="Helvetica", fontsize=10, fontcolor="#52514e"];
  subgraph cluster_1 { label="1 · Terreno"; fontname="Helvetica"; fontsize=12; color="#e1e0d9";
    a [label="🎙️ Nota de voz\\n(micrófono o WhatsApp)"]; b [label="📄 Foto o PDF\\ndel memorial"]; c [label="⌨️ Texto"]; }
  subgraph cluster_2 { label="2 · Chasqui lo procesa solo (segundos)"; fontname="Helvetica"; fontsize=12; color="#e1e0d9";
    w [label="Whisper\\n(voz → texto)"]; o [label="OCR\\n(imagen → texto)"];
    x [label="LLM + Pydantic\\n(texto → petición)", fillcolor="#f3efe8"];
    k [label="Catálogo\\n(costo real OECE)"]; r [label="Riesgo y\\ncosto de esperar"];
    d [label="Opciones, mandato\\ny ruta"]; }
  subgraph cluster_3 { label="3 · Llega a quien decide"; fontname="Helvetica"; fontsize=12; color="#e1e0d9";
    t [label="🤝 Relacionista\\n(fondo pre-aprobado)"]; s [label="Superintendente\\n≤ US$ 50 mil"];
    g [label="Gerente\\n≤ US$ 1 M"]; cg [label="Comité de\\nGerencia General"]; }
  a -> w; b -> o; w -> x; o -> x; c -> x; x -> k; x -> r; k -> d; r -> d;
  d -> t [label="pequeño"]; d -> s; d -> g; d -> cg [label="grande"];
  s -> g [label="plazo vencido", style=dashed]; g -> cg [label="plazo vencido", style=dashed];
}
""", width="stretch")
st.markdown(f"""
| Paso | Antes | Con Chasqui |
|---|---|---|
| Registrar lo que pasó en la comunidad | Cuaderno, luego pasar a limpio y escribir un informe (horas o días) | Grabar un audio (minutos) |
| Entender y costear la petición | Analista + cotizaciones de ingeniería (semanas) | Transcripción, extracción y costo del catálogo (segundos) |
| Llegar a quien decide | Correo, reunión, comité mensual | Bandeja del nivel que corresponde, con plazo según el riesgo |
| Del registro a la decisión (🧪 demo) | **{med['antes_dias']:.0f} días** (mediana antes del piloto) | **{horas_txt(med['despues_horas'])}** (mediana del piloto) |
""")

# --- Herramientas del curso
st.subheader("Qué herramienta hace cada cosa")
st.dataframe(pd.DataFrame([
    ("Whisper (faster-whisper, modelo abierto)", "Voz → texto en el servidor, con detector de voz y vocabulario", "13 · De la voz al texto"),
    ("LLM DeepSeek con salida JSON + Pydantic", "Texto → petición ligada al catálogo; Python recalcula fechas y "
     "revisa amenazas (99 % de aciertos en la evaluación)", "08 · LLMs y salidas estructuradas"),
    ("RapidOCR (PP-OCR) + PyMuPDF", "Foto o PDF del memorial → texto, con triaje", "10 · Document AI"),
    ("API OCDS del OECE y API del BCRP", "Costo real de 8 mil obras y tipo de cambio", "03 · Scraping y APIs"),
    ("Hugging Face Hub", "Pobreza distrital del dataset del curso y modelos de Whisper", "09 · Hugging Face"),
    ("GeoJSON + Folium", "Mapas por mina con la pobreza real por distrito", "06 · Geoespacial"),
    ("Streamlit + Altair", "Esta app: bandeja, ficha, plan, catálogo y personal", "05 · Dashboards"),
    ("Edge TTS (voz sintética peruana)", "Notas de voz de ejemplo y prueba de Whisper", "15 · Del texto a la voz"),
    ("Servidor MCP (FastMCP) + skill", "Chasqui dentro de Claude: el gerente pregunta y Claude consulta los datos", "04 MCP · 16 Skills"),
    ("Streamlit Cloud, pytest y evaluación (WER, reglas vs IA)", "Publicación y medición de calidad", "12 · Despliegue y evaluación"),
], columns=["Herramienta", "Para qué", "Sesión del curso"]), hide_index=True, width="stretch")

# --- Modelo y ajustes
st.subheader("El modelo de riesgo y sus supuestos")
st.markdown("""
- **Índice de riesgo de paralización (0 a 100)** = suma ponderada de ocho factores, cada uno de 0 a 1.
- **Probabilidad de paro en 30 días** = 1 / (1 + e^(−(índice − 60)/8)), con tope de 95 %.
- **Pérdida si ocurre** = costo por día de la unidad × parte de la operación que la comunidad puede detener ×
  duración típica del paro.
- **Costo de esperar un día** = cuánto sube la pérdida esperada si se responde un día después. Pasado el plazo que
  dio la comunidad, el riesgo diario se duplica.
- **Valor neto de una opción** = pérdida evitada − costo − costo de contagio (pagar sobre 1.3 veces la referencia
  hace que otras comunidades lo tomen como precio).

Todos son 📐 supuestos para el demo: en un piloto se calibran con el historial de paros de la mina.
""")
with st.expander("⚙️ Ajustar el modelo (se guarda para todos los que usan este demo)"):
    pesos = db.ajuste("pesos_riesgo", dict(cfg.riesgo["pesos"]))
    cols = st.columns(4)
    nuevos = {k: cols[i % 4].slider(FACTORES[k], 0.0, 0.5, float(pesos[k]), 0.01, key=f"peso_{k}")
              for i, k in enumerate(pesos)}
    st.caption(f"Los pesos suman {sum(nuevos.values()):.2f}; el índice se normaliza a 100.")
    cols = st.columns(3)
    costos = {m["id"]: cols[i].number_input(f"Costo por día · {m['nombre']} (US$)", 100_000, 20_000_000,
                                            int(db.costo_dia(m["id"])), 100_000, key=f"cd_{m['id']}",
                                            help=m["costo_dia_nota"])
              for i, m in enumerate(db.minas())}
    if st.button("Guardar ajustes"):
        db.guardar_ajuste("pesos_riesgo", nuevos)
        for k, v in costos.items():
            db.guardar_ajuste(f"costo_dia_{k}", v)
        st.cache_data.clear()
        st.success("Ajustes guardados.")

st.subheader("Límites y hoja de ruta")
st.markdown("""
- **Quechua y aimara.** Whisper no los transcribe bien; el flujo del demo es la nota de voz del relacionista en
  castellano. El modelo MMS de Meta (sesión 13) sí los cubre, pero su licencia es no comercial: el siguiente paso es
  un modelo con licencia comercial o un acuerdo de uso.
- **Quién habla.** La separación de hablantes (pyannote, sesión 13) no corre en Streamlit Cloud; en un servidor
  propio permitiría citar a cada dirigente.
- **WhatsApp directo.** Hoy la ficha se avisa con un enlace de WhatsApp; el piloto real conecta un número de
  WhatsApp Business para que las notas de voz entren solas.
- **Datos de la mina.** Costos por día, días de paro previstos, precedentes y compromisos deben venir de la empresa.
- **Base de datos.** En Streamlit Cloud el demo vuelve a sus datos iniciales cuando la app se reinicia; un piloto
  usa PostgreSQL.
- **La app se duerme.** En el plan gratuito de Streamlit, tras 12 horas sin visitas la app se apaga; cualquiera puede
  despertarla con el botón «Yes, get this app back up!» y vuelve con los datos de demostración.
- **Personas.** Chasqui no guarda datos personales de comuneros. Los audios de ejemplo son voces sintéticas.
""")

st.divider()
c1, c2 = st.columns([1, 3])
if c1.button("↺ Reiniciar el demo", help="Borra lo registrado y vuelve a los datos de demostración."):
    db.iniciar(forzar=True)
    st.cache_data.clear()
    st.session_state.clear()
    st.success("Demo reiniciado.")
gastado = ClienteLLM(cfg).costos.total_usd()
c2.caption(f"Base del demo: {len(db.peticiones())} peticiones · gasto en IA registrado en este servidor: "
           f"US$ {gastado:.4f} (tope: US$ {cfg.tope_usd():.2f}).")
_ = (ui, usd)
