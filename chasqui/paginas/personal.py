"""Donde hace falta mas personal en terreno (4.4 del encargo)."""

from __future__ import annotations

import altair as alt
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import ui
from motor import db, personal
from motor.config import load_config
from motor.riesgo import COLORES
from motor.texto import usd

cfg = load_config()
st.title("👥 Personal en terreno")
st.markdown("¿En qué zonas faltan relacionistas para que la información llegue rápido? Lo que pasa en una "
            "comunidad tarda en registrarse, en promedio, **la mitad del tiempo entre dos visitas**, más la espera "
            "si el equipo está saturado. Chasqui calcula esa demora por sector y cuántas personas hacen falta.")

with st.expander("📐 Supuestos del cálculo (editables)", expanded=False):
    p = dict(cfg.personal)
    a1, a2, a3, a4 = st.columns(4)
    p["horas_campo_semana"] = a1.slider("Horas de visita por relacionista a la semana", 15, 45,
                                        int(p["horas_campo_semana"]))
    p["horas_reunion"] = a2.slider("Horas de una reunión", 1.0, 6.0, float(p["horas_reunion"]), 0.5)
    p["horas_registro_antes"] = a3.slider("Horas para registrar sin Chasqui", 0.5, 4.0,
                                          float(p["horas_registro_antes"]), 0.5,
                                          help="Pasar a limpio el cuaderno, escribir el informe y enviarlo.")
    p["utilizacion_objetivo"] = a4.slider("Ocupación máxima sana", 0.5, 0.9, float(p["utilizacion_objetivo"]), 0.05)
    v = dict(p["visitas_semana"])
    b1, b2, b3, b4 = st.columns(4)
    v["Crítico"] = b1.number_input("Visitas/semana: crítico", 0.5, 7.0, float(v["Crítico"]), 0.5)
    v["Alto"] = b2.number_input("Visitas/semana: alto", 0.5, 7.0, float(v["Alto"]), 0.5)
    v["Medio"] = b3.number_input("Visitas/semana: medio", 0.25, 5.0, float(v["Medio"]), 0.25)
    v["Bajo"] = b4.number_input("Visitas/semana: bajo", 0.1, 3.0, float(v["Bajo"]), 0.1)
    p["visitas_semana"] = v
    ui.nota("Tiempo de viaje: distancia en línea recta desde la oficina × 1.5 de sinuosidad ÷ 25 km/h, más 0.5 h "
            "por trocha o 2 h si se llega a pie (📐). La espera en cola usa la fórmula de Erlang C (teoría de colas "
            "M/M/c).")

ps = personal.por_sector(p, ui.mina_filtro())
faltan = int(ps["faltan"].sum())
k1, k2, k3, k4 = st.columns(4)
k1.metric("Relacionistas que faltan", faltan, f"{usd(ps['costo_adicional_usd'].sum())} al año", delta_color="off", delta_arrow="off")
k2.metric("Sectores saturados", int((ps["utilizacion"] > p["utilizacion_objetivo"]).sum()), f"de {len(ps)}",
          delta_color="off", delta_arrow="off")
peor = ps.sort_values("latencia_dias", ascending=False).iloc[0]
k3.metric("Peor demora de información", f"{peor['latencia_dias']:.1f} días", peor["sector_nombre"], delta_color="off", delta_arrow="off")
k4.metric("Horas que libera Chasqui", f"{ps['horas_liberadas_chasqui'].sum():.0f} h/semana",
          f"≈ {ps['horas_liberadas_chasqui'].sum() / p['horas_campo_semana']:.1f} relacionistas", delta_color="off", delta_arrow="off",
          help="El registro baja de horas de informe a minutos de audio: ese tiempo vuelve a terreno.")

# Recomendaciones en palabras
for _, s in ps[ps["faltan"] > 0].iterrows():
    st.error(f"**{s['mina_nombre']} · {s['sector_nombre']}: faltan {int(s['faltan'])} relacionista(s).** "
             f"Hoy {int(s['relacionistas'])} persona(s) cubren {int(s['comunidades'])} comunidades "
             f"({int(s['criticas_altas'])} en riesgo alto o crítico) a {s['horas_viaje_prom']:.1f} h promedio de la "
             f"oficina: la ocupación es {s['utilizacion']:.0%} y lo que pasa en la comunidad prioritaria tarda "
             f"**{s['latencia_dias']:.1f} días** en registrarse. Con {int(s['recomendados'])}, baja a "
             f"**{s['latencia_dias_recomendado']:.1f} días**. Costo: {usd(s['costo_adicional_usd'])} al año.",
             icon="👥")
for _, s in ps[ps["faltan"] <= 0].iterrows():
    st.success(f"**{s['mina_nombre']} · {s['sector_nombre']}:** el equipo alcanza ({s['utilizacion']:.0%} de "
               f"ocupación; demora de {s['latencia_dias']:.1f} días).", icon="✅")

# --- 05.16 Grafico: demora de la informacion hoy y con el personal recomendado
st.subheader("Días que tarda en registrarse lo que pasa en la comunidad prioritaria")
largo = pd.concat([
    ps.assign(serie="Hoy", dias=ps["latencia_dias"]),
    ps.assign(serie="Con el personal recomendado", dias=ps["latencia_dias_recomendado"])])
