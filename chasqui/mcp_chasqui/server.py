"""
Servidor MCP de Chasqui: las peticiones, el catalogo y los planes dentro de Claude.

    python chasqui/mcp_chasqui/server.py                       # el servidor, por stdio
    claude mcp add chasqui -- python chasqui/mcp_chasqui/server.py
    pytest chasqui/tests/test_mcp.py                          # el contrato del servidor

Un gerente que se prepara para una mesa de dialogo le pide a Claude: "¿que tenemos
abierto con Hatun Ayllu y cuanto deberiamos ofrecer?". El MCP pone los datos y la
skill ``preparar-negociacion`` pone el metodo. Es el mismo patron del servidor de Garita
en este repositorio y del proyecto de la sesion 04 del curso.

Tres reglas:

1. **Las cuentas las hace Python.** Costos, riesgo, opciones y mandato salen del motor
   de Chasqui; el modelo solo elige que herramienta llamar y como contarlo.
2. **Cada cifra dice que es:** fuente, calculado, supuesto o sintetico.
3. **Solo lectura.** Las decisiones se toman en la app, con el rol que corresponde.
"""

from __future__ import annotations

import math
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
from fastmcp import FastMCP  # noqa: E402
from fastmcp.exceptions import ToolError  # noqa: E402

from motor import catalogo as cat  # noqa: E402
from motor import db, decision, negocio, personal, plan  # noqa: E402

# ===== HERRAMIENTA 04 · MCP =====
# --- 04.1 Servidor: nombre, instrucciones y anotaciones de solo lectura
SOLO_LECTURA = {"readOnlyHint": True, "openWorldHint": False}
mcp = FastMCP("chasqui", instructions=(
    "Datos de Chasqui para responder peticiones de comunidades vecinas a operaciones mineras en el Peru: "
    "peticiones abiertas con su riesgo de paralizacion, costo de esperar, solucion del catalogo y quien decide; "
    "catalogo de soluciones con costos (inversion, equipamiento y operacion; las obras toman la mediana de "
    "contratos reales del OECE); plan por mina; personal en terreno; caso de negocio. "
    "Orden sugerido: peticiones_abiertas -> ficha_peticion -> costo_solucion o catalogo_soluciones -> plan_mina. "
    "No calcules costos ni riesgos a mano: usa las herramientas. Indica el tipo de cada cifra (fuente, calculado, "
    "supuesto o sintetico). La empresa, las comunidades y las peticiones del demo son ficticias: dilo si te "
    "preguntan por casos reales. No inventes nombres de personas."))


