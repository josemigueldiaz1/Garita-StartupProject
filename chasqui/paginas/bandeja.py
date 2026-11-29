"""Paso 3 del flujo: la bandeja del que decide, ordenada por lo que cuesta cada dia de espera."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import ui
from motor import db, flujo
from motor.texto import horas_txt, usd

flujo.revisar_escalamientos()
st.title("📥 Decidir hoy")
st.markdown("Lo que llegó de terreno, **ordenado por lo que cuesta cada día sin respuesta**. Cada fila ya trae su "
            "costo real, su riesgo y quién debe decidir; si el plazo vence, sube sola al nivel siguiente.")

ab = ui.abiertas()
mina = ui.mina_filtro()
rol = st.session_state.get("rol", ui.VER_TODO)
vista = ab.copy()
if mina:
    vista = vista[vista["mina"] == mina]
if rol not in (ui.VER_TODO, ui.RELACIONISTA):
    vista = vista[vista["rol"] == rol]
med = ui.ciclo_medido()
caso = ui.caso()

# --- 05.6 Tarjetas: exposicion, criticas, tiempo registro -> decision y plazos vencidos
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Exposición abierta", usd(vista["exposicion"].sum()) if not vista.empty else "US$ 0",
          help="Suma de la pérdida esperada a 30 días de las peticiones abiertas si nadie responde.")
k2.metric("Peticiones abiertas", len(vista), f"{int((vista['nivel'] == 'Crítico').sum())} críticas", delta_color="off", delta_arrow="off")
k3.metric("Registro → decisión", horas_txt(med["despues_horas"]) if med["despues_horas"] else "—",
          f"antes: {med['antes_dias']:.0f} días" if med["antes_dias"] else None, delta_color="off", delta_arrow="off",
          help="Mediana de horas entre el registro en terreno y la decisión, desde que empezó el piloto. "
               "Antes del piloto: mediana de días del proceso manual." + ui.demo("🧪 Datos del demo."))
k4.metric("Subieron de nivel por plazo", int((vista["escalamientos"] > 0).sum()) if not vista.empty else 0,
          "el plazo venció sin decisión", delta_color="off", delta_arrow="off",
          help="Si vence el plazo para decidir (12 h si el riesgo es crítico, 4 días si es bajo), la petición pasa "
               "sola al nivel siguiente.")
k5.metric("Paro evitado al año", f"{caso['dias_evitados']:.1f} días", usd(caso["ahorro_usd"]), delta_color="off", delta_arrow="off",
          help="Estimación del modelo con supuestos editables en 'Soluciones sugeridas'.")

if rol not in (ui.VER_TODO, ui.RELACIONISTA):
    st.caption(f"Mostrando solo lo que le toca decidir a **{rol}**. Cambia 'Ver como' en la barra lateral.")

# --- 05.7 Tabla "Decidir hoy": una fila por peticion, clic para abrir la ficha
if vista.empty:
    st.success("No hay peticiones pendientes para este filtro.", icon="✅")
else:
    t = vista.assign(plazo=vista["horas_restantes"].map(ui.texto_sla),
                     comunidad_txt=vista["comunidad"] + " · " + vista["mina_nombre"].str.replace("Unidad ", ""),
                     entrada_txt=vista["entrada"].map({"audio": "🎙️", "foto": "📄", "pdf": "📄", "texto": "⌨️"}))
    sel = st.dataframe(
        t[["codigo", "entrada_txt", "comunidad_txt", "titulo", "riesgo", "irp", "costo_demora", "monto_pedido",
           "costo_catalogo", "recomendada", "rol", "plazo"]],
        hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
        column_config={
            "codigo": st.column_config.TextColumn("Código", width="small"),
            "entrada_txt": st.column_config.TextColumn("", width="small", help="Cómo llegó: audio, documento o texto"),
            "comunidad_txt": st.column_config.TextColumn("Comunidad", width="medium"),
            "titulo": st.column_config.TextColumn("Petición", width="large"),
            "riesgo": st.column_config.TextColumn("Riesgo"),
            "irp": st.column_config.ProgressColumn("Índice", min_value=0, max_value=100, format="%d"),
            "costo_demora": ui.usd_col("Esperar 1 día", "Cuánto sube la pérdida esperada por cada día sin respuesta"),
            "monto_pedido": ui.usd_col("Pedido"),
            "costo_catalogo": ui.usd_col("Costo real", "Catálogo: inversión + equipamiento + 5 años de operación"),
            "recomendada": st.column_config.TextColumn("Recomendado", width="medium"),
            "rol": st.column_config.TextColumn("Decide", width="medium"),
            "plazo": st.column_config.TextColumn("Plazo"),
        })
    filas = sel.selection.rows if sel and sel.selection else []
    if filas:
        ui.ir_a_ficha(t.iloc[filas[0]]["codigo"])
    ui.nota("Selecciona una fila para abrir su ficha de decisión." + ui.demo("🧪 Peticiones ficticias de demostración."))

st.divider()
c1, c2 = st.columns([3, 2])

# --- 05.8 Grafico: horas de registro a decision por mes, antes y despues del piloto
with c1:
    st.subheader("Tiempo de registro a decisión")
    dec = db.peticiones("WHERE decidido IS NOT NULL")
    if not dec.empty:
        dec["dias"] = (dec["decidido"] - dec["registrado"]).dt.total_seconds() / 86400
        dec["mes"] = dec["registrado"].dt.to_period("M").dt.to_timestamp()
        serie = dec.groupby("mes", as_index=False)["dias"].median()
        linea = alt.Chart(serie).mark_line(color=ui.AZUL, strokeWidth=2, point=alt.OverlayMarkDef(
            size=70, color=ui.AZUL, filled=True, stroke="white", strokeWidth=2)).encode(
            x=alt.X("yearmonth(mes):T", title=None, axis=alt.Axis(format="%b %Y", labelAngle=0)),
            y=alt.Y("dias:Q", title="Días (mediana)", axis=alt.Axis(tickCount=5)),
            tooltip=[alt.Tooltip("yearmonth(mes):T", title="Mes", format="%B %Y"),
                     alt.Tooltip("dias:Q", title="Días (mediana)", format=".1f")])
        inicio = pd.DataFrame({"x": [med["inicio_piloto"]], "t": ["Empieza el piloto de Chasqui"]})
        regla = alt.Chart(inicio).mark_rule(color=ui.MUTED, strokeDash=[4, 4]).encode(x="x:T")
        texto = alt.Chart(inicio).mark_text(align="left", dx=6, dy=-6, color=ui.TINTA2, fontSize=11).encode(
            x="x:T", y=alt.value(12), text="t:N")
        st.altair_chart(ui._base(linea + regla + texto, 260), width="stretch")
        ui.nota("Mediana mensual de días entre el registro y la decisión." + ui.demo("🧪 Historial de demostración."))

# --- 05.9 Compromisos: lo que la empresa ya firmo y puede detonar un nuevo conflicto
with c2:
    st.subheader("Compromisos que pueden detonar un paro")
    comp = db.compromisos()
    if mina:
        comp = comp[comp["mina"] == mina]
    comp["dias"] = (comp["vence"] - pd.Timestamp(db.ahora().date())).dt.days
    nombres = db.comunidades().set_index("id")["nombre"]
    urg = comp[(comp["estado"] == "Vencido") | (comp["dias"] <= 14)].sort_values("dias")
    for _, k in urg.head(6).iterrows():
        com = nombres.get(k["comunidad_id"], "")
        if k["dias"] < 0:
            st.error(f"**Vencido hace {-k['dias']} días** · {com}: {k['descripcion']} ({k['avance']} %)", icon="⛔")
        else:
            st.warning(f"**Vence en {k['dias']} días** · {com}: {k['descripcion']} ({k['avance']} %)", icon="⚠️")
    ui.nota("La Defensoría del Pueblo advirtió que alrededor de la mitad de los acuerdos alcanzados en conflictos "
            "sociales no se habían cumplido ([Informe Defensorial N.° 187](https://www.defensoria.gob.pe/wp-content/"
            "uploads/2022/06/INFORME-Defensorial-187-Conflictos-sociales-y-cumplimiento-de-acuerdos.pdf)): por eso "
            "Chasqui vigila los compromisos junto con las peticiones." + ui.demo("🧪 Compromisos de demostración."))
