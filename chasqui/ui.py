"""
Piezas de interfaz compartidas por las paginas de Chasqui (sesion 05: dashboards).

- Estilos y etiquetas de tipo de dato (✅ fuente · 🔎 calculado · 📐 supuesto · 🧪 sintetico).
- Tablas en cache que se invalidan solas cuando alguien registra o decide algo: la
  "version" de los datos es el numero de eventos de la bitacora. Asi lo que registra el
  relacionista desde su celular aparece al instante en la bandeja del gerente.
- Graficos de Altair con la paleta validada para daltonismo (skill de visualizacion):
  azul para magnitudes, paleta de estado (rojo, naranja, amarillo, verde) siempre con
  icono y texto, nunca solo color.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from motor import db, decision
from motor.config import TIPOS_DATO, load_config
from motor.riesgo import COLORES, ICONOS
from motor.texto import usd

# Paleta de graficos (referencia validada de la skill de visualizacion)
AZUL, NARANJA, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
AZUL_CLARO = "#cde2fb"
TINTA, TINTA2, MUTED, GRILLA, BASE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
CRITICO = "#d03b3b"
VER_TODO = "Ver todo"
RELACIONISTA = "Relacionista en terreno"


def roles() -> list[str]:
    """'Ver como': todo, el relacionista y cada nivel de la matriz de aprobacion de la empresa."""
    return [VER_TODO, RELACIONISTA] + [n["rol"] for n in decision.niveles()]


def es_demo() -> bool:
    """La empresa en uso tiene las comunidades ficticias del demo."""
    from motor import semilla

    return semilla.compatible()


def demo(texto: str) -> str:
    """El aviso de dato ficticio solo cuando lo es."""
    return f" {texto}" if es_demo() else ""


def autorizado(clave_widget: str) -> bool:
    """Si hay una clave de administrador en los Secrets, la pide antes de cambios que afectan a todos."""
    import hmac

    from motor.config import Config

    secreto = Config.credencial("CHASQUI_CLAVE_ADMIN")
    if not secreto:
        return True
    intento = st.text_input("Clave de administrador", type="password", key=clave_widget)
    return bool(intento) and hmac.compare_digest(intento.encode(), secreto.encode())


def estilos() -> None:
    st.markdown("""<style>
    .block-container {padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1280px;}
    .cq-nota {font-size: 0.84rem; color: #52514e;}
    .cq-chip {display:inline-block; padding:1px 8px; border-radius:10px; font-size:0.76rem; margin:0 4px 2px 0;
              background: rgba(181,83,42,0.08); border: 1px solid rgba(181,83,42,0.18); color:#1b1a17;}
    .cq-linea {background:#f3efe8; border-left: 4px solid #b5532a; padding: 0.8rem 1rem; border-radius: 6px;
               font-size: 1.02rem; line-height: 1.5;}
    .cq-paso {font-size:0.9rem; color:#52514e;}
    .cq-grande {font-size: 2.1rem; font-weight: 650; line-height: 1.1;}
    div[data-testid="stMetricValue"] {font-size: 1.55rem;}
    </style>""", unsafe_allow_html=True)


def tipo(t: str) -> str:
    return TIPOS_DATO.get(t, t)


def chip(texto: str) -> str:
    return f"<span class='cq-chip'>{texto}</span>"


def nivel(n: str) -> str:
    return f"{ICONOS.get(n, '')} {n}"


def rol_corto(rol: str) -> str:
    return {"Superintendente de Relaciones Comunitarias": "Superintendente RR.CC.",
            "Gerente de Asuntos Corporativos": "Gerente de Asuntos Corp.",
            "Comité de Gerencia General": "Comité de Gerencia",
            "Relacionista en terreno (fondo pre-aprobado)": "Relacionista (en terreno)"}.get(rol, rol)


def nota(texto: str) -> None:
    st.markdown(f"<span class='cq-nota'>{texto}</span>", unsafe_allow_html=True)


def version_datos() -> str:
    df = db.consulta("SELECT COUNT(*) AS n, MAX(ts) AS t FROM eventos")
    return f"{df.iloc[0]['n']}-{df.iloc[0]['t']}"


def mina_filtro() -> str | None:
    m = st.session_state.get("mina_filtro", "Todas")
    return None if m == "Todas" else m


COLUMNAS_ABIERTAS = ["codigo", "mina", "mina_nombre", "comunidad", "comunidad_id", "titulo", "categoria", "estado",
                     "entrada", "registrado", "nivel", "riesgo", "irp", "p30", "costo_demora", "exposicion",
                     "dias_al_plazo", "monto_pedido", "costo_catalogo", "recomendada", "costo_recomendada", "rol",
                     "nivel_decision", "sla_h", "horas_restantes", "escalamientos", "en_terreno", "lam"]


@st.cache_data(show_spinner=False, ttl=300)
def _abiertas(version: str, minuto: str) -> pd.DataFrame:
    df = db.peticiones("WHERE estado IN (?, ?, ?)", db.ABIERTOS)
    filas = []
    for _, p in df.iterrows():
        a = decision.analizar(p.to_dict())
        filas.append({
            "codigo": p["codigo"], "mina": p["mina"], "mina_nombre": db.mina(p["mina"])["nombre"],
            "comunidad": p["comunidad"], "comunidad_id": p["comunidad_id"], "titulo": p["titulo"],
            "categoria": p["categoria"], "estado": p["estado"], "entrada": p["entrada"], "registrado": p["registrado"],
            "nivel": a.riesgo.nivel, "riesgo": f"{a.riesgo.icono} {a.riesgo.nivel}", "irp": round(a.riesgo.irp),
            "p30": a.riesgo.p30, "costo_demora": a.riesgo.costo_demora_dia, "exposicion": a.riesgo.exposicion,
            "dias_al_plazo": a.riesgo.dias_al_plazo, "monto_pedido": a.monto_pedido, "costo_catalogo": a.costo_catalogo,
            "recomendada": f"{a.recomendada.letra} · {a.recomendada.nombre}", "costo_recomendada": a.recomendada.costo,
            "rol": a.rol, "nivel_decision": a.nivel, "sla_h": a.sla_h, "horas_restantes": a.horas_restantes,
            "escalamientos": a.escalamientos, "en_terreno": a.en_terreno, "lam": a.riesgo.lam,
        })
    out = pd.DataFrame(filas, columns=COLUMNAS_ABIERTAS)  # con columnas aunque no haya nada abierto
    if not out.empty:
        out = out.sort_values("costo_demora", ascending=False).reset_index(drop=True)
    return out


def abiertas() -> pd.DataFrame:
    """Peticiones abiertas con su analisis. Se recalcula si hay eventos nuevos o cambia el minuto."""
    return _abiertas(version_datos(), db.ahora().strftime("%Y%m%d%H%M"))


# --- Calculos pesados en cache: se rehacen solo si cambia la bitacora (alguien registro o decidio algo)
def lambdas() -> list[float]:
    ab = abiertas()
    return list(ab["lam"]) if not ab.empty else []


@st.cache_data(show_spinner=False, ttl=600)
def _ciclo(version: str) -> dict:
    from motor import negocio

    return negocio.ciclo_medido()


def ciclo_medido() -> dict:
    return _ciclo(version_datos())


def caso(**kw) -> dict:
    from motor import negocio

    return negocio.caso(lams=lambdas(), medido=ciclo_medido(), **kw)


@st.cache_data(show_spinner="Armando el plan…", ttl=600)
def _plan(mina_id: str, version: str) -> pd.DataFrame:
    from motor import plan

    return plan.plan_mina(mina_id)


def plan_mina(mina_id: str) -> pd.DataFrame:
    return _plan(mina_id, version_datos())


@st.cache_data(show_spinner="Priorizando soluciones…", ttl=600)
def _sugeridas(version: str) -> pd.DataFrame:
    from motor import plan

    return plan.sugeridas_global(500)


def sugeridas() -> pd.DataFrame:
    return _sugeridas(version_datos())


@st.cache_data(show_spinner=False, ttl=600)
def _niveles(mina_id: str | None, version: str) -> pd.DataFrame:
    from motor import personal

    return personal.nivel_comunidades(mina_id)


def niveles(mina_id: str | None) -> pd.DataFrame:
    return _niveles(mina_id, version_datos())


@st.cache_data(show_spinner="Calculando cobertura…", ttl=600)
def _personal(params_json: str, mina_id: str | None, version: str) -> pd.DataFrame:
    import json

    from motor import personal

    return personal.por_sector(json.loads(params_json), mina_id)


def personal_por_sector(params: dict, mina_id: str | None) -> pd.DataFrame:
    import json

    return _personal(json.dumps(params, sort_keys=True, ensure_ascii=False), mina_id, version_datos())


def texto_sla(h: float) -> str:
    if h == float("inf"):
        return "⏸️ en pausa: falta información"
    if h <= 0 and h > -0.01:
        return "✅ en terreno"
    if h < 0:
        return f"⛔ vencido hace {abs(h):.0f} h"
    if h < 1:
        return f"⏰ quedan {h * 60:.0f} min"
    return f"quedan {h:.0f} h" if h < 48 else f"quedan {h / 24:.1f} días"


def ir_a_ficha(codigo: str) -> None:
    st.session_state["ficha"] = codigo
    st.switch_page("paginas/ficha.py")


# ----------------------------------------------------------------------- graficos
def _base(chart: alt.Chart, alto: int) -> alt.Chart:
    return (chart.properties(height=alto)
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=TINTA2, titleColor=TINTA2, gridColor=GRILLA, domainColor=BASE,
                            tickColor=BASE, labelFontSize=11, titleFontSize=11, titleFontWeight="normal")
            # Leyenda a la derecha: en Streamlit (autosize "fit") una leyenda arriba o abajo aplasta el grafico.
            .configure_legend(labelColor=TINTA2, titleColor=TINTA2, labelFontSize=11))


def barras_h(df: pd.DataFrame, x: str, y: str, titulo_x: str, formato: str = ",.0f", alto: int | None = None,
             color: str = AZUL, tooltip_extra: list | None = None, orden: str = "-x") -> alt.Chart:
    """Barras horizontales de una sola serie (magnitud): un solo tono, extremos redondeados."""
    tips = [alt.Tooltip(f"{y}:N", title=""), alt.Tooltip(f"{x}:Q", title=titulo_x, format=formato)]
    tips += tooltip_extra or []
    eje = "~s" if "$" in formato else formato  # montos: 1.2M en el eje, US$ 1,234,567 en el tooltip
    ch = alt.Chart(df).mark_bar(color=color, cornerRadiusEnd=4, height=14).encode(
        x=alt.X(f"{x}:Q", title=titulo_x, axis=alt.Axis(format=eje, tickCount=5)),
        y=alt.Y(f"{y}:N", sort=orden, title=None, axis=alt.Axis(labelLimit=260, labelOverlap=False)),
        tooltip=tips)
    return _base(ch, alto or 60 + 30 * len(df))


def estado_color() -> alt.Scale:
    return alt.Scale(domain=list(COLORES), range=list(COLORES.values()))


def fuente_pie(*fuentes: tuple[str, str]) -> None:
    partes = [f"[{n}]({u})" if u else n for n, u in fuentes]
    nota("Fuentes: " + " · ".join(partes))


def leyenda_tipos() -> None:
    nota("Tipo de cada cifra: " + " · ".join(TIPOS_DATO.values()) +
         ". Las cifras 🔎 se calculan con datos oficiales; las 📐 son supuestos editables que una mina reemplaza "
         "con sus propios datos.")


def usd_col(titulo: str, ayuda: str | None = None) -> st.column_config.NumberColumn:
    return st.column_config.NumberColumn(titulo, format="US$ %,d", help=ayuda)


def cfg():
    return load_config()


__all__ = ["usd", "nivel", "tipo", "chip", "nota", "abiertas", "texto_sla", "ir_a_ficha", "barras_h"]