largo["sector"] = largo["mina_nombre"].str.replace("Unidad ", "") + " · " + largo["sector_nombre"]
orden_s = list(ps.assign(s=ps["mina_nombre"].str.replace("Unidad ", "") + " · " + ps["sector_nombre"])["s"])
reglas = alt.Chart(ps.assign(sector=orden_s)).mark_rule(color=ui.BASE, strokeWidth=2).encode(
    x="latencia_dias_recomendado:Q", x2="latencia_dias:Q", y=alt.Y("sector:N", sort=orden_s))
puntos = alt.Chart(largo).mark_circle(size=140, opacity=1, stroke="white", strokeWidth=2).encode(
    x=alt.X("dias:Q", title="Días"), y=alt.Y("sector:N", sort=orden_s, title=None, axis=alt.Axis(labelLimit=260)),
    color=alt.Color("serie:N", title=None, scale=alt.Scale(domain=["Hoy", "Con el personal recomendado"],
                                                           range=[ui.NARANJA, ui.AZUL])),
    tooltip=[alt.Tooltip("sector:N", title="Sector"), alt.Tooltip("serie:N", title=""),
             alt.Tooltip("dias:Q", title="Días", format=".1f")])
st.altair_chart(ui._base(reglas + puntos, 40 * len(ps) + 40), width="stretch")

st.dataframe(ps[["mina_nombre", "sector_nombre", "comunidades_lista", "relacionistas", "recomendados",
                 "recomendados_sin_chasqui", "utilizacion", "latencia_dias", "latencia_dias_recomendado",
                 "demanda_h", "horas_liberadas_chasqui"]],
             hide_index=True, width="stretch",
             column_config={"mina_nombre": "Unidad", "sector_nombre": "Sector",
                            "comunidades_lista": st.column_config.TextColumn("Comunidades", width="large"),
                            "relacionistas": st.column_config.NumberColumn("Hoy", format="%d"),
                            "recomendados": st.column_config.NumberColumn("Recomendado", format="%d"),
                            "recomendados_sin_chasqui": st.column_config.NumberColumn(
                                "Sin Chasqui harían falta", format="%d"),
                            "utilizacion": st.column_config.ProgressColumn("Ocupación", min_value=0, max_value=2,
                                                                           format="percent"),
                            "latencia_dias": st.column_config.NumberColumn("Demora hoy (días)", format="%.1f"),
                            "latencia_dias_recomendado": st.column_config.NumberColumn("Demora recomendada",
                                                                                       format="%.1f"),
                            "demanda_h": st.column_config.NumberColumn("Horas/semana", format="%.0f"),
                            "horas_liberadas_chasqui": st.column_config.NumberColumn("Libera Chasqui (h)",
                                                                                     format="%.0f")})

# --- Mapa: comunidades por demora, con la oficina de cada unidad
st.subheader("Mapa de cobertura")
niveles = personal.nivel_comunidades(ui.mina_filtro())
coms = niveles.merge(ps[["mina", "sector", "faltan"]], on=["mina", "sector"], how="left")
mp = folium.Map(location=[coms["lat"].mean(), coms["lon"].mean()], zoom_start=6 if not ui.mina_filtro() else 10,
                tiles="OpenStreetMap")
for mm in db.minas():
    if ui.mina_filtro() and mm["id"] != ui.mina_filtro():
        continue
    folium.Marker([mm["oficina_lat"], mm["oficina_lon"]], tooltip=f"🏢 Oficina · {mm['nombre']}",
                  icon=folium.DivIcon(html="<div style='font-size:20px'>🏢</div>", icon_anchor=(10, 10))).add_to(mp)
for _, c in coms.iterrows():
    folium.PolyLine([[c["lat"], c["lon"]], [db.mina(c["mina"])["oficina_lat"], db.mina(c["mina"])["oficina_lon"]]],
                    color="#898781", weight=1, dash_array="4", opacity=0.6).add_to(mp)
    folium.CircleMarker([c["lat"], c["lon"]], radius=8, color="#ffffff", weight=2, fill=True,
                        fill_color=COLORES[c["nivel"]], fill_opacity=0.95,
                        tooltip=f"{c['nombre']} · {c['sector_nombre']} · riesgo {c['nivel'].lower()} · "
                                f"{c['horas_viaje']:.1f} h de viaje · {'faltan ' + str(int(c['faltan'])) + ' en el sector' if c['faltan'] > 0 else 'sector cubierto'}").add_to(mp)
mp.fit_bounds([[coms["lat"].min() - 0.1, coms["lon"].min() - 0.1], [coms["lat"].max() + 0.1, coms["lon"].max() + 0.1]])
st_folium(mp, height=460, use_container_width=True, returned_objects=[], key="mapa_personal")
ui.nota("Color = riesgo de la comunidad (🔴 crítico, 🟠 alto, 🟡 medio, 🟢 bajo). Las líneas van a la oficina de "
        "Relaciones Comunitarias de cada unidad. 🧪 Personal y comunidades ficticios.")
