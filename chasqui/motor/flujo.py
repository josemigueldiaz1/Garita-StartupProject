"""
El flujo completo de terreno a decision (4.5 del encargo), en un solo lugar.

    1. Registro en terreno  -> audio, foto/PDF o texto, lo antes posible
    2. Procesamiento solo   -> transcripcion (Whisper) u OCR, extraccion (IA o reglas),
                               costo (catalogo), riesgo, opciones y ruta de aprobacion
    3. Llega a quien decide -> ficha de una pagina en la bandeja del nivel que corresponde,
                               con plazo; si vence, sube sola

La app, el servidor MCP y las pruebas usan estas mismas funciones. Cada paso guarda su
duracion: es la evidencia de cuanto tiempo se ahorra.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta

import pandas as pd

from . import db, decision, extraccion, reglas
from . import catalogo as cat
from .esquemas import PeticionExtraida


def borrador_desde_texto(texto: str, mina_id: str | None, canal: str, relacionista: str,
                         entrada: str = "texto", transcripcion: dict | None = None, archivo: str | None = None,
                         usar_ia: bool = True, comunidad_id: str | None = None) -> dict:
    """Paso 2: texto -> peticion lista para revisar. No guarda nada todavia."""
    t0 = time.perf_counter()
    # Se busca la comunidad en TODAS las unidades: si el relacionista dejo seleccionada otra
    # unidad, la comunidad correcta igual aparece (y se avisa del cambio de unidad).
    coms = db.comunidades()
    mina_nombre = db.mina(mina_id)["nombre"] if mina_id else "no indicada"
    obj, com_id, meta = extraccion.extraer(texto, coms, mina_nombre, canal, date.today(), usar_ia)
    if comunidad_id:
        com_id = comunidad_id
    if com_id and mina_id and db.comunidad(com_id)["mina"] != mina_id:
        meta["aviso"] = (meta.get("aviso", "") + f" La comunidad detectada pertenece a la "
                         f"{db.mina(db.comunidad(com_id)['mina'])['nombre']}.").strip()
    # Si el relacionista se presenta en la nota ("habla Edwin Ccahua"), se usa ese nombre.
    detectado = reglas.identificar_relacionista(texto, db.relacionistas())
    return {"extraido": obj, "comunidad_id": com_id, "texto": texto, "entrada": entrada, "canal": canal,
            "registrado_por": detectado or relacionista, "relacionista_detectado": detectado,
            "transcripcion": transcripcion, "archivo": archivo, "meta": meta,
            "segundos_extraccion": round(time.perf_counter() - t0, 2)}


def a_peticion(b: dict, ahora: datetime | None = None, ocurrido: datetime | None = None) -> dict:
    """Convierte el borrador (ya revisado por el relacionista) en una fila de peticiones."""
    ahora = ahora or db.ahora()
    e: PeticionExtraida = b["extraido"]
    com = db.comunidad(b["comunidad_id"])
    monto_usd = None
    if e.monto_pedido:
        monto_usd = e.monto_pedido / cat.tc() if (e.moneda or "PEN") == "PEN" else e.monto_pedido
    soluciones = [{"id": p.solucion_id, "cantidad": p.cantidad, "descripcion": p.descripcion}
                  for p in e.pedidos if p.solucion_id]
    tr = b.get("transcripcion") or {}
    return {
        "codigo": b.get("codigo") or db.siguiente_codigo(), "mina": com["mina"], "comunidad_id": com["id"],
        "comunidad": com["nombre"], "registrado_por": b["registrado_por"], "canal": b["canal"],
        "entrada": b["entrada"], "ocurrido": ocurrido or ahora, "registrado": ahora,
        "procesado": ahora + timedelta(seconds=b.get("segundos_total", 0)),
        "segundos_proceso": b.get("segundos_total", 0), "titulo": e.titulo, "resumen": e.resumen,
        "texto": b["texto"], "segmentos": tr.get("segmentos", []), "citas": e.citas, "archivo": b.get("archivo"),
        "categoria": e.categoria, "soluciones": soluciones, "monto_pedido_usd": monto_usd,
        "beneficiarios": e.beneficiarios, "plazo": (ahora.date() + timedelta(days=e.plazo_dias)).isoformat()
        if e.plazo_dias is not None else None, "medida": e.medida, "tension": e.tension, "base": e.base,
        "externos": len(e.actores_externos), "actores": e.actores_externos, "extractor": b["meta"]["extractor"],
        "costo_ia_usd": b["meta"].get("costo_usd", 0.0), "faltantes": e.faltantes,
        "estado": "Pendiente de decisión", "opcion": None, "monto_aprobado_usd": None, "techo_usd": None,
        "decidido_por": None, "decidido": None, "comunicado": None, "nota": "",
    }


def registrar(p: dict) -> decision.Analisis:
    """Paso 3: guarda, analiza y deja la ficha en la bandeja de quien decide."""
    db.insertar_peticion(p)
    reg = pd.Timestamp(p["registrado"]).to_pydatetime()
    db.evento(p["codigo"], p["registrado_por"], "Registro en terreno",
              f"{p['comunidad']} · {p['canal']} · entrada: {p['entrada']}", ts=reg)
    a = decision.analizar(p)
    proc = pd.Timestamp(p["procesado"]).to_pydatetime()
    db.evento(p["codigo"], "Chasqui", "Procesamiento automático",
              f"{p['extractor']} · {p['segundos_proceso']:.0f} s · riesgo {a.riesgo.nivel.lower()} "
              f"({a.riesgo.irp:.0f}/100)", ts=proc)
    db.evento(p["codigo"], "Chasqui", "Ficha enviada", f"Bandeja: {a.rol}", ts=proc + timedelta(seconds=1))
    if a.en_terreno:
        db.evento(p["codigo"], "Chasqui", "Habilitado para comprometer en terreno",
                  f"Cabe en el fondo pre-aprobado ({a.recomendada.letra} · {a.recomendada.costo:,.0f} US$)",
                  ts=proc + timedelta(seconds=2))
    return a


def decidir(codigo: str, opcion: str, quien: str, monto: float | None = None, techo: float | None = None,
            nota: str = "", estado: str = "Decidida") -> None:
    ahora = db.ahora()
    db.actualizar(codigo, estado=estado, opcion=opcion, monto_aprobado_usd=monto, techo_usd=techo,
                  decidido_por=quien, decidido=ahora, nota=nota)
    detalle = f"Opción {opcion}" + (f" · US$ {monto:,.0f}" if monto else "") + (f" · techo US$ {techo:,.0f}"
                                                                                 if techo else "")
    db.evento(codigo, quien, "Decisión" if estado != "Comprometida en terreno" else "Compromiso en terreno",
              detalle + (f" · {nota}" if nota else ""), ts=ahora)


def pedir_informacion(codigo: str, quien: str, que: str) -> None:
    db.actualizar(codigo, estado="Información solicitada", nota=que)
    db.evento(codigo, quien, "Información solicitada", que)


def revisar_escalamientos() -> int:
    """Deja en la bitacora cada escalamiento automatico por plazo vencido (una sola vez)."""
    n = 0
    abiertas = db.peticiones("WHERE estado IN (?, ?)", ("Pendiente de decisión", "Escalada"))
    ev = db.eventos()
    for _, p in abiertas.iterrows():
        a = decision.analizar(p.to_dict())
        if a.escalamientos <= 0:
            continue
        marca = f"Escalamiento automático a: {a.rol}"
        if ((ev["codigo"] == p["codigo"]) & (ev["accion"] == marca)).any():
            continue
        vencio = pd.Timestamp(p["registrado"]) + pd.Timedelta(hours=a.sla_h * a.escalamientos)
        db.evento(p["codigo"], "Chasqui", marca, f"Venció el plazo de {a.sla_h:.0f} h sin decisión",
                  ts=vencio.to_pydatetime())
        db.actualizar(p["codigo"], estado="Escalada")
        n += 1
    return n
