"""La ficha de una pagina: todo lo que el gerente necesita para decidir, ya resumido."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import ui
from motor import db, decision, flujo, salidas, voz
from motor.config import load_config
from motor.riesgo import FACTORES, curva
from motor.texto import horas_txt, usd

cfg = load_config()
st.title("⚖️ Ficha de decisión")

todas = db.peticiones("ORDER BY registrado DESC")
ab = ui.abiertas()
orden = list(ab["codigo"]) + [c for c in todas["codigo"] if c not in set(ab["codigo"])]
if not orden:
    st.info("No hay peticiones registradas.")
    st.stop()
etiq = todas.set_index("codigo")
elegida = st.session_state.get("ficha")
idx = orden.index(elegida) if elegida in orden else 0
codigo = st.selectbox("Petición (las abiertas primero, ordenadas por costo de esperar)", orden, index=idx,
                      format_func=lambda c: f"{c} · {etiq.loc[c, 'comunidad']} · {etiq.loc[c, 'titulo'][:70]}"
                                            f"{'' if c in set(ab['codigo']) else ' · ' + etiq.loc[c, 'estado'].lower()}")
st.session_state["ficha"] = codigo
p = db.peticion(codigo)
a = decision.analizar(p)
r = a.riesgo
abierta = p["estado"] in db.ABIERTOS
com = db.comunidad(p["comunidad_id"])
m = db.mina(p["mina"])

# --- Encabezado y plazo
st.markdown(f"### {p['titulo']}")
ui.nota(f"{codigo} · {p['comunidad']} ({com['tipo'].lower()}, {com['familias']} familias, distrito de "
        f"{com['distrito'].title()}) · {m['nombre']} · registró {p['registrado_por']} por {p['canal'].lower()} el "
        f"{pd.Timestamp(p['registrado']):%d/%m a las %H:%M} · entrada: {p['entrada']} · extracción: {p['extractor']}")
if abierta:
    if a.via_rapida:
        st.error(f"🚨 **Vía rápida**: riesgo crítico. Plazo para decidir: {a.sla_h:.0f} h. "
                 f"{ui.texto_sla(a.horas_restantes)}.", icon="⏱️")
    elif a.en_terreno:
        st.success("✅ Cabe en el fondo pre-aprobado: el relacionista puede comprometerse en terreno.", icon="🤝")
    else:
        st.info(f"Decide **{a.rol}** · plazo {a.sla_h:.0f} h según el riesgo · {ui.texto_sla(a.horas_restantes)}",
                icon="⏱️")
    if a.escalamientos:
        st.warning(f"Subió {a.escalamientos} nivel(es) solo porque venció el plazo sin decisión.", icon="⬆️")
else:
    st.success(f"**{p['estado']}** por {p['decidido_por']} el {pd.Timestamp(p['decidido']):%d/%m a las %H:%M} · "
               f"opción {p['opcion']} · {usd(p['monto_aprobado_usd'])}", icon="✅")

st.markdown(f"<div class='cq-linea'>{decision.en_una_linea(p, a)}</div>".replace("**", ""), unsafe_allow_html=True)
st.write("")

# --- 05.10 Tarjetas con los numeros que mueven la decision
c = st.columns(6)
c[0].metric("Riesgo de paralización", f"{r.irp:.0f}/100", f"{r.icono} {r.nivel}", delta_color="off", delta_arrow="off")
c[1].metric("Prob. de paro en 30 días", f"{r.p30:.0%}", "si no respondemos", delta_color="off", delta_arrow="off")
c[2].metric("Costo de esperar 1 día", usd(r.costo_demora_dia), "pérdida esperada", delta_color="off", delta_arrow="off")
c[3].metric("Pérdida si hay paro", usd(r.perdida_si_ocurre),
            f"{r.duracion:.1f} días × {r.fraccion:.0%} de la operación", delta_color="off", delta_arrow="off",
            help=f"Costo por día de {m['nombre']}: {usd(a.costo_dia)} (📐 supuesto{': ' + m['costo_dia_nota'] if m.get('costo_dia_nota') else ', editable en Mi empresa'})")
c[4].metric("Pedido", usd(a.monto_pedido), f"plazo: {r.dias_al_plazo} días" if r.dias_al_plazo is not None
            else "sin plazo", delta_color="off", delta_arrow="off")
c[5].metric("Costo real (catálogo)", usd(a.costo_catalogo),
            f"{a.monto_pedido / a.costo_catalogo:.1f}× lo pedido vs real" if a.monto_pedido and a.costo_catalogo
            else "inversión + 5 años", delta_color="off", delta_arrow="off")

izq, der = st.columns([1, 1], gap="large")
# --- Lo que dijo la comunidad
with izq:
    st.subheader("🗣️ Lo que dijo la comunidad")
    st.write(p.get("resumen") or "")
    for cita in p.get("citas") or []:
        st.markdown(f"> «{cita}»")
    if p.get("archivo"):
        ruta = cfg.demo_dir / p["archivo"]
        ruta = ruta if ruta.exists() else cfg.db_dir / p["archivo"]
        if ruta.exists():
            st.audio(str(ruta))
    if p.get("segmentos"):
        with st.expander("Transcripción con tiempos (Whisper)"):
            for sg in p["segmentos"]:
                st.markdown(f"`{voz.mmss(sg['inicio'])}` {sg['texto']}")
    elif p.get("texto") and p["texto"] != p.get("resumen"):
        with st.expander("Texto registrado"):
            st.text(p["texto"][:4000])
    if p.get("actores"):
        st.markdown("**Actores externos:** " + " ".join(ui.chip(x) for x in p["actores"]), unsafe_allow_html=True)
    if p.get("faltantes"):
        st.caption("Falta: " + ", ".join(p["faltantes"]))

# --- La solucion del catalogo y su costo, por componente
with der:
    st.subheader("🧱 La solución y su costo real")
    if a.soluciones:
        filas = []
        for i, s in enumerate(a.soluciones):
            nombre = s["nombre"] if len(s["nombre"]) <= 34 else s["nombre"][:33] + "…"
            for orden_k, (comp, clave) in enumerate((("Inversión", "inversion"), ("Equipamiento", "equipamiento"),
                                                    ("Operación", "operacion_anual"))):
                monto = s["costo"][clave] * (s["costo"]["anios"] if clave == "operacion_anual" else 1)
                filas.append({"solucion": nombre, "fila": i, "componente": comp, "k": orden_k, "usd": monto,
                              "detalle": f"{s['costo']['anios']} años" if clave == "operacion_anual" else ""})
        dfc = pd.DataFrame(filas)
        orden_c = ["Inversión", "Equipamiento", "Operación"]
        barra = alt.Chart(dfc).mark_bar(stroke="#fcfcfb", strokeWidth=2).encode(
            x=alt.X("usd:Q", stack="zero", title="US$ (inversión + equipamiento + operación)",
                    axis=alt.Axis(format="~s", tickCount=5)),
            y=alt.Y("solucion:N", title=None, sort=alt.SortField("fila"), axis=alt.Axis(labelLimit=230),
                    scale=alt.Scale(paddingInner=0.35)),
            color=alt.Color("componente:N", title=None, sort=orden_c,
                            scale=alt.Scale(domain=orden_c, range=[ui.AZUL, ui.NARANJA, ui.AQUA])),
            order=alt.Order("k:Q"),
            tooltip=[alt.Tooltip("solucion:N", title="Solución"), alt.Tooltip("componente:N", title="Componente"),
                     alt.Tooltip("detalle:N", title=""), alt.Tooltip("usd:Q", title="US$", format=",.0f")])
        st.altair_chart(ui._base(barra, 44 * len(a.soluciones) + 70), width="stretch")
        tabla = pd.DataFrame([{"Solución": f"{s['icono']} {s['nombre']}", "Cantidad": f"{s['cantidad']:g} {s['unidad']}",
                               "Total": s["costo"]["total"], "Beneficiarios": s["beneficiarios"],
                               "Plazo": f"{s['plazo_meses']} meses", "Ejecuta": s["ejecutor"],
                               "Inversión": ui.tipo(s["costo"]["tipos"]["inversion"])} for s in a.soluciones])
        st.dataframe(tabla, hide_index=True, width="stretch",
                     column_config={"Total": ui.usd_col("Total 5 años"),
                                    "Inversión": st.column_config.TextColumn("Dato de inversión")})
        ui.nota("🔎 calculado: mediana de obras iguales contratadas por el Estado (OECE, 12 meses) · 📐 supuesto "
                "editable. Detalle en el Catálogo.")
    else:
        st.info("La petición no calza con ninguna solución del catálogo: se costea con precedentes o se pide "
                "información.")

# --- 05.11 Grafico: pedido, costo real, precedentes y mandato en una misma regla
st.subheader("📏 ¿Cuánto es justo?")
puntos = [("Pedido por la comunidad", a.monto_pedido), ("Costo real (catálogo)", a.costo_catalogo),
          ("Acordado antes en casos parecidos", a.referencia_precedentes)]
dfp = pd.DataFrame([{"que": q, "usd": v, "cero": 0.0, "etq": usd(v)} for q, v in puntos if v])
if not dfp.empty:
    orden_q = list(dfp["que"])
    eje_y = alt.Y("que:N", sort=orden_q, title=None, axis=alt.Axis(labelLimit=260))
    base_ch = alt.Chart(dfp)
    capas = []
    con_mandato = a.recomendada.letra == "C" or bool(a.banda_alta and a.monto_pedido and a.monto_pedido > a.banda_alta)
    if con_mandato:
        banda = pd.DataFrame([{"x1": a.mandato["apertura"], "x2": a.mandato["techo"]}])
        capas.append(alt.Chart(banda).mark_rect(color=ui.AZUL_CLARO, opacity=0.7).encode(
            x=alt.X("x1:Q"), x2="x2:Q", tooltip=[alt.Tooltip("x1:Q", title="Abrir en", format=",.0f"),
                                                 alt.Tooltip("x2:Q", title="Techo", format=",.0f")]))
    capas.append(base_ch.mark_rule(color=ui.BASE, strokeWidth=2).encode(x=alt.X("cero:Q"), x2="usd:Q", y=eje_y))
    capas.append(base_ch.mark_circle(size=170, color=ui.AZUL, opacity=1, stroke="white", strokeWidth=2).encode(
        x=alt.X("usd:Q", title="US$", axis=alt.Axis(format="~s")), y=eje_y,
        tooltip=[alt.Tooltip("que:N", title=""), alt.Tooltip("usd:Q", title="US$", format=",.0f")]))
    capas.append(base_ch.mark_text(align="left", dx=12, color=ui.TINTA2, fontSize=12).encode(
        x="usd:Q", y=eje_y, text="etq:N"))
    st.altair_chart(ui._base(alt.layer(*capas), 60 * len(dfp) + 60), width="stretch")
    ui.nota("La franja celeste es el mandato: el rango en el que el negociador puede cerrar en la mesa sin volver "
            "a pedir aprobación." if con_mandato else
            "Cada punto es una referencia. Lo pedido cerca del costo real es consistente; muy por encima crea "
            "un precio que otras comunidades tomarán como referencia.")

g1, g2 = st.columns(2, gap="large")
# --- 05.12 Grafico: por que este riesgo (aporte de cada factor al indice)
with g1:
    st.subheader("❓ ¿Por qué este riesgo?")
    dff = pd.DataFrame([{"factor": FACTORES[k], "puntos": v} for k, v in r.aportes.items()])
    st.altair_chart(ui.barras_h(dff, "puntos", "factor", "Puntos del índice (total 100)", ".1f", alto=240),
                    width="stretch")
    ui.nota("📐 Pesos del modelo, editables en Configuración. El factor de zona usa los conflictos que la "
            "Defensoría del Pueblo registra en el departamento (✅ fuente).")

# --- 05.13 Grafico: cuanto cuesta esperar
with g2:
    st.subheader("⏳ ¿Cuánto cuesta esperar?")
    reg = pd.Timestamp(p["registrado"])
    dl = (pd.Timestamp(p["plazo"]) - reg.normalize()).days if p.get("plazo") else None
    cv = pd.DataFrame(curva(r, dl, 45))
    linea = alt.Chart(cv).mark_line(color=ui.AZUL, strokeWidth=2).encode(
        x=alt.X("dia:Q", title="Días desde el registro hasta responder"),
        y=alt.Y("perdida:Q", title="Pérdida esperada (US$)", axis=alt.Axis(format="~s")),
        tooltip=[alt.Tooltip("dia:Q", title="Día"), alt.Tooltip("perdida:Q", title="US$", format=",.0f")])
    marcas = [{"x": r.dias_esperando, "t": "hoy"}] + ([{"x": dl, "t": "plazo de la comunidad"}] if dl is not None else [])
    mk = pd.DataFrame(marcas)
    reglas = alt.Chart(mk).mark_rule(color=ui.MUTED, strokeDash=[4, 4]).encode(x="x:Q")
    textos = alt.Chart(mk).mark_text(align="left", dx=4, dy=-4, color=ui.TINTA2, fontSize=11).encode(
        x="x:Q", y=alt.value(10), text="t:N")
    st.altair_chart(ui._base(linea + reglas + textos, 240), width="stretch")
    ui.nota("Pasado el plazo que dio la comunidad, el riesgo diario se duplica (📐 supuesto).")

# --- Opciones y recomendacion
st.subheader("🧭 Opciones")
dfo = pd.DataFrame([{"Opción": f"{'⭐ ' if o.letra == a.recomendada.letra else ''}{o.letra} · {o.nombre}",
                     "Costo": o.costo, "Pérdida evitada": o.evitada, "Contagio": o.contagio, "Valor neto": o.neto,
                     "Equidad": o.equidad, "Detalle": o.detalle} for o in a.opciones])
st.dataframe(dfo, hide_index=True, width="stretch",
             column_config={"Costo": ui.usd_col("Costo"), "Pérdida evitada": ui.usd_col("Pérdida evitada"),
                            "Contagio": ui.usd_col("Contagio", "Costo de que otras comunidades tomen lo pagado "
                                                              "sobre la referencia como su nuevo precio"),
                            "Valor neto": ui.usd_col("Valor neto"),
                            "Detalle": st.column_config.TextColumn("Detalle", width="large")})
st.info(f"⭐ **Recomendamos {a.recomendada.letra} · {a.recomendada.nombre}.** {a.por_que}", icon="💡")
if a.recomendada.letra == "C":
    st.markdown(f"**Mandato de negociación:** abrir en **{usd(a.mandato['apertura'])}**, objetivo "
                f"**{usd(a.mandato['objetivo'])}**, techo **{usd(a.mandato['techo'])}**. El negociador cierra en "
                "la misma reunión dentro de ese rango, sin volver a pedir permiso.")
for n in a.notas:
    st.caption("• " + n)
ui.nota("El riesgo de paro ordena la fila y fija el plazo; lo que se ofrece lo deciden el costo real y los "
        "precedentes. Así el sistema no premia las amenazas.")

if not a.precedentes.empty:
    with st.expander(f"📚 Precedentes parecidos ({len(a.precedentes)})"):
        st.dataframe(a.precedentes[["anio", "comunidad", "descripcion", "beneficiarios", "monto_usd",
                                    "usd_por_beneficiario", "resultado"]],
                     hide_index=True, width="stretch",
                     column_config={"anio": st.column_config.NumberColumn("Año", format="%d"),
                                    "monto_usd": ui.usd_col("Monto"), "usd_por_beneficiario": ui.usd_col("Por beneficiario"),
                                    "descripcion": st.column_config.TextColumn("Acuerdo", width="large")})
        ui.nota("Acuerdos anteriores de la empresa." + ui.demo("🧪 Banco de acuerdos de demostración."))

# --- 05.14 Decidir: segun el rol, con un clic
st.divider()
st.subheader("✍️ Decidir")
rol = st.session_state.get("rol", ui.VER_TODO)
if not abierta:
    st.caption("Esta petición ya tiene decisión.")
else:
    puede = rol in (ui.VER_TODO, a.rol) or (a.en_terreno and rol == ui.RELACIONISTA)
    if not puede:
        st.warning(f"Esta decisión le corresponde a **{a.rol}**. Estás viendo como {rol}.", icon="🔒")
    d1, d2, d3 = st.columns(3)
    letras = [o.letra for o in a.opciones if o.letra != "E"]
    with d1:
        op = st.radio("Opción", letras, index=letras.index(a.recomendada.letra) if a.recomendada.letra in letras else 0,
                      format_func=lambda x: next(f"{o.letra} · {o.nombre}" for o in a.opciones if o.letra == x),
                      key=f"op_{codigo}")
        o_sel = next(o for o in a.opciones if o.letra == op)
        monto = st.number_input("Monto aprobado (US$)", min_value=0.0, value=float(round(o_sel.costo, -2)),
                                step=1000.0, format="%.0f", key=f"monto_{codigo}")
        if st.button("✅ Aprobar", type="primary", disabled=not puede, key=f"ok_{codigo}"):
            quien = a.rol if rol == ui.VER_TODO else rol
            flujo.decidir(codigo, op, quien, monto, a.mandato["techo"] if op == "C" else None)
            st.toast(f"Decisión registrada: {op} · {usd(monto)}", icon="✅")
            st.rerun()
    with d2:
        que = st.text_input("Pedir información a terreno o a otra área", key=f"info_{codigo}",
                            placeholder="Ej.: registro de caudales 2023-2026 (Medio Ambiente)")
        if st.button("⏸️ Pedir información", disabled=not puede or not que, key=f"bt_info_{codigo}"):
            flujo.pedir_informacion(codigo, a.rol if rol == ui.VER_TODO else rol, que)
            st.rerun()
        ui.nota("Mientras se espera la información, el plazo queda en pausa.")
    with d3:
        st.markdown("**Avisar y documentar**")
        msg = salidas.mensaje_whatsapp(p, a, cfg.proyecto["repo"])
        st.link_button("📲 Avisar por WhatsApp", salidas.link_whatsapp(msg), width="stretch")
        st.download_button("📄 Ficha en Word (1 página)", salidas.ficha_docx(p, a, decision.en_una_linea(p, a)),
                           f"ficha_{codigo}.docx", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        st.download_button("✉️ Carta de respuesta a la comunidad",
                           salidas.carta_docx(p, a, a.rol, db.empresa()["nombre"]), f"carta_{codigo}.docx",
                           width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")

# --- 05.15 Trazabilidad: cada paso con su hora
with st.expander("🕒 Trazabilidad: de terreno a la decisión"):
    ev = db.eventos(codigo)
    if not ev.empty:
        t0 = ev["ts"].min()
        ev["desde el registro"] = (ev["ts"] - t0).dt.total_seconds().map(lambda s: horas_txt(s / 3600) if s else "—")
        st.dataframe(ev[["ts", "actor", "accion", "detalle", "desde el registro"]], hide_index=True,
                     width="stretch",
                     column_config={"ts": st.column_config.DatetimeColumn("Hora", format="DD/MM HH:mm:ss")})
        if p.get("decidido") is not None and pd.notna(p.get("decidido")):
            total = (pd.Timestamp(p["decidido"]) - pd.Timestamp(p["registrado"])).total_seconds() / 3600
            st.markdown(f"**Del registro a la decisión: {horas_txt(total)}.**")
