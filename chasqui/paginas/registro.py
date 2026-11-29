"""Paso 1 y 2 del flujo: el relacionista registra; Chasqui transcribe, entiende, costea y enruta."""

from __future__ import annotations

import json
import time
from datetime import timedelta

import pandas as pd
import streamlit as st

import ui
from motor import catalogo as cat
from motor import db, decision, documentos, flujo, voz
from motor.config import load_config
from motor.esquemas import Pedido
from motor.riesgo import BASES, MEDIDAS
from motor.texto import usd

cfg = load_config()
st.title("🎙️ Registro en terreno")
st.markdown("Graba o sube lo que escuchaste en la comunidad. **Nadie tiene que transcribir ni escribir un informe**: "
            "Chasqui convierte el audio en una petición con su costo real, su riesgo y la persona que debe decidir.")

# --- 05.3 Contexto del registro: unidad, relacionista, canal y cuando ocurrio
minas = [m["id"] for m in db.minas()]
filtro = ui.mina_filtro()
for k, validos in (("reg_mina", minas), ("reg_relac", db.relacionistas()), ("reg_com", ["auto"] + list(db.comunidades()["id"]))):
    if st.session_state.get(k) not in validos + [None]:  # la empresa cambio desde la ultima visita
        st.session_state.pop(k)
c1, c2, c3, c4 = st.columns(4)
mina_id = c1.selectbox("Unidad", minas, index=minas.index(filtro) if filtro in minas else 0,
                       format_func=lambda m: db.mina(m)["nombre"], key="reg_mina")
relac = c2.selectbox("Relacionista", db.relacionistas(mina_id), key="reg_relac")
canal = c3.selectbox("Canal", ["Asamblea comunal", "Reunión con junta directiva", "Carta o memorial",
                               "Llamada o WhatsApp", "Visita domiciliaria", "Mesa de diálogo",
                               "Reunión con autoridades"], key="reg_canal")
cuando = c4.selectbox("¿Cuándo ocurrió?", ["Hace menos de 1 hora", "Hace unas horas", "Ayer", "Hace 2 a 7 días"],
                      key="reg_cuando")
OFFSET = {"Hace menos de 1 hora": 0.5, "Hace unas horas": 4, "Ayer": 24, "Hace 2 a 7 días": 96}
coms = db.comunidades()
coms_mina = coms[coms["mina"] == mina_id]
com_sel = st.selectbox("Comunidad", ["auto"] + list(coms_mina["id"]), key="reg_com",
                       format_func=lambda c: "🔎 Que Chasqui la detecte en el audio o el texto" if c == "auto"
                       else coms_mina.set_index("id").loc[c, "nombre"])

# --- 05.4 Entrada: microfono, archivo de audio, foto o PDF, texto o ejemplos
notas_demo = json.loads((cfg.demo_dir / "notas.json").read_text(encoding="utf-8"))
con_ejemplos = ui.es_demo()  # los ejemplos hablan de las comunidades ficticias del demo
pestanas = st.tabs(["🎙️ Grabar", "📎 Subir audio (WhatsApp, mp3…)", "📄 Foto o PDF", "⌨️ Escribir"]
                   + (["🧪 Ejemplos para el demo"] if con_ejemplos else []))
t_mic, t_audio, t_doc, t_txt = pestanas[:4]
t_ej = pestanas[4] if con_ejemplos else None
ejemplo_com = coms_mina["nombre"].iloc[0] if len(coms_mina) else "comunidad"
with t_mic:
    grabado = st.audio_input("Graba la nota de voz (en castellano)", key="reg_mic")
    ui.nota("En el celular funciona igual: abre esta página, toca el micrófono y habla. Al terminar, toca de nuevo.")
with t_audio:
    subido = st.file_uploader("Nota de voz", type=voz.FORMATOS, key="reg_audio",
                              help="Las notas de voz de WhatsApp (.opus/.ogg), del iPhone (.m4a) o cualquier .mp3/.wav.")
with t_doc:
    doc = st.file_uploader("Foto del memorial o del acta, o un PDF", type=["jpg", "jpeg", "png", "webp", "pdf"],
                           key="reg_doc")
with t_txt:
    escrito = st.text_area("Notas de campo", key="reg_texto", height=140,
                           placeholder=f"Ej.: En asamblea, la {ejemplo_com} pidió una antena de celular y mejorar 8 km "
                                       "del camino vecinal. Estiman S/ 4.5 millones. Dan 15 días de plazo…")
