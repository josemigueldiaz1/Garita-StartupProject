"""Pruebas del motor de Chasqui: catalogo, extraccion, riesgo, decision, plan, personal y flujo completo."""

import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from motor import catalogo as cat
from motor import decision, extraccion, flujo, negocio, personal, plan, reglas
from motor.config import load_config
from motor.riesgo import evaluar


# ------------------------------------------------------------------ catalogo
def test_catalogo_tiene_costos_y_tipos():
    t = cat.tabla()
    assert len(t) >= 30
    assert (t["total_usd"] >= 0).all()
    obras = t[t["tipo_inversion"] == "calculado"]
    assert len(obras) >= 10, "las obras deben tomar su costo del OECE"
    assert set(t["tipo_inversion"]) <= {"calculado", "fuente", "supuesto"}


def test_costo_escala_con_cantidad_y_anios():
    uno = cat.costo("EDU-BECA-TEC", 1)
    diez = cat.costo("EDU-BECA-TEC", 10)
    assert diez["total"] == pytest.approx(10 * uno["total"])
    sin_operacion = cat.costo("DEP-LOSA", 1, anios=0)
    assert sin_operacion["total"] == pytest.approx(sin_operacion["inversion"] + sin_operacion["equipamiento"])


def test_ciudad_es_la_suma_de_sus_partes():
    c = cat.costo("INF-CIUDAD", 1)
    assert c["total"] == pytest.approx(sum(p["total"] for p in c["partes"]))
    assert c["total"] > cat.costo("SAL-POSTA", 1)["total"]


# ------------------------------------------------------------------ extraccion por reglas
def test_numeros_en_palabras():
    t = reglas.palabras_a_numeros("piden siete millones y medio de soles para doscientos sesenta familias")
    assert "7.5 millones" in t and "260 familias" in t


def test_fonetica_reconoce_nombres_mal_transcritos(base):
    com, puntaje = reglas.identificar_comunidad("le saluda el presidente de la comunidad Yacta Sumaq", base.comunidades())
    assert com == "YURAQ-04" and puntaje >= 90


def test_reglas_sobre_transcripciones_reales():
    """Las notas de voz del demo, transcritas por Whisper, se leen bien sin IA."""
    cfg = load_config()
    tr = json.loads((cfg.demo_dir / "transcripciones.json").read_text(encoding="utf-8"))
    from motor import db

    texto = next(v["texto"] for k, v in tr.items() if k.startswith("nota_hatun_ayllu"))
    e, com = reglas.extraer(texto, db.comunidades(), date(2026, 11, 21))
    assert com == "WAYRA-04"
    assert e.monto_pedido == pytest.approx(7_500_000) and e.moneda == "PEN"
    assert e.plazo_dias == 4 and e.medida == "Ultimátum con fecha"
    assert e.base == "Derecho territorial o servidumbre"
    ids = [p.solucion_id for p in e.pedidos]
    assert "TIE-SERVIDUMBRE" in ids and "DEP-COLISEO" in ids


def test_reglas_incumplimiento():
    from motor import db

    e, com = reglas.extraer("Reclaman el incumplimiento del acuerdo de 2025: solo se contrataron 15 de 40. "
                            "Si en 6 días no hay respuesta harán un paro en la vía.", db.comunidades(), date.today())
    assert e.base == "Incumplimiento de un acuerdo previo"
    assert e.categoria == "Cumplimiento de acuerdos"
    assert e.medida == "Ultimátum con fecha" and e.plazo_dias == 6


# ------------------------------------------------------------------ extraccion con LLM (cliente simulado)
class _Respuesta:
    def __init__(self, contenido):
        self.choices = [SimpleNamespace(message=SimpleNamespace(content=contenido))]
        self.usage = SimpleNamespace(prompt_tokens=1200, completion_tokens=300, prompt_tokens_details=None)


