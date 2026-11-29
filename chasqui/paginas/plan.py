"""Plan y mapa de soluciones por zona de cada mina (4.2 del encargo)."""

from __future__ import annotations

import html

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import ui
from motor import catalogo as cat
from motor import db, plan, salidas, territorio
from motor.riesgo import COLORES
from motor.texto import usd

st.title("🗺️ Plan y mapa por mina")
st.markdown("Para cada comunidad de la zona: **qué solución le corresponde, cuánto cuesta y por qué**. El plan junta "
            "los compromisos vencidos, las peticiones abiertas y las brechas de la línea base, y lo compara con el "
            "fondo social de la unidad.")

minas = [m["id"] for m in db.minas()]
filtro = ui.mina_filtro()
if st.session_state.get("plan_mina") not in minas + [None]:  # la empresa cambio desde la ultima visita
    st.session_state.pop("plan_mina")
mina_id = st.segmented_control("Unidad minera", minas, default=filtro if filtro in minas else minas[0],
                               format_func=lambda x: " · ".join(
                                   v for v in (db.mina(x)["nombre"], db.mina(x)["mineral"].lower()) if v),
                               key="plan_mina") or minas[0]
m = db.mina(mina_id)
pl = ui.plan_mina(mina_id)
res = plan.resumen(pl)
coms = db.comunidades()
coms = coms[coms["mina"] == mina_id]
niveles = ui.niveles(mina_id).set_index("id")["nivel"]
fondo = float(m["fondo_social_anual_usd"])

k1, k2, k3, k4 = st.columns(4)
k1.metric("Comunidades", len(coms), f"{int(coms['familias'].sum()):,} familias", delta_color="off", delta_arrow="off")
k2.metric("Costo del plan (5 años)", usd(pl["total"].sum()), f"{len(pl)} soluciones", delta_color="off", delta_arrow="off")
k3.metric("Entra en el fondo del próximo año", usd(pl.loc[pl["tramo"] == "Fondo del próximo año", "total"].sum()),
          f"fondo social: {usd(fondo)} (📐)", delta_color="off", delta_arrow="off")
k4.metric("Pérdida esperada que evita", usd(pl["riesgo_evitado"].sum()), "suma del plan", delta_color="off", delta_arrow="off",
          help="Lo que baja la pérdida esperada por paralizaciones si se ejecuta el plan (modelo de riesgo).")


# ===== HERRAMIENTA 06 · Geoespacial (Folium) =====
# --- 06.2 Mapa: pobreza real por distrito, la mina, la oficina y cada comunidad con su plan
def _distritos(provincias: frozenset[str]) -> dict:
    """Distritos de las provincias donde estan la unidad y sus comunidades."""
    g = db.distritos_geojson()
    return {"type": "FeatureCollection", "features": [
        f for f in g["features"]
        if f["properties"].get("clave_prov", territorio.clave(f["properties"]["departamento"],
                                                               f["properties"]["provincia"])) in provincias]}