usar_ej, ruta_ej = False, None
if t_ej is not None:
    with t_ej:
        st.caption("🧪 Notas de voz sintéticas (voz generada con IA a partir de un texto escrito para el demo) y un "
                   "memorial ficticio. Sirven para probar el flujo completo sin datos de personas reales.")
        opciones = [n for n in notas_demo if n["uso"] == "demo"] + [{"archivo": "memorial_mayu_pata.jpg",
                                                                     "titulo": "Memorial escaneado de C.C. Mayu Pata"}]
        ej = st.radio("Ejemplo", range(len(opciones)), format_func=lambda i: opciones[i]["titulo"], key="reg_ej")
        ruta_ej = cfg.demo_dir / opciones[ej]["archivo"]
        if ruta_ej.suffix == ".mp3":
            st.audio(str(ruta_ej))
        else:
            st.image(str(ruta_ej), width=320)
        usar_ej = st.toggle("Usar este ejemplo", key="reg_usar_ej")

with st.expander("⚙️ Opciones de procesamiento"):
    o1, o2 = st.columns(2)
    modelo_voz = o1.radio("Modelo de voz (Whisper)", cfg.voz["modelos_disponibles"], horizontal=True,
                          key="reg_modelo", help="small acierta más en nombres y montos; base es más rápido.")
    usar_ia = o2.toggle("Usar IA para entender la petición (si hay clave)", True, key="reg_ia")

# Que entrada se usa (la primera que exista, en este orden)
fuente, nombre, contenido, tipo_entrada = None, None, None, None
if usar_ej:
    fuente, nombre = "ejemplo", ruta_ej.name
    contenido = ruta_ej.read_bytes()
    tipo_entrada = "audio" if ruta_ej.suffix == ".mp3" else "foto"
elif grabado is not None:
    fuente, nombre, contenido, tipo_entrada = "micrófono", "grabacion.wav", grabado.getvalue(), "audio"
elif subido is not None:
    fuente, nombre, contenido, tipo_entrada = "archivo", subido.name, subido.getvalue(), "audio"
elif doc is not None:
    fuente, nombre, contenido = "documento", doc.name, doc.getvalue()
    tipo_entrada = "pdf" if doc.name.lower().endswith(".pdf") else "foto"
elif escrito.strip():
    fuente, nombre, contenido, tipo_entrada = "texto", None, escrito.encode(), "texto"

if fuente:
    st.caption(f"Entrada: **{fuente}**{' · ' + nombre if nombre else ''}")


# ===== HERRAMIENTA 13 · De la voz al texto =====
# --- 13.4 En la app: transcribir, leer o tomar el texto; luego extraer, costear y enrutar
@st.cache_resource(show_spinner=False)
def _modelo(nombre_modelo: str):
    return voz.modelo(nombre_modelo)


if st.button("⚡ Procesar", type="primary", disabled=fuente is None):
    t_inicio = time.perf_counter()
    tr, texto, archivo = None, "", None
    with st.status("Procesando…", expanded=True) as s:
        if tipo_entrada == "audio":
            st.write(f"🎧 Transcribiendo con Whisper {modelo_voz} (modelo abierto, en este servidor)…")
            _modelo(modelo_voz)
            t = voz.transcribir(contenido, db.nombres_propios(), modelo_voz)
            tr, texto = t.a_dict(), t.texto
            st.write(f"✓ {t.duracion_seg:.0f} s de audio transcritos en {t.segundos_proceso:.1f} s "
                     f"(idioma detectado: {t.idioma}, {t.prob_idioma:.0%})")
            archivo = nombre
        elif tipo_entrada in ("foto", "pdf"):
            st.write("📄 Leyendo el documento (triaje y OCR solo donde hace falta)…")
            d = documentos.leer(contenido, nombre)
            texto = d["texto"]
            st.write(f"✓ {d['paginas']} página(s) · {d['paginas_ocr']} con OCR · {d['motor']} · {d['segundos']} s")
        else:
            texto = contenido.decode()
        if not texto.strip():
            s.update(label="No se encontró texto ni voz en la entrada", state="error")
            st.stop()
        st.write("🧠 Entendiendo la petición…")
        b = flujo.borrador_desde_texto(texto, mina_id, canal, relac, tipo_entrada, tr, archivo, usar_ia,
                                       None if com_sel == "auto" else com_sel)
        st.write(f"✓ {b['meta']['extractor']} en {b['meta'].get('segundos', 0):.1f} s"
                 + (f" · US$ {b['meta']['costo_usd']:.4f}" if b['meta'].get('costo_usd') else ""))
        for ajuste in b["meta"].get("ajustes", []):
            st.write(f"🐍 Python corrigió a la IA: {ajuste}")
        if b.get("relacionista_detectado"):
            st.write(f"👤 Se presentó en la nota: {b['relacionista_detectado']}")
        if b["meta"].get("aviso"):
            st.write(f"ℹ️ {b['meta']['aviso']}")
        st.write("🧮 Costeando con el catálogo, midiendo el riesgo y buscando quién decide…")
        b["segundos_total"] = round(time.perf_counter() - t_inicio, 1)
        b["fuente"] = fuente
        b["contenido_audio"] = contenido if tipo_entrada == "audio" else None
        b["ocurrido_h"] = OFFSET[cuando]
        st.session_state["borrador"] = b
        s.update(label=f"Listo en {b['segundos_total']:.0f} segundos", state="complete", expanded=False)
    st.session_state.pop("registrada", None)

