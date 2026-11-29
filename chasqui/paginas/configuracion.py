"""Configuracion: pesos del modelo de riesgo y datos de la bandeja."""

from __future__ import annotations

import streamlit as st

import ui
from motor import db, semilla
from motor.config import load_config
from motor.llm import ClienteLLM
from motor.riesgo import FACTORES

cfg = load_config()
st.title("⚙️ Configuración")
st.caption("Las unidades, las comunidades, el costo por día y quién aprueba se editan en 🏢 Mi empresa.")

st.subheader("Peso de cada factor en el riesgo de paralización")
pesos = db.ajuste("pesos_riesgo", dict(cfg.riesgo["pesos"]))
cols = st.columns(4)
nuevos = {k: cols[i % 4].slider(FACTORES[k], 0.0, 0.5, float(pesos[k]), 0.01, key=f"peso_{k}")
          for i, k in enumerate(pesos)}
st.caption(f"Los pesos suman {sum(nuevos.values()):.2f}; el índice se lleva a una escala de 0 a 100.")
ok = ui.autorizado("clave_config")
c1, c2 = st.columns([1, 3])
if c1.button("Guardar", type="primary", disabled=not ok):
    db.guardar_ajuste("pesos_riesgo", nuevos)
    st.cache_data.clear()
    st.success("Guardado. Se aplica a todas las peticiones y a todos los usuarios.")
if c2.button("Volver a los pesos por defecto", disabled=not ok):
    db.guardar_ajuste("pesos_riesgo", dict(cfg.riesgo["pesos"]))
    for k in pesos:
        st.session_state.pop(f"peso_{k}", None)
    st.cache_data.clear()
    st.rerun()

st.divider()
st.subheader("Datos de la bandeja")
n = len(db.peticiones())
if semilla.compatible():
    etiqueta, ayuda = "↺ Reiniciar los datos de ejemplo", "Borra lo registrado y vuelve a las peticiones de ejemplo."
else:
    etiqueta, ayuda = "🗑️ Vaciar peticiones y compromisos", "Borra todo lo registrado. La empresa no cambia."
c1, c2 = st.columns([1, 3])
confirmar = c2.checkbox(f"Sí, borrar las {n} peticiones registradas", key="conf_reinicio") if n else True
if c1.button(etiqueta, help=ayuda, disabled=not (ok and confirmar)):
    if semilla.compatible():
        db.iniciar(forzar=True)
    else:
        db.vaciar()
    st.cache_data.clear()
    for k in list(st.session_state):
        if not k.startswith(("mina_filtro", "rol")):
            del st.session_state[k]
    st.success("Listo.")
gastado = ClienteLLM(cfg).costos.total_usd()
st.caption(f"{n} peticiones · gasto en IA en este servidor: US$ {gastado:.4f} (tope: US$ {cfg.tope_usd():.2f}).")
