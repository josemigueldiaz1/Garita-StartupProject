"""
Lo que sale de Chasqui hacia las personas: ficha de decision en Word, carta de respuesta,
mensaje de WhatsApp para avisar al que decide y el plan por mina en Excel.

El paso 3 del flujo ("el resultado llega a quien corresponde, resumido y didactico") no
termina en la pantalla: el gerente puede estar en Lima o en el campamento. Por eso cada
ficha se puede mandar como un mensaje de WhatsApp de cinco lineas con el link a la app,
o descargar como un Word de una pagina para el comite.
"""

from __future__ import annotations

import io
import urllib.parse

import pandas as pd

from .decision import Analisis
from .texto import usd


def mensaje_whatsapp(p: dict, a: Analisis, url_app: str = "") -> str:
    lineas = [
        f"{a.riesgo.icono} *Chasqui · {p['codigo']}* — decide: {a.rol}",
        f"*{p['comunidad']}* pide: {p['titulo']}",
        f"Riesgo {a.riesgo.nivel.lower()} ({a.riesgo.irp:.0f}/100) · esperar 1 día cuesta {usd(a.riesgo.costo_demora_dia)}",
    ]
    if a.costo_catalogo:
        lineas.append(f"Pedido {usd(a.monto_pedido)} · costo real {usd(a.costo_catalogo)}")
    lineas.append(f"Recomendado: {a.recomendada.letra} · {a.recomendada.nombre} ({usd(a.recomendada.costo)})")
    if a.sla_h:
        lineas.append(f"Plazo para decidir: {a.vence:%d/%m %H:%M}")
    if url_app:
        lineas.append(url_app)
    return "\n".join(lineas)


def link_whatsapp(texto: str) -> str:
    return "https://wa.me/?text=" + urllib.parse.quote(texto)


