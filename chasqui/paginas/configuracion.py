"""Configuracion: ajustes del modelo de riesgo, costo por dia de cada unidad y reinicio del demo."""

from __future__ import annotations

import streamlit as st

from motor import db
from motor.config import load_config
from motor.llm import ClienteLLM
from motor.riesgo import FACTORES

cfg = load_config()
st.title("⚙️ Configuración")

st.subheader("Costo de un día de paralización")
cols = st.columns(len(db.minas()))
costos = {m["id"]: cols[i].number_input(f"{m['nombre']} (US$)", 100_000, 20_000_000, int(db.costo_dia(m["id"])),
                                        100_000, key=f"cd_{m['id']}", help=m["costo_dia_nota"])
          for i, m in enumerate(db.minas())}

st.subheader("Peso de cada factor en el riesgo de paralización")
pesos = db.ajuste("pesos_riesgo", dict(cfg.riesgo["pesos"]))
cols = st.columns(4)
nuevos = {k: cols[i % 4].slider(FACTORES[k], 0.0, 0.5, float(pesos[k]), 0.01, key=f"peso_{k}")
          for i, k in enumerate(pesos)}
st.caption(f"Los pesos suman {sum(nuevos.values()):.2f}; el índice se lleva a una escala de 0 a 100.")

if st.button("Guardar", type="primary"):
    db.guardar_ajuste("pesos_riesgo", nuevos)
    for k, v in costos.items():
        db.guardar_ajuste(f"costo_dia_{k}", v)
    st.cache_data.clear()
    st.success("Guardado. Se aplica a todas las peticiones y a todos los usuarios.")

st.divider()
st.subheader("Datos del demo")
c1, c2 = st.columns([1, 3])
if c1.button("↺ Reiniciar el demo", help="Borra lo registrado y vuelve a los datos de demostración."):
    db.iniciar(forzar=True)
    st.cache_data.clear()
    st.session_state.clear()
    st.success("Demo reiniciado.")
gastado = ClienteLLM(cfg).costos.total_usd()
c2.caption(f"{len(db.peticiones())} peticiones · gasto en IA en este servidor: US$ {gastado:.4f} "
           f"(tope: US$ {cfg.tope_usd():.2f}).")