def mapa() -> folium.Map:
    mp = folium.Map(location=[coms["lat"].mean(), coms["lon"].mean()], zoom_start=10, tiles="OpenStreetMap",
                    control_scale=True)
    provs = frozenset({territorio.clave(m["departamento"], m["provincia"])} |
                      {territorio.clave(d, p) for d, p in zip(coms["departamento"], coms["provincia"])})
    geo = _distritos(provs)
    rampa = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95"]  # azul secuencial

    def color(pob):
        if pob is None:
            return "#f0efec"
        return rampa[min(len(rampa) - 1, int(pob // 12))]

    folium.GeoJson(geo, name="Pobreza monetaria por distrito (INEI)",
                   style_function=lambda f: {"fillColor": color(f["properties"]["pobreza_pct"]), "color": "#ffffff",
                                             "weight": 1.2, "fillOpacity": 0.55},
                   tooltip=folium.GeoJsonTooltip(["distrito", "pobreza_pct"], ["Distrito", "Pobreza (%)"])).add_to(mp)
    folium.Marker([m["lat"], m["lon"]], tooltip=f"⛏️ {m['nombre']}{' (' + m['mineral'] + ')' if m['mineral'] else ''}"
                                                f"{' · ficticia' if ui.es_demo() else ''}",
                  icon=folium.DivIcon(html="<div style='font-size:26px'>⛏️</div>", icon_anchor=(13, 13))).add_to(mp)
    folium.Marker([m["oficina_lat"], m["oficina_lon"]], tooltip="Oficina de Relaciones Comunitarias",
                  icon=folium.DivIcon(html="<div style='font-size:20px'>🏢</div>", icon_anchor=(10, 10))).add_to(mp)
    for _, c in coms.iterrows():
        items = pl[pl["comunidad_id"] == c["id"]]
        nv = niveles.get(c["id"], "Bajo")
        filas = "".join(f"<tr><td>{html.escape(r.icono)} {html.escape(r.solucion)}</td>"
                        f"<td style='text-align:right'>{usd(r.total)}</td><td>{html.escape(r.origen)}</td></tr>"
                        for r in items.itertuples())
        pop = (f"<b>{html.escape(c['nombre'])}</b> · {c['familias']} familias<br>"
               f"Distrito {c['distrito'].title()} · pobreza {c['pobreza_pct']:.0f} % (INEI)<br>"
               f"Riesgo: {nv} · a {c['horas_viaje']:.1f} h de la oficina<br>"
               f"<table style='font-size:12px;margin-top:6px'>{filas}</table>"
               f"<b>Total: {usd(items['total'].sum())}</b>")
        folium.CircleMarker([c["lat"], c["lon"]], radius=6 + (c["familias"] ** 0.5) / 3.5, color="#ffffff",
                            weight=2, fill=True, fill_color=COLORES[nv], fill_opacity=0.95,
                            popup=folium.Popup(pop, max_width=420),
                            tooltip=f"{c['nombre']} · {usd(items['total'].sum())}").add_to(mp)
        iconos = "".join(dict.fromkeys(items["icono"])) if not items.empty else "✓ sin pendientes"
        folium.Marker([c["lat"], c["lon"]], icon=folium.DivIcon(
            html=f"<div style='font-size:12px;white-space:nowrap;transform:translate(14px,-8px);"
                 f"text-shadow:0 0 3px #fff,0 0 3px #fff;color:#1b1a17'><b>{html.escape(c['nombre'])}</b>"
                 f"<br>{iconos} {usd(items['total'].sum())}</div>")).add_to(mp)
    leyenda = ("<div style='position:absolute;bottom:18px;left:12px;z-index:9999;background:#fff;padding:8px 10px;"
               "border-radius:6px;font-size:12px;box-shadow:0 1px 4px rgba(0,0,0,.2)'>"
               "<b>Riesgo de la comunidad</b><br>" +
               "".join(f"<span style='color:{v}'>●</span> {k}&nbsp; " for k, v in COLORES.items()) +
               "<br><b>Pobreza del distrito</b> (INEI): más azul = más pobreza<br>"
               "Tamaño = familias · ⛏️ mina · 🏢 oficina</div>")
    mp.get_root().html.add_child(folium.Element(leyenda))
    return mp


st_folium(mapa(), height=560, use_container_width=True, returned_objects=[], key=f"mapa_{mina_id}")
ui.nota("Haz clic en una comunidad para ver su plan. El color de cada distrito es su pobreza monetaria (INEI)."
        + ui.demo("Las comunidades y la mina son 🧪 ficticias, pero cada una está en un distrito real."))

# --- Tabla del plan
st.subheader("El plan, solución por solución")
origenes = st.multiselect("Origen", ["Compromiso vencido", "Petición abierta", "Brecha (línea base)"],
                          default=["Compromiso vencido", "Petición abierta", "Brecha (línea base)"], key="plan_origen")
vista = pl[pl["origen"].isin(origenes)]
st.dataframe(
    vista.assign(sol=vista["icono"] + " " + vista["solucion"])[
        ["comunidad", "sol", "origen", "referencia", "cantidad", "inversion", "equipamiento", "operacion_anual",
         "total", "beneficiarios", "costo_por_familia", "riesgo_evitado", "tramo", "motivo"]],
    hide_index=True, width="stretch",
    column_config={"comunidad": "Comunidad", "sol": st.column_config.TextColumn("Solución", width="large"),
                   "origen": "Origen", "referencia": "Ref.", "cantidad": st.column_config.NumberColumn("Cant.", format="%g"),
                   "inversion": ui.usd_col("Inversión"), "equipamiento": ui.usd_col("Equipamiento"),
                   "operacion_anual": ui.usd_col("Operación/año"), "total": ui.usd_col("Total 5 años"),
                   "beneficiarios": st.column_config.NumberColumn("Benef.", format="%d"),
                   "costo_por_familia": ui.usd_col("Por beneficiario"),
                   "riesgo_evitado": ui.usd_col("Pérdida evitada", "Reducción de la pérdida esperada por paros"),
                   "tramo": "Financiamiento", "motivo": st.column_config.TextColumn("Por qué", width="medium")})
st.download_button("📊 Descargar el plan en Excel", salidas.plan_xlsx(pl, m["nombre"]),
                   f"plan_{mina_id.lower()}.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

c1, c2 = st.columns(2, gap="large")
with c1:
    st.subheader("Costo por comunidad")
    st.altair_chart(ui.barras_h(res.assign(etq=res["comunidad"]), "total", "etq", "US$ (5 años)", "$,.0f"),
                    width="stretch")
with c2:
    st.subheader("Costo por tipo de solución")
    por_cat = pl.groupby("categoria", as_index=False)["total"].sum()
    por_cat["etq"] = por_cat["categoria"].map(lambda c: f"{cat.categorias().get(c, '📜')} {cat.etiqueta_categoria(c)}")
    st.altair_chart(ui.barras_h(por_cat, "total", "etq", "US$ (5 años)", "$,.0f"), width="stretch")
ui.nota(f"Fondo social anual de {m['nombre']}: {usd(fondo)} (📐 supuesto). Lo que no entra queda para un plan "
        "multianual o para Obras por Impuestos (Ley 29230), donde la mina adelanta la obra pública y la recupera "
        "como crédito contra su impuesto a la renta.")
_ = pd