# --- 04.2 Salidas: valores de pandas a JSON limpio
def _valor(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return [_valor(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _valor(x) for k, x in v.items()}
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        try:
            v = v.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return None
        return round(v, 2)
    if isinstance(v, (pd.Timestamp, datetime)):
        return pd.Timestamp(v).isoformat(sep=" ", timespec="minutes")
    if isinstance(v, date):
        return v.isoformat()
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def _registros(df: pd.DataFrame, columnas: list[str], limite: int = 50) -> list[dict]:
    if df is None or df.empty:
        return []
    df = df[[c for c in columnas if c in df.columns]].head(limite)
    return [{k: _valor(v) for k, v in fila.items()} for fila in df.to_dict("records")]


def _mina(mina: str | None) -> str | None:
    if mina is None or not str(mina).strip():
        return None
    ids = {m["id"]: m["id"] for m in db.minas()} | {m["nombre"].upper(): m["id"] for m in db.minas()} | \
          {m["nombre"].upper().replace("UNIDAD ", ""): m["id"] for m in db.minas()}
    clave = str(mina).strip().upper()
    if clave not in ids:
        raise ToolError(f"Unidad minera desconocida: {mina!r}. Opciones: {', '.join(m['nombre'] for m in db.minas())}.")
    return ids[clave]


# --- 04.3 Peticiones: la bandeja y la ficha
@mcp.tool(annotations=SOLO_LECTURA)
def peticiones_abiertas(mina: str | None = None, nivel_riesgo: str | None = None) -> list[dict]:
    """Peticiones abiertas, de la mas cara de esperar a la menos. Filtros: mina (Wayra, Qori, Yuraq) y nivel_riesgo
    (Crítico, Alto, Medio, Bajo). Cada fila trae riesgo, costo de esperar un dia (US$), pedido, costo real del
    catalogo, opcion recomendada, quien decide y horas que quedan para decidir. 🧪 datos de demostracion."""
    db.iniciar()
    m = _mina(mina)
    ab = db.peticiones("WHERE estado IN (?, ?, ?)", db.ABIERTOS)
    filas = []
    for _, p in ab.iterrows():
        if m and p["mina"] != m:
            continue
        a = decision.analizar(p.to_dict())
        if nivel_riesgo and a.riesgo.nivel.lower() != nivel_riesgo.strip().lower():
            continue
        filas.append({"codigo": p["codigo"], "mina": db.mina(p["mina"])["nombre"], "comunidad": p["comunidad"],
                      "peticion": p["titulo"], "riesgo": a.riesgo.nivel, "indice_riesgo": round(a.riesgo.irp),
                      "costo_esperar_un_dia_usd": round(a.riesgo.costo_demora_dia),
                      "pedido_usd": _valor(a.monto_pedido), "costo_real_catalogo_usd": _valor(a.costo_catalogo),
                      "recomendada": f"{a.recomendada.letra} · {a.recomendada.nombre}", "decide": a.rol,
                      "horas_para_decidir": _valor(a.horas_restantes), "estado": p["estado"]})
    return sorted(filas, key=lambda f: -f["costo_esperar_un_dia_usd"])


@mcp.tool(annotations=SOLO_LECTURA)
def ficha_peticion(codigo: str) -> dict:
    """La ficha de decision de una peticion (codigo PET-26-NNN): resumen, citas de la comunidad, soluciones del
    catalogo con su costo, riesgo y sus factores, opciones con valor neto, recomendacion y por que, mandato de
    negociacion, quien decide y plazo, precedentes y notas (Obras por Impuestos, fondo social)."""
    db.iniciar()
    p = db.peticion(codigo.strip().upper())
    if not p:
        raise ToolError(f"No existe la peticion {codigo!r}. Usa peticiones_abiertas para ver los codigos.")
    a = decision.analizar(p)
    return _valor({
        "codigo": p["codigo"], "comunidad": p["comunidad"], "mina": db.mina(p["mina"])["nombre"],
        "titulo": p["titulo"], "resumen": p["resumen"], "citas": p["citas"], "registrado": p["registrado"],
        "registrado_por": p["registrado_por"], "canal": p["canal"], "entrada": p["entrada"], "estado": p["estado"],
        "en_una_linea": decision.en_una_linea(p, a).replace("**", ""),
        "riesgo": {"nivel": a.riesgo.nivel, "indice": a.riesgo.irp, "prob_paro_30_dias": a.riesgo.p30,
                   "costo_esperar_un_dia_usd": a.riesgo.costo_demora_dia,
                   "perdida_si_hay_paro_usd": a.riesgo.perdida_si_ocurre, "aportes_por_factor": a.riesgo.aportes,
                   "tipo_dato": "supuesto (modelo de Chasqui) con conflictos de la Defensoria (fuente)"},
        "pedido_usd": a.monto_pedido, "costo_real_catalogo_usd": a.costo_catalogo,
        "referencia_precedentes_usd": a.referencia_precedentes,
        "soluciones": [{"id": s["id"], "nombre": s["nombre"], "cantidad": s["cantidad"], "unidad": s["unidad"],
                        "inversion_usd": s["costo"]["inversion"], "equipamiento_usd": s["costo"]["equipamiento"],
                        "operacion_anual_usd": s["costo"]["operacion_anual"], "total_usd": s["costo"]["total"],
                        "tipo_inversion": s["costo"]["tipos"]["inversion"], "ejecutor": s["ejecutor"],
                        "obras_por_impuestos": s["oxi"]} for s in a.soluciones],
        "opciones": [{"letra": o.letra, "nombre": o.nombre, "costo_usd": o.costo, "perdida_evitada_usd": o.evitada,
                      "contagio_usd": o.contagio, "valor_neto_usd": o.neto, "equidad": o.equidad}
                     for o in a.opciones],
        "recomendada": {"letra": a.recomendada.letra, "nombre": a.recomendada.nombre, "por_que": a.por_que},
        "mandato_usd": a.mandato, "decide": a.rol, "plazo_horas": a.sla_h, "vence": a.vence,
        "escalamientos": a.escalamientos, "notas": [n.replace("**", "") for n in a.notas],
        "precedentes": _registros(a.precedentes, ["anio", "comunidad", "descripcion", "beneficiarios", "monto_usd",
                                                  "resultado"]),
        "tipo_dato_caso": "sintetico (demo)",
    })


# --- 04.4 Catalogo y costos
@mcp.tool(annotations=SOLO_LECTURA)
def catalogo_soluciones(categoria: str | None = None) -> list[dict]:
    """Catalogo de soluciones con costos en US$ por unidad: inversion, equipamiento, operacion anual, total a sus
    anios de operacion, tipo de dato de cada componente (calculado = mediana de obras reales del OECE; supuesto),
    plazo de implementacion y si se puede ejecutar por Obras por Impuestos. Filtro opcional por categoria."""
    t = cat.tabla()
    if categoria:
        t = t[t["categoria"].str.lower().str.contains(categoria.strip().lower()[:6])]
    return _registros(t, ["id", "categoria", "solucion", "unidad", "inversion_usd", "equipamiento_usd",
                          "operacion_anual_usd", "anios", "total_usd", "tipo_inversion", "plazo_meses", "oxi",
                          "n_oece", "p25_usd", "p75_usd", "incluye"], 100)


@mcp.tool(annotations=SOLO_LECTURA)
def costo_solucion(solucion_id: str, cantidad: float = 1.0, anios: int | None = None) -> dict:
    """Costo en US$ de `cantidad` unidades de una solucion del catalogo (por ejemplo DEP-COLISEO, 1; EDU-BECA-TEC,
    12) con `anios` de operacion (por defecto, los del catalogo)."""
    sid = solucion_id.strip().upper()
    if sid not in cat.catalogo():
        raise ToolError(f"Solucion desconocida {solucion_id!r}. Usa catalogo_soluciones para ver los IDs.")
    if cantidad <= 0:
        raise ToolError("La cantidad debe ser mayor que cero.")
    c = cat.costo(sid, float(cantidad), anios)
    c["tipo_cambio"] = cat.tipo_cambio()
    return _valor(c)


# --- 04.5 Plan, personal y caso de negocio
@mcp.tool(annotations=SOLO_LECTURA)
def plan_mina(mina: str) -> dict:
    """Plan de soluciones de una unidad minera (Wayra, Qori o Yuraq): por comunidad, compromisos vencidos,
    peticiones abiertas y brechas de la linea base, con costo a 5 anios, beneficiarios, perdida evitada y si
    entra en el fondo social del proximo anio."""
    db.iniciar()
    m = _mina(mina)
    if not m:
        raise ToolError("Indica la unidad minera: Wayra, Qori o Yuraq.")
    pl = plan.plan_mina(m)
    return {"mina": db.mina(m)["nombre"], "fondo_social_anual_usd": db.mina(m)["fondo_social_anual_usd"],
            "total_plan_usd": _valor(pl["total"].sum()),
            "soluciones": _registros(pl, ["comunidad", "distrito", "pobreza_pct", "origen", "referencia", "solucion",
                                          "cantidad", "total", "beneficiarios", "riesgo_evitado", "tramo", "motivo"],
                                     100)}


@mcp.tool(annotations=SOLO_LECTURA)
def personal_terreno(mina: str | None = None) -> list[dict]:
    """Relacionistas por sector: ocupacion, dias que tarda en registrarse lo que pasa en la comunidad prioritaria,
    cuantos faltan y costo adicional al anio (teoria de colas, supuestos editables)."""
    db.iniciar()
    return _registros(personal.por_sector(mina_id=_mina(mina)),
                      ["mina_nombre", "sector_nombre", "comunidades_lista", "relacionistas", "recomendados",
                       "faltan", "utilizacion", "latencia_dias", "latencia_dias_recomendado", "costo_adicional_usd"])


@mcp.tool(annotations=SOLO_LECTURA)
def caso_negocio(dias_respuesta_hoy: float = 30, dias_respuesta_chasqui: float | None = None,
                 dias_paralizacion_previstos: float = 12, fraccion_por_demora: float = 0.5) -> dict:
    """Dias de paralizacion evitados y ahorro anual por responder mas rapido, con los supuestos indicados."""
    db.iniciar()
    c = negocio.caso(dias_respuesta_hoy, dias_respuesta_chasqui, dias_paralizacion_previstos, fraccion_por_demora)
    c.pop("medido", None)
    return _valor(c | {"tipo_dato": "supuestos editables + peticiones del demo"})


if __name__ == "__main__":
    mcp.run()