# --- 05.5 Revision humana: el relacionista corrige lo que la maquina entendio mal
b = st.session_state.get("borrador")
if b and not st.session_state.get("registrada"):
    e = b["extraido"]
    st.divider()
    st.subheader("Revisa y envía")
    if b["meta"].get("aviso"):
        st.info(b["meta"]["aviso"], icon="ℹ️")
    if not b["comunidad_id"]:
        st.warning("No pude identificar la comunidad: elígela abajo.", icon="🔎")
    ids = list(coms_mina["id"]) if b["comunidad_id"] in set(coms_mina["id"]) or not b["comunidad_id"] \
        else list(coms["id"])
    nombres = coms.set_index("id")["nombre"].to_dict()
    sols = cat.catalogo()
    etiquetas = {s.id: f"{s.icono} {s.nombre}" for s in sols.values() if not s.oculto}
    todos_relac = [(r, m["nombre"]) for m in db.minas() for r in db.relacionistas(m["id"])]
    nombres_relac = [r for r, _ in todos_relac]
    with st.form("revision"):
        f1, f2, f3 = st.columns([1, 1, 2])
        com_id = f1.selectbox("Comunidad", ids, index=ids.index(b["comunidad_id"]) if b["comunidad_id"] in ids else 0,
                              format_func=lambda c: nombres[c])
        quien = f2.selectbox("Registra", nombres_relac,
                             index=nombres_relac.index(b["registrado_por"]) if b["registrado_por"] in nombres_relac
                             else 0, format_func=lambda r: f"{r} · {dict(todos_relac)[r].replace('Unidad ', '')}")
        titulo = f3.text_input("Qué piden (título)", e.titulo)
        resumen = st.text_area("Resumen para el gerente", e.resumen, height=80)
        g1, g2, g3, g4 = st.columns(4)
        moneda = g1.radio("Moneda", ["PEN", "USD"], index=0 if (e.moneda or "PEN") == "PEN" else 1, horizontal=True,
                          format_func=lambda m: "S/" if m == "PEN" else "US$")
        monto = g2.number_input("Monto que mencionan", min_value=0.0, value=float(e.monto_pedido or 0), step=1000.0,
                                format="%.0f")
        ben = g3.number_input("Beneficiarios", min_value=0, value=int(e.beneficiarios or 0), step=1)
        plazo = g4.number_input("Plazo que dieron (días)", min_value=-1, value=int(e.plazo_dias if e.plazo_dias
                                                                                     is not None else -1),
                                help="-1 = no dieron plazo")
        h1, h2, h3 = st.columns(3)
        medida = h1.selectbox("Medida anunciada", list(MEDIDAS), index=list(MEDIDAS).index(e.medida))
        tension = h2.slider("Tensión (1 a 5)", 1, 5, int(e.tension))
        base = h3.selectbox("Base del reclamo", list(BASES), index=list(BASES).index(e.base))
        st.markdown("**Lo que piden, en soluciones del catálogo**")
        fam = int(coms.set_index("id").loc[b["comunidad_id"], "familias"]) if b["comunidad_id"] else 200
        monto_usd = (e.monto_pedido or 0) / (cat.tc() if (e.moneda or "PEN") == "PEN" else 1)
        tabla = pd.DataFrame([{"solucion": etiquetas.get(p.solucion_id),
                               "cantidad": p.cantidad or cat.cantidad_para(p.solucion_id, fam, e.beneficiarios,
                                                                           monto_usd)}
                              for p in e.pedidos if p.solucion_id in etiquetas] or [{"solucion": None, "cantidad": None}])
        editada = st.data_editor(tabla, num_rows="dynamic", width="stretch", hide_index=True,
                                 column_config={"solucion": st.column_config.SelectboxColumn(
                                     "Solución", options=list(etiquetas.values()), width="large"),
                                     "cantidad": st.column_config.NumberColumn(
                                         "Cantidad", help="Vacío = Chasqui calcula una cantidad razonable")})
        enviar = st.form_submit_button("✅ Registrar y enviar a quien decide", type="primary")

    inv = {v: k for k, v in etiquetas.items()}
    pedidos = [Pedido(solucion_id=inv[r["solucion"]], descripcion=r["solucion"].split(" ", 1)[1],
                      cantidad=None if pd.isna(r["cantidad"]) else float(r["cantidad"]))
               for _, r in editada.iterrows() if r["solucion"] in inv]
    e2 = e.model_copy(update={"titulo": titulo, "resumen": resumen, "moneda": moneda,
                              "monto_pedido": monto or None, "beneficiarios": ben or None,
                              "plazo_dias": None if plazo < 0 else int(plazo), "medida": medida, "tension": tension,
                              "base": base, "pedidos": pedidos})
    b2 = {**b, "extraido": e2, "comunidad_id": com_id, "registrado_por": quien}
    ahora = db.ahora()
    p = flujo.a_peticion(b2, ahora, ahora - timedelta(hours=b["ocurrido_h"]))
    a = decision.analizar(p, ahora)

    # Vista previa: asi llegara a quien decide
    st.markdown("##### Así llegará a quien decide")
    st.markdown(f"<div class='cq-linea'>{decision.en_una_linea(p, a)}</div>".replace("**", ""),
                unsafe_allow_html=True)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Riesgo de paralización", f"{a.riesgo.icono} {a.riesgo.irp:.0f}/100", a.riesgo.nivel,
              delta_color="off", delta_arrow="off")
    m2.metric("Costo de esperar 1 día", usd(a.riesgo.costo_demora_dia))
    m3.metric("Costo real (catálogo)", usd(a.costo_catalogo), f"pedido: {usd(a.monto_pedido)}", delta_color="off", delta_arrow="off")
    m4.metric("Decide", ui.rol_corto(a.rol), f"plazo: {a.sla_h:.0f} h" if a.sla_h else "en el acto",
              delta_color="off", delta_arrow="off", help=a.rol)
    if a.en_terreno:
        st.success("Cabe en el **fondo pre-aprobado**: puedes comprometerte en la misma reunión, sin esperar a nadie.",
                   icon="✅")

    if enviar:
        codigo = p["codigo"]
        if b.get("contenido_audio") and b.get("fuente") != "ejemplo":
            extension = "." + b["archivo"].rsplit(".", 1)[-1] if b.get("archivo") else ".wav"
            dest = cfg.db_dir / "audios" / f"{codigo}{extension}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b["contenido_audio"])
            p["archivo"] = str(dest.relative_to(cfg.db_dir))
        a = flujo.registrar(p)
        st.session_state["registrada"] = {"codigo": codigo, "rol": a.rol, "en_terreno": a.en_terreno,
                                          "segundos": b["segundos_total"], "costo": a.recomendada.costo,
                                          "letra": a.recomendada.letra, "quien": p["registrado_por"]}
        st.session_state.pop("borrador", None)
        st.rerun()

    if b.get("transcripcion"):
        with st.expander("📝 Transcripción con tiempos"):
            for sg in b["transcripcion"]["segmentos"]:
                st.markdown(f"`{voz.mmss(sg['inicio'])}` {sg['texto']}")
    elif b.get("texto"):
        with st.expander("📝 Texto leído"):
            st.text(b["texto"][:5000])

r = st.session_state.get("registrada")
if r:
    st.success(f"**{r['codigo']} registrada.** Procesada en {r['segundos']:.0f} s y enviada a la bandeja de "
               f"**{r['rol']}**. Sin Chasqui, este paso (pasar a limpio, informe, análisis, comité) tomaba semanas.",
               icon="📯")
    a1, a2, _ = st.columns([1, 1, 2])
    if a1.button("⚖️ Ver la ficha de decisión", type="primary"):
        ui.ir_a_ficha(r["codigo"])
    if r["en_terreno"] and a2.button("🤝 Comprometer en terreno ahora"):
        flujo.decidir(r["codigo"], r["letra"], r.get("quien", "Relacionista") + " (en terreno)",
                      r["costo"], None, "Fondo pre-aprobado", estado="Comprometida en terreno")
        st.session_state["registrada"]["en_terreno"] = False
        st.toast("Compromiso registrado en el acto con el fondo pre-aprobado.", icon="🤝")
        st.rerun()
