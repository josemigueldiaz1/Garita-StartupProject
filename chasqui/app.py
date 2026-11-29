"""
Chasqui · de la voz de la comunidad a la decision del gerente.

    streamlit run chasqui/app.py          # desde la raiz del repo (como en Streamlit Cloud)
    cd chasqui && streamlit run app.py    # o desde esta carpeta

Los chasquis eran los mensajeros del Tahuantinsuyo: corrian por postas y llevaban la
informacion de un extremo del imperio al otro en dias. Chasqui hace eso entre la
asamblea comunal y la mesa del gerente: el relacionista graba un audio, la IA lo
transcribe y lo convierte en una peticion costeada, con riesgo y ruta de aprobacion, y
la ficha llega a quien puede decidir, con un plazo.

Todo corre sin clave (modo demo con reglas). Con DEEPSEEK_API_KEY en .env o en los
Secrets de Streamlit Cloud, la extraccion la hace un LLM.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:  # en Streamlit Cloud la app corre desde la raiz del repo
    sys.path.insert(0, str(AQUI))

import motor  # noqa: E402
import recarga  # noqa: E402

# Si el codigo cambio desde que este proceso lo cargo (un push nuevo), se recargan los modulos.
# Sin esto, Streamlit Cloud vuelve a correr las paginas nuevas con los modulos viejos en memoria.
recarga.si_cambio(motor, AQUI)

from motor import db  # noqa: E402
from motor.config import Config, load_config  # noqa: E402
from motor.llm import ClienteLLM  # noqa: E402
import ui  # noqa: E402

# ===== HERRAMIENTA 05 · Dashboards (Streamlit) =====
# --- 05.1 Pagina, estilos, base de datos y navegacion por roles
st.set_page_config(page_title="Chasqui · de la comunidad a la decisión", page_icon="📯", layout="wide")
ui.estilos()
cfg = load_config()


@st.cache_resource(show_spinner="Preparando la base del demo…")
def _iniciar() -> bool:
    db.iniciar()
    return True


_iniciar()
if not db.ruta_db().exists():  # la nube borro el archivo: se vuelve a sembrar
    db.iniciar()


@st.cache_resource(show_spinner=False)
def _precalentar_voz() -> bool:
    """Baja y carga Whisper en segundo plano al arrancar: la primera nota de voz del demo no espera la descarga."""
    import threading

    from motor import voz

    threading.Thread(target=voz.modelo, args=(cfg.voz["modelo"],), daemon=True).start()
    return True


_precalentar_voz()

paginas = {
    "Operación": [
        st.Page("paginas/registro.py", title="Registro en terreno", icon="🎙️", url_path="registro"),
        st.Page("paginas/bandeja.py", title="Decidir hoy", icon="📥", url_path="decidir-hoy", default=True),
        st.Page("paginas/ficha.py", title="Ficha de decisión", icon="⚖️", url_path="ficha"),
    ],
    "Planificación": [
        st.Page("paginas/plan.py", title="Plan y mapa por mina", icon="🗺️", url_path="plan"),
        st.Page("paginas/catalogo.py", title="Catálogo de soluciones", icon="📚", url_path="catalogo"),
        st.Page("paginas/personal.py", title="Personal en terreno", icon="👥", url_path="personal"),
        st.Page("paginas/sugeridas.py", title="Soluciones sugeridas", icon="💡", url_path="sugeridas"),
    ],
    "Ajustes": [
        st.Page("paginas/empresa.py", title="Mi empresa", icon="🏢", url_path="mi-empresa"),
        st.Page("paginas/configuracion.py", title="Configuración", icon="⚙️", url_path="configuracion"),
    ],
}
nav = st.navigation(paginas)

# --- 05.2 Barra lateral: quien eres, que unidad miras y en que modo esta la app
# Si la empresa cambio (otras unidades u otros cargos), lo elegido antes puede ya no existir.
unidades = ["Todas"] + [m["id"] for m in db.minas()]
if st.session_state.get("mina_filtro") not in unidades:
    st.session_state["mina_filtro"] = "Todas"
if st.session_state.get("rol") not in ui.roles():
    st.session_state["rol"] = ui.VER_TODO
with st.sidebar:
    st.markdown("## 📯 Chasqui")
    st.caption(f"{db.empresa()['nombre']} · de la voz de la comunidad a la decisión, en horas.")
    st.selectbox("Unidad minera", unidades, key="mina_filtro",
                 format_func=lambda m: "Todas las unidades" if m == "Todas" else
                 " · ".join(x for x in (db.mina(m)["nombre"], db.mina(m)["mineral"].lower()) if x))
    st.selectbox("Ver como", ui.roles(), key="rol",
                 help="Cada nivel ve en su bandeja lo que le toca decidir. 'Ver todo' muestra todo.")
    ok, motivo = ClienteLLM(cfg).disponible()
    if ok:
        st.success("IA en vivo (DeepSeek) con tope de gasto.", icon="🧠")
    else:
        st.info(f"Modo demo: {motivo}", icon="ℹ️")
    st.caption(f"🎧 Voz: Whisper {cfg.voz['modelo']} abierto, en el servidor · "
               f"{'🔑 clave cargada' if Config.estado_credenciales()['DEEPSEEK_API_KEY'] else 'sin clave de IA'}")
    reales = ("Los costos de obras (OECE), el tipo de cambio (BCRP), la pobreza (INEI) y los conflictos "
              "(Defensoría) son datos reales.")
    if ui.es_demo():
        st.markdown(f"<span class='cq-nota'>🧪 {db.empresa()['nombre']}, sus unidades, comunidades y peticiones "
                    f"son ficticias. {reales}</span>", unsafe_allow_html=True)
    else:
        st.markdown(f"<span class='cq-nota'>{reales}</span>", unsafe_allow_html=True)
    st.markdown(f"[Código en GitHub]({cfg.proyecto['repo']})")

nav.run()