def test_extraccion_con_llm_simulado(base, monkeypatch, tmp_path):
    """El camino de la IA: JSON valido -> PeticionExtraida, comunidad elegida de la lista, costo registrado."""
    from motor import llm

    monkeypatch.setenv("DEEPSEEK_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(llm.RegistroCostos, "total_usd", lambda self: 0.0)
    monkeypatch.setattr(llm.RegistroCostos, "_asegurar", lambda self: None)
    monkeypatch.setattr(llm.RegistroCostos, "registrar", lambda self, *a, **k: 0.0004)
    respuesta = {"comunidad": "Anexo Puka Rumi", "titulo": "Coliseo techado y becas técnicas", "resumen": "Piden.",
                 "categoria": "Deporte y recreacion",
                 "pedidos": [{"solucion_id": "DEP-COLISEO", "descripcion": "coliseo", "cantidad": 1},
                             {"solucion_id": "NO-EXISTE", "descripcion": "algo", "cantidad": 1}],
                 "monto_pedido": 3000000, "moneda": "PEN", "beneficiarios": 85, "plazo_dias": 10,
                 "medida": "Ultimátum con fecha", "tension": 3,
                 "base": "Expectativa de beneficios o desarrollo", "actores_externos": ["Alcaldía"],
                 "citas": ["la empresa le dio un coliseo a otra comunidad"], "faltantes": [], "confianza": "alta"}
    llamadas = []

    def crear(**kw):
        llamadas.append(kw)
        return _Respuesta(json.dumps(respuesta, ensure_ascii=False))

    falso = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=crear)))
    monkeypatch.setattr(llm.ClienteLLM, "_api", lambda self: falso)
    coms = base.comunidades()
    e, com, meta = extraccion.extraer("texto de la nota", coms[coms["mina"] == "WAYRA"], "Unidad Wayra")
    assert meta["extractor"].startswith("IA (DeepSeek)")
    assert com == "WAYRA-03"
    assert [p.solucion_id for p in e.pedidos] == ["DEP-COLISEO"], "los IDs inventados se descartan"
    assert llamadas[0]["response_format"] == {"type": "json_object"}


def test_python_corrige_fechas_y_amenazas_de_la_ia(base):
    """Los dos errores que tuvo DeepSeek en la evaluacion: 'fin de mes' como 40 dias y un plazo leido como ultimatum."""
    from motor.esquemas import PeticionExtraida

    coms = base.comunidades()
    ia = PeticionExtraida(titulo="Revestir canal", resumen="r", categoria="Agua y saneamiento", plazo_dias=40,
                          medida="Ultimátum con fecha")
    ajustes = extraccion.reconciliar(ia, "Los regantes piden revestir el canal. Plazo: fin de mes.", coms,
                                     date(2026, 11, 21))
    assert ia.plazo_dias == 9 and ia.medida == "Ninguna"
    assert len(ajustes) == 2
    con_amenaza = PeticionExtraida(titulo="t", resumen="r", categoria="Otro", plazo_dias=None,
                                   medida="Ultimátum con fecha")
    extraccion.reconciliar(con_amenaza, "Si no responden, se movilizarán hasta la mina.", coms, date(2026, 11, 21))
    assert con_amenaza.medida == "Anuncio verbal", "una amenaza sin plazo no es un ultimátum, pero no se borra"


def test_relacionista_detectado_aunque_whisper_lo_escriba_mal(base):
    nombres = base.relacionistas()
    assert reglas.identificar_relacionista("Buenos días, habla Arwen Kawa, relacionista del sector", nombres) == \
        "Edwin Ccahua"
    assert reglas.identificar_relacionista("Hola, soy Doris Rebasa, del sector Parcoy", nombres) == "Doris Rebaza"
    assert reglas.identificar_relacionista("Buenas tardes, ingeniera Norma, le saluda el presidente", nombres) is None


def test_llm_json_invalido_cae_a_reglas(base, monkeypatch):
    from motor import llm

    monkeypatch.setenv("DEEPSEEK_API_KEY", "clave-de-prueba")
    monkeypatch.setattr(llm.RegistroCostos, "total_usd", lambda self: 0.0)
    monkeypatch.setattr(llm.RegistroCostos, "registrar", lambda self, *a, **k: 0.0)
    falso = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kw: _Respuesta("{esto no es json"))))
    monkeypatch.setattr(llm.ClienteLLM, "_api", lambda self: falso)
    e, com, meta = extraccion.extraer("La C.C. Hatun Ayllu pide un coliseo techado.", base.comunidades(), "Wayra")
    assert meta["extractor"] == "reglas" and "IA no respondió" in meta["aviso"]
    assert com == "WAYRA-04"