def ficha_docx(p: dict, a: Analisis, linea: str) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    est = doc.styles["Normal"]
    est.font.name = "Calibri"
    est.font.size = Pt(10.5)
    doc.add_heading(f"Ficha de decisión · {p['codigo']}", level=1)
    sub = doc.add_paragraph(f"{p['comunidad']} · {p['mina']} · registrada por {p['registrado_por']} el "
                            f"{pd.Timestamp(p['registrado']):%d/%m/%Y %H:%M} · canal: {p['canal']}")
    sub.runs[0].font.color.rgb = RGBColor(0x52, 0x51, 0x4E)
    doc.add_paragraph(linea.replace("**", ""))
    doc.add_heading("Lo que piden", level=2)
    doc.add_paragraph(p.get("resumen") or p["titulo"])
    for c in p.get("citas") or []:
        doc.add_paragraph(f"«{c}»", style="Intense Quote")
    doc.add_heading("Números", level=2)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light Grid Accent 1"
    for k, v in [("Riesgo de paralización", f"{a.riesgo.nivel} ({a.riesgo.irp:.0f}/100)"),
                 ("Probabilidad de paro en 30 días sin respuesta", f"{a.riesgo.p30:.0%}"),
                 ("Costo de esperar un día", usd(a.riesgo.costo_demora_dia)),
                 ("Pérdida si ocurre el paro", usd(a.riesgo.perdida_si_ocurre)),
                 ("Monto pedido", usd(a.monto_pedido)),
                 ("Costo real de la solución (catálogo, 5 años)", usd(a.costo_catalogo)),
                 ("Referencia de precedentes", usd(a.referencia_precedentes)),
                 ("Decide", a.rol), ("Plazo para decidir", f"{a.vence:%d/%m/%Y %H:%M}" if a.sla_h else "en terreno")]:
        fila = t.add_row().cells
        fila[0].text, fila[1].text = k, str(v)
    doc.add_heading("Soluciones del catálogo", level=2)
    for s in a.soluciones:
        c = s["costo"]
        doc.add_paragraph(f"{s['nombre']} × {s['cantidad']:g} ({s['unidad']}): inversión {usd(c['inversion'])}, "
                          f"equipamiento {usd(c['equipamiento'])}, operación {usd(c['operacion_anual'])} al año. "
                          f"Total {usd(c['total'])}. Ejecuta: {s['ejecutor']}.", style="List Bullet")
    doc.add_heading("Opciones", level=2)
    t = doc.add_table(rows=1, cols=5)
    t.style = "Light Grid Accent 1"
    for i, h in enumerate(["Opción", "Costo", "Pérdida evitada", "Valor neto", "Equidad"]):
        t.rows[0].cells[i].text = h
    for o in a.opciones:
        f = t.add_row().cells
        f[0].text = f"{o.letra} · {o.nombre}"
        f[1].text, f[2].text, f[3].text, f[4].text = usd(o.costo), usd(o.evitada), usd(o.neto), o.equidad
    doc.add_heading("Recomendación", level=2)
    doc.add_paragraph(f"{a.recomendada.letra} · {a.recomendada.nombre}: {a.recomendada.detalle}")
    doc.add_paragraph(a.por_que)
    if a.recomendada.letra == "C":
        doc.add_paragraph(f"Mandato de negociación: abrir en {usd(a.mandato['apertura'])}, objetivo "
                          f"{usd(a.mandato['objetivo'])}, techo {usd(a.mandato['techo'])}.")
    for n in a.notas:
        doc.add_paragraph(n.replace("**", ""), style="List Bullet")
    pie = doc.add_paragraph("Generado por Chasqui. Datos de demostración: empresa, comunidades y peticiones ficticias.")
    pie.runs[0].font.size = Pt(8)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def carta_docx(p: dict, a: Analisis, firmante: str, empresa: str) -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_paragraph(f"{pd.Timestamp.now():%d de %B de %Y}".lower())
    doc.add_paragraph(f"Señores\nJunta Directiva\n{p['comunidad']}\nPresente.-")
    doc.add_paragraph(f"Asunto: Respuesta a su petición «{p['titulo']}» (registro {p['codigo']})")
    o = a.recomendada
    cuerpo = (f"De nuestra consideración:\n\nAgradecemos la reunión sostenida con nuestro equipo de Relaciones "
              f"Comunitarias. Hemos evaluado su petición y {empresa} propone: {o.detalle} ")
    if o.letra == "B":
        cuerpo += ("La obra se ejecutará con un cronograma que acordaremos en asamblea, y su operación y mantenimiento "
                   "quedarán garantizados por cinco años.")
    if o.letra == "D":
        cuerpo += "Les proponemos instalar una mesa de trabajo en los próximos siete días para completar la información."
    doc.add_paragraph(cuerpo)
    doc.add_paragraph("Proponemos reunirnos en su local comunal para presentar el detalle y firmar el acta "
                      "correspondiente.\n\nAtentamente,")
    doc.add_paragraph(f"\n\n{firmante}\n{a.rol}\n{empresa}")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def plan_xlsx(plan: pd.DataFrame, nombre_mina: str) -> bytes:
    cols = {"comunidad": "Comunidad", "distrito": "Distrito", "pobreza_pct": "Pobreza distrital (%)",
            "origen": "Origen", "referencia": "Referencia", "solucion": "Solución", "cantidad": "Cantidad",
            "inversion": "Inversión (US$)", "equipamiento": "Equipamiento (US$)",
            "operacion_anual": "Operación anual (US$)", "total": "Total 5 años (US$)", "beneficiarios": "Beneficiarios",
            "costo_por_familia": "Costo por beneficiario (US$)", "riesgo_evitado": "Pérdida esperada evitada (US$)",
            "tramo": "Financiamiento", "motivo": "Motivo"}
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        plan[list(cols)].rename(columns=cols).to_excel(xw, index=False, sheet_name=nombre_mina[:30])
    return buf.getvalue()
