"""Soluciones sugeridas respaldadas con numeros (4.3) y el caso de negocio de Chasqui."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import ui
from motor import catalogo as cat
from motor import db
from motor.config import load_config
from motor.texto import horas_txt, usd

cfg = load_config()
n = cfg.negocio
st.title("💡 Soluciones sugeridas")
st.markdown(f"Lo que recomendamos hacer primero en {'la unidad' if len(db.minas()) == 1 else 'las ' + str(len(db.minas())) + ' unidades'}, y **los números que lo respaldan**: cuánto "
            "cuesta, a cuántas familias llega y cuánta pérdida por paralización ayuda a evitar.")

todo = ui.sugeridas()
top = todo.head(15)
total = top["total"].sum()
evitado = top["riesgo_evitado"].sum()
k1, k2, k3 = st.columns(3)
k1.metric("Costo de las 15 primeras", usd(total), "5 años, todo incluido", delta_color="off", delta_arrow="off")
k2.metric("Pérdida esperada que evitan", usd(evitado), "modelo de riesgo", delta_color="off", delta_arrow="off")
k3.metric("Familias o personas alcanzadas", f"{int(top['beneficiarios'].sum()):,}", delta_color="off", delta_arrow="off")

st.subheader("Las recomendaciones")
venc = todo[todo["origen"] == "Compromiso vencido"]
abiertas_crit = todo[(todo["origen"] == "Petición abierta") & (todo["prioridad"] == 2)]
brechas = todo[todo["origen"] == "Brecha (línea base)"].sort_values("riesgo_por_dolar", ascending=False).head(8)
recs = []
if not venc.empty:
    recs.append(f"**Cumplir primero lo ya firmado.** {len(venc)} compromisos vencidos "
                f"({', '.join(venc['comunidad'].unique())}) cuestan {usd(venc['total'].sum())} por terminar y evitan "
                f"{usd(venc['riesgo_evitado'].sum())} de pérdida esperada. Es lo que más riesgo baja por dólar: "
                "cada incumplimiento es un argumento para el próximo paro.")
if not abiertas_crit.empty:
    recs.append(f"**Resolver esta semana las peticiones de riesgo alto o crítico** "
                f"({', '.join(abiertas_crit['comunidad'].unique())}): {usd(abiertas_crit['total'].sum())} a costo "
                "real del catálogo, entregando la obra y no el dinero cuando lo pedido supera el costo real.")
if not brechas.empty:
    recs.append(f"**Llegar antes del reclamo.** Las {len(brechas)} soluciones a brechas de la línea base que más riesgo "
                f"evitan por dólar (agua, señal, luz, estudios) cuestan {usd(brechas['total'].sum())}: "
                f"{', '.join((brechas['solucion'].str.lower() + ' en ' + brechas['comunidad']).head(4))}. "
                "La conectividad tiene un efecto doble: además de servir a la comunidad, permite que los dirigentes "
                "manden notas de voz sin esperar la visita.")
recs.append("**Ejecutar las obras públicas por Obras por Impuestos (Ley 29230)** cuando el gobierno local las "
            "priorice: la mina adelanta la obra y la recupera como crédito contra su impuesto a la renta.")
recs.append("**Reforzar el personal donde la información llega tarde** (ver Personal en terreno): un relacionista "
            "cuesta unos US$ 42 mil al año (📐), menos que una hora de paralización.")
for i, r_ in enumerate(recs, 1):
    st.markdown(f"{i}. {r_}")

st.dataframe(top.assign(sol=top["icono"] + " " + top["solucion"])[
    ["mina", "comunidad", "sol", "origen", "total", "beneficiarios", "costo_por_familia", "riesgo_evitado",
     "riesgo_por_dolar"]],
    hide_index=True, width="stretch",
    column_config={"mina": "Unidad", "comunidad": "Comunidad", "sol": st.column_config.TextColumn("Solución", width="large"),
                   "origen": "Origen", "total": ui.usd_col("Costo 5 años"),
                   "beneficiarios": st.column_config.NumberColumn("Benef.", format="%d"),
                   "costo_por_familia": ui.usd_col("Por beneficiario"),
                   "riesgo_evitado": ui.usd_col("Pérdida evitada"),
                   "riesgo_por_dolar": st.column_config.NumberColumn("Evitado por US$", format="%.1f",
                                                                     help="Pérdida esperada evitada por cada dólar")})
ui.nota("Orden: compromisos vencidos, peticiones de riesgo alto o crítico, y luego lo que más pérdida evita por "
        "dólar. 'Pérdida evitada' sale del modelo de riesgo (📐 supuestos) y de los costos del catálogo (🔎 OECE).")

# --- Caso de negocio de Chasqui
st.divider()
st.subheader("¿Cuánto ahorra responder más rápido?")
med = ui.ciclo_medido()
with st.expander("📐 Supuestos (cámbialos por los datos de la mina)", expanded=True):
    s1, s2, s3 = st.columns(3)
    dias_hoy = s1.slider("Días de registro a respuesta, hoy", 5, 60, int(n["dias_respuesta_hoy"]),
                         help="Sin Chasqui: cuaderno, transcripción, informe, análisis, comité y respuesta.")
    dias_ch = s2.slider("Días con Chasqui", 0.1, 10.0, round((med["despues_horas"] or 36) / 24, 1), 0.1,
                        help="Por defecto, la mediana medida en el piloto del demo (🧪).")
    dias_paro = s3.slider("Días de paralización al año que la mina ya prevé", 0, 60, int(n["dias_paralizacion_previstos"]))
    s4, s5, s6 = st.columns(3)
    frac = s4.slider("Parte de esos días que nace de respuestas tardías", 0.1, 1.0, float(n["fraccion_por_demora"]),
                     0.05, help="La otra parte son conflictos políticos o de fondo que la velocidad no resuelve.")
    promedio_dia = sum(db.costo_dia(m["id"]) for m in db.minas()) / len(db.minas())
    costo_dia = s5.number_input("Costo de un día de paralización (US$)", 10_000, 50_000_000,
                                int(min(max(promedio_dia, 10_000), 50_000_000)), 50_000,
                                help="Promedio de las unidades, editable en Mi empresa (📐). Referencia pública: "
                                     "Las Bambas informó US$ 9.5 M por día sin exportar.")
    costo_ch = s6.number_input("Costo anual de Chasqui (US$)", 10_000, 2_000_000, int(n["costo_chasqui_anual_usd"]),
                               10_000)
supuestos = dict(dias_hoy=dias_hoy, dias_paro=dias_paro, fraccion=frac, costo_chasqui=costo_ch, costo_dia=costo_dia)
c = ui.caso(dias_chasqui=dias_ch, **supuestos)
SIN_FLECHA = dict(delta_color="off", delta_arrow="off")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Escalamientos que se evitan", f"{c['reduccion_escalamiento']:.0%}",
          f"de {c['escalamientos_hoy']:.1f} a {c['escalamientos_chasqui']:.1f} esperados", **SIN_FLECHA)
m2.metric("Días de paro evitados al año", f"{c['dias_evitados']:.1f}", f"de {dias_paro} previstos", **SIN_FLECHA)
m3.metric("Ahorro al año", usd(c["ahorro_usd"]), f"{c['retorno']:.0f} veces el costo de Chasqui" if c["retorno"]
          else None, **SIN_FLECHA)
m4.metric("Chasqui se paga con", horas_txt(c["horas_que_pagan"]), "de paralización evitada", **SIN_FLECHA)

cv = pd.DataFrame([{**ui.caso(dias_chasqui=d, **supuestos), "d": d} for d in [0.25, 0.5, 1, 2, 3, 5, 7, 10, 14, 20, 25, 30]])
linea = alt.Chart(cv).mark_line(color=ui.AZUL, strokeWidth=2, point=alt.OverlayMarkDef(size=60, color=ui.AZUL)).encode(
    x=alt.X("d:Q", title="Días de registro a respuesta"),
    y=alt.Y("dias_evitados:Q", title="Días de paro evitados al año"),
    tooltip=[alt.Tooltip("d:Q", title="Días de respuesta"), alt.Tooltip("dias_evitados:Q", title="Días evitados",
                                                                         format=".1f"),
             alt.Tooltip("ahorro_usd:Q", title="Ahorro US$", format=",.0f")])
marca = pd.DataFrame([{"d": dias_ch, "t": "con Chasqui"}, {"d": dias_hoy, "t": "hoy"}])
reglas = alt.Chart(marca).mark_rule(color=ui.MUTED, strokeDash=[4, 4]).encode(x="d:Q")
textos = alt.Chart(marca).mark_text(align="left", dx=4, dy=-4, color=ui.TINTA2).encode(x="d:Q", y=alt.value(10),
                                                                                         text="t:N")
st.altair_chart(ui._base(linea + reglas + textos, 260), width="stretch")
ui.nota("Cada petición abierta tiene un riesgo diario de escalar a paro (según su índice). Responder en T días deja "
        "una probabilidad 1 − e^(−λT) de que escale. La reducción se aplica solo a la parte de los días de paro "
        "que nace de respuestas tardías.")

st.subheader("De dónde sale cada número")
dias_u = sorted(db.costo_dia(m["id"]) for m in db.minas())
rango_dia = usd(dias_u[0]) if len(dias_u) == 1 or dias_u[0] == dias_u[-1] else f"{usd(dias_u[0])} a {usd(dias_u[-1])}"
fuentes = pd.DataFrame([
    {"Cifra": "Costo de obras (losas, coliseos, agua, postas, caminos…)",
     "Valor": f"medianas de {db.meta('oece').get('obras', 0):,} obras", "Tipo": ui.tipo("calculado"),
     "Fuente": f"OECE · contrataciones abiertas, {db.meta('oece').get('meses', '')}",
     "Link": cfg.oece["api_base"] + "/files"},
    {"Cifra": "Tipo de cambio", "Valor": f"S/ {cat.tc():.3f}",
     "Tipo": ui.tipo("fuente"), "Fuente": "BCRP, serie PD04640PD (promedio 30 días)", "Link": cfg.bcrp["pagina"]},
    {"Cifra": "Pérdida de un día sin exportar (referencia)", "Valor": "US$ 9.5 M (Las Bambas)", "Tipo": ui.tipo("fuente"),
     "Fuente": "El Comercio", "Link": n["costo_dia_fuente"]},
    {"Cifra": "Pobreza monetaria por distrito", "Valor": f"{db.meta('territorio').get('distritos_en_mapa', 0)} distritos de la zona",
     "Tipo": ui.tipo("fuente"),
     "Fuente": "INEI, mapa de pobreza monetaria distrital", "Link": db.meta("territorio").get("pobreza", {}).get("url")},
    {"Cifra": "Conflictos sociales por departamento",
     "Valor": f"reporte {db.meta('territorio').get('defensoria', {}).get('reporte', '')}".strip(),
     "Tipo": ui.tipo("fuente"),
     "Fuente": "Defensoría del Pueblo", "Link": db.meta("territorio").get("defensoria", {}).get("url")},
    {"Cifra": "Costo por día de cada unidad", "Valor": rango_dia, "Tipo": ui.tipo("supuesto"),
     "Fuente": "Producción × precio ÷ 365 (editable en Mi empresa)", "Link": None},
    {"Cifra": "Días de respuesta hoy, días de paro previstos y parte por demora", "Valor": f"{dias_hoy} · {dias_paro} · "
     f"{frac:.0%}", "Tipo": ui.tipo("supuesto"), "Fuente": "Reemplazar con el historial de la mina", "Link": None},
    {"Cifra": "Pesos del índice de riesgo y curva de probabilidad", "Valor": "editables en Configuración",
     "Tipo": ui.tipo("supuesto"), "Fuente": "Modelo de Chasqui (calibrar con datos de la mina)", "Link": None},
    {"Cifra": "Empresa, unidades, comunidades, peticiones y precedentes", "Valor": "—", "Tipo": ui.tipo("sintetico"),
     "Fuente": "Demo", "Link": None} if ui.es_demo() else
    {"Cifra": "Unidades, comunidades y relacionistas", "Valor": db.empresa()["nombre"], "Tipo": ui.tipo("fuente"),
     "Fuente": "La empresa (Mi empresa)", "Link": None},
    {"Cifra": "Agua, luz, señal y servicios de cada comunidad (línea base)", "Valor": "calibrados con la pobreza",
     "Tipo": ui.tipo("sintetico"), "Fuente": "Reemplazar con la línea base de la empresa", "Link": None},
])
st.dataframe(fuentes, hide_index=True, width="stretch",
             column_config={"Link": st.column_config.LinkColumn("Link", display_text="abrir"),
                            "Cifra": st.column_config.TextColumn(width="large")})
