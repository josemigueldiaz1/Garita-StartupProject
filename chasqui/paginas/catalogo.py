"""Catalogo de soluciones con sus costos (4.1 del encargo)."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import ui
from motor import catalogo as cat
from motor import db
from motor.config import load_config
from motor.texto import pen, usd

cfg = load_config()
st.title("📚 Catálogo de soluciones")
tc_info = cat.tipo_cambio()
meta = db.meta("oece")
st.markdown("Las peticiones típicas de las comunidades y una solución para cada una, con **todos sus costos**: "
            "inversión (construcción o compra), equipamiento y operación y mantenimiento. Las obras toman su costo "
            f"de **{meta.get('obras', 0):,} obras reales contratadas por el Estado** ({meta.get('meses', '')}, OECE).")

tabla = cat.tabla()
cats = cat.categorias()
k1, k2, k3, k4 = st.columns(4)
k1.metric("Soluciones", len(tabla), f"{len(cats)} categorías", delta_color="off", delta_arrow="off")
k2.metric("Con costo de obras reales", int((tabla["tipo_inversion"] == "calculado").sum()),
          "🔎 mediana OECE", delta_color="off", delta_arrow="off")
k3.metric("Tipo de cambio", f"S/ {tc_info['tipo_cambio']:.3f}", f"{ui.tipo(tc_info['tipo_dato'])} BCRP",
          delta_color="off", delta_arrow="off", help=f"Promedio de 30 días del tipo de cambio interbancario venta "
                                  f"({tc_info.get('periodo', '')}).")
k4.metric("Horizonte de costo", f"{cfg.decision['anios_horizonte']} años", "inversión + operación", delta_color="off", delta_arrow="off")

sel_cats = st.pills("Categoría", list(cats), selection_mode="multi", default=list(cats), key="cat_pills",
                    format_func=lambda c: f"{cats[c]} {cat.etiqueta_categoria(c)}")
vista = tabla[tabla["categoria"].isin(sel_cats or list(cats))].copy()
vista["solucion_txt"] = vista["icono"] + " " + vista["solucion"]
for col in ("inversion", "equipamiento", "operacion"):
    vista[f"t_{col}"] = vista[f"tipo_{col}"].map(lambda t: ui.tipo(t).split(" ")[0])
st.dataframe(
    vista[["solucion_txt", "unidad", "inversion_usd", "t_inversion", "equipamiento_usd", "t_equipamiento",
           "operacion_anual_usd", "t_operacion", "anios", "total_usd", "plazo_meses", "oxi", "ejecutor"]],
    hide_index=True, width="stretch", height=min(38 * (len(vista) + 1), 640),
    column_config={
        "solucion_txt": st.column_config.TextColumn("Solución", width="large"),
        "unidad": "Por", "inversion_usd": ui.usd_col("Inversión"), "t_inversion": st.column_config.TextColumn("", width="small"),
        "equipamiento_usd": ui.usd_col("Equipamiento"), "t_equipamiento": st.column_config.TextColumn("", width="small"),
        "operacion_anual_usd": ui.usd_col("Operación/año"), "t_operacion": st.column_config.TextColumn("", width="small"),
        "anios": st.column_config.NumberColumn("Años", format="%d"),
        "total_usd": ui.usd_col("Total", "Inversión + equipamiento + operación por los años indicados"),
        "plazo_meses": st.column_config.NumberColumn("Meses", format="%d", help="Tiempo de implementación (📐)"),
        "oxi": st.column_config.CheckboxColumn("OxI", help="Se puede ejecutar por Obras por Impuestos (Ley 29230)"),
        "ejecutor": st.column_config.TextColumn("Cómo se ejecuta", width="medium")})
ui.leyenda_tipos()

# --- Detalle de una solucion: que incluye, de donde sale cada cifra y la distribucion real
st.divider()
st.subheader("Detalle y calculadora")
opciones = list(vista["id"]) or list(tabla["id"])
sid = st.selectbox("Solución", opciones, format_func=lambda i: cat.solucion(i).etiqueta, key="cat_sol")
s = cat.solucion(sid)
d1, d2 = st.columns([3, 2], gap="large")
with d1:
    st.markdown(f"#### {s.etiqueta}")
    st.write(s.incluye)
    st.markdown(f"**Ejecuta:** {s.ejecutor} · **Plazo:** {s.plazo_meses} meses (📐) · **Unidad:** "
                f"{cat.UNIDADES.get(s.unidad, s.unidad)}" + (" · ✅ elegible para Obras por Impuestos" if s.oxi else ""))
    filas = []
    for nombre, comp in (("Inversión", s.inversion), ("Equipamiento", s.equipamiento),
                         ("Operación y mantenimiento (por año)", s.operacion)):
        filas.append({"Componente": nombre, "Soles": pen(comp.pen, False) if comp.pen else "—",
                      "Dólares": usd(comp.pen / cat.tc(), False) if comp.pen else "—", "Tipo": ui.tipo(comp.tipo),
                      "De dónde sale": comp.nota or "—"})
    if s.compuesto:
        st.caption("Solución compuesta: su costo es la suma de estas partes del catálogo (🔎 calculado):")
        partes = cat.costo(sid)["partes"]
        st.dataframe(pd.DataFrame([{"Parte": f"{cat.solucion(x['id']).icono} {x['nombre']}", "Cantidad": x["cantidad"],
                                    "Total": x["total"]} for x in partes]), hide_index=True, width="stretch",
                     column_config={"Total": ui.usd_col("Total 5 años"), "Cantidad": st.column_config.NumberColumn(format="%g")})
    else:
        st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch",
                     column_config={"De dónde sale": st.column_config.TextColumn(width="large")})
    if s.referencia:
        st.caption(f"Referencia pública: [{s.referencia['texto']}]({s.referencia['url']})")
with d2:
    st.markdown("**Calculadora**")
    q = st.number_input(f"Cantidad ({cat.UNIDADES.get(s.unidad, s.unidad)})", min_value=0.0, value=1.0 if s.unidad
                        not in ("sol",) else 100000.0, step=1.0, key=f"q_{sid}")
    anios = st.slider("Años de operación", 0, 10, s.anios, key=f"a_{sid}")
    c = cat.costo(sid, q, anios)
    st.markdown(f"<div class='cq-grande'>{usd(c['total'])}</div>", unsafe_allow_html=True)
    st.caption(f"Inversión {usd(c['inversion'])} + equipamiento {usd(c['equipamiento'])} + operación "
               f"{usd(c['operacion_anual'])} × {anios} años · ≈ {pen(c['total'] * cat.tc())}")

# ===== HERRAMIENTA 03 · Datos del OECE en la app =====
# --- 03.6 La distribucion real detras de la mediana: cada punto es una obra contratada
tipo_oece = next((v for k, v in [("EDU-COLEGIO", "educacion"), ("SAL-POSTA", "salud"), ("AGU-POTABLE", "agua"),
                                 ("RIE-SISTEMA", "riego"), ("INF-CAMINO", "camino"), ("INF-PUENTE", "puente"),
                                 ("INF-LOCAL", "local_comunal"), ("INF-PISTAS", "pistas"),
                                 ("INF-ELECTRIF", "electrificacion"), ("DEP-LOSA", "losa"), ("DEP-GRASS", "grass"),
                                 ("DEP-COLISEO", "coliseo"), ("DEP-PARQUE", "parque")] if k == sid), None)
if tipo_oece:
    obras = pd.read_parquet(cfg.processed_dir / "obras_oece.parquet")
    o = obras[obras["tipo"] == tipo_oece].copy()
    o["usd"] = o["monto_pen"] / cat.tc()
    o = o[o["usd"] <= o["usd"].quantile(0.95)]
    st.markdown(f"**De dónde sale la inversión: {s.inversion.n:,} obras de este tipo contratadas por el Estado**")
    puntos = alt.Chart(o).mark_circle(size=40, color=ui.AZUL, opacity=0.45).encode(
        x=alt.X("usd:Q", title="US$ por obra (contrato firmado o valor referencial)", axis=alt.Axis(format="~s")),
        y=alt.Y("jitter:Q", axis=None, title=None),
        tooltip=[alt.Tooltip("entidad:N", title="Entidad"), alt.Tooltip("departamento:N", title="Departamento"),
                 alt.Tooltip("usd:Q", title="US$", format=",.0f"), alt.Tooltip("descripcion:N", title="Obra")]
    ).transform_calculate(jitter="random()")
    est = pd.DataFrame([{"p25": s.inversion.p25 / cat.tc(), "p75": s.inversion.p75 / cat.tc(),
                         "med": s.inversion.pen / cat.tc()}])
    banda = alt.Chart(est).mark_rect(color=ui.AZUL_CLARO, opacity=0.6).encode(x="p25:Q", x2="p75:Q")
    med = alt.Chart(est).mark_rule(color=ui.TINTA, strokeWidth=2).encode(x="med:Q")
    st.altair_chart(ui._base(banda + puntos + med, 200), width="stretch")
    ui.nota(f"La franja es el rango típico (percentil 25 a 75: {usd(est['p25'][0])} a {usd(est['p75'][0])}); la "
            f"línea negra es la mediana que usa el catálogo ({usd(est['med'][0])}). Se ocultan el 5 % de obras más "
            "caras para que el gráfico se lea.")
    with st.expander("Ver las obras y su registro en el OECE"):
        st.dataframe(o.sort_values("usd", ascending=False)[["entidad", "departamento", "usd", "descripcion",
                                                            "url_registro"]].head(300),
                     hide_index=True, width="stretch",
                     column_config={"usd": ui.usd_col("US$"), "descripcion": st.column_config.TextColumn(width="large"),
                                    "url_registro": st.column_config.LinkColumn("Registro OECE", display_text="ver")})
    ui.fuente_pie(("OECE · contrataciones abiertas (OCDS)", cfg.oece["api_base"] + "/files"),
                  ("BCRP · tipo de cambio", tc_info.get("fuente")))