# ------------------------------------------------------------------ riesgo y decision
def test_riesgo_sube_con_la_amenaza():
    com = {"paros_24m": 1, "fraccion_operacion": 0.9, "conflictos_departamento": 12}
    ahora = __import__("datetime").datetime(2026, 11, 21, 12)
    calma = evaluar({"medida": "Ninguna", "tension": 1, "base": "Expectativa de beneficios o desarrollo",
                     "externos": 0, "plazo": None, "registrado": ahora}, com, 1e6, ahora)
    tenso = evaluar({"medida": "Ultimátum con fecha", "tension": 5, "base": "Derecho territorial o servidumbre",
                     "externos": 2, "plazo": (ahora + timedelta(days=3)).date(), "registrado": ahora}, com, 1e6, ahora)
    assert tenso.irp > calma.irp + 30
    assert tenso.costo_demora_dia > calma.costo_demora_dia


def test_recomendacion_no_premia_amenazas(base):
    """Con el mismo pedido sobrevalorado, la amenaza cambia el plazo, no el monto a ofrecer."""
    p = base.peticion(base.peticiones("WHERE comunidad_id = 'WAYRA-04' AND decidido IS NULL").iloc[0]["codigo"])
    amenaza = decision.analizar(p)
    calma = decision.analizar({**p, "medida": "Ninguna", "tension": 1, "externos": 0, "plazo": None})
    assert amenaza.riesgo.irp > calma.riesgo.irp
    assert amenaza.sla_h < calma.sla_h
    assert calma.recomendada.costo <= p["monto_pedido_usd"]
    assert amenaza.recomendada.costo < p["monto_pedido_usd"], "no se acepta un pedido 3 veces el costo real"


def test_incumplimiento_se_cumple(base):
    p = base.peticion(base.peticiones("WHERE comunidad_id = 'QORI-01' AND decidido IS NULL").iloc[0]["codigo"])
    a = decision.analizar(p)
    assert a.recomendada.letra in ("A", "B")
    assert "firmó" in a.por_que


def test_lo_pequeno_se_decide_en_terreno(base):
    p = base.peticion(base.peticiones("WHERE comunidad_id = 'QORI-06' AND decidido IS NULL").iloc[0]["codigo"])
    a = decision.analizar(p)
    assert a.en_terreno and a.nivel == 0


# ------------------------------------------------------------------ flujo completo
def test_flujo_registro_y_decision(base):
    b = flujo.borrador_desde_texto(
        "En asamblea, el Anexo Qori Wayqo pidió un punto de wifi para el colegio. Estiman S/ 90 mil. Sin plazo.",
        "YURAQ", "Asamblea comunal", "Teófilo Ramírez", usar_ia=False)
    assert b["comunidad_id"] == "YURAQ-03"
    p = flujo.a_peticion(b)
    a = flujo.registrar(p)
    assert base.peticion(p["codigo"])["estado"] == "Pendiente de decisión"
    ev = base.eventos(p["codigo"])
    assert {"Registro en terreno", "Procesamiento automático", "Ficha enviada"} <= set(ev["accion"])
    flujo.decidir(p["codigo"], a.recomendada.letra, a.rol, a.recomendada.costo)
    assert base.peticion(p["codigo"])["estado"] == "Decidida"


# ------------------------------------------------------------------ plan, personal y negocio
def test_plan_por_mina(base):
    for m in base.minas():
        pl = plan.plan_mina(m["id"])
        assert not pl.empty
        assert set(pl["origen"]) <= {"Compromiso vencido", "Petición abierta", "Brecha (línea base)"}
        assert pl["comunidad_id"].isin(base.comunidades()["id"]).all()
        assert (pl["total"] >= 0).all()


def test_personal_recomienda_donde_hay_saturacion(base):
    ps = personal.por_sector()
    assert (ps["recomendados"] >= ps["relacionistas"]).all()
    saturados = ps[ps["utilizacion"] > load_config().personal["utilizacion_objetivo"]]
    assert (saturados["faltan"] > 0).all()
    assert (ps["recomendados_sin_chasqui"] >= ps["recomendados"]).all(), "el audio libera horas de terreno"


def test_erlang_c_basico():
    assert personal.erlang_c(1, 0.5) == pytest.approx(0.5)
    assert personal.erlang_c(2, 0.5) < personal.erlang_c(1, 0.5)


def test_caso_de_negocio_responder_rapido_evita_dias(base):
    lento = negocio.caso(dias_chasqui=20)
    rapido = negocio.caso(dias_chasqui=1)
    assert rapido["dias_evitados"] > lento["dias_evitados"] >= 0
    assert rapido["ahorro_usd"] > 0
