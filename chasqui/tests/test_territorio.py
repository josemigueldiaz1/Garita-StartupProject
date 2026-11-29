"""Mi empresa: cualquier minera del Peru se configura, se valida, se aplica y va y vuelve en Excel."""

import pandas as pd
import pytest

from motor import decision, territorio

EMPRESA = {
    "empresa": "Minera Cerro Azul S.A.A.",
    "aprobacion": {"tope_terreno_usd": 20000, "niveles": [
        {"rol": "Jefe de Relaciones Comunitarias", "max_usd": 25000},
        {"rol": "Gerente de Unidad", "max_usd": 250000},
        {"rol": "Vicepresidente de Asuntos Corporativos", "max_usd": 2000000},
        {"rol": "Directorio", "max_usd": None}]},
    "minas": [{
        "nombre": "Unidad Cerro Azul", "mineral": "Oro", "departamento": "cajamarca", "provincia": "hualgayoc",
        "centro_distrito": "hualgayoc", "oficina_distrito": "bambamarca", "costo_dia_usd": 2_400_000,
        "fondo_social_anual_usd": 4_000_000,
        "sectores": {"A": {"nombre": "Sector Norte", "relacionistas": ["Ana Quispe", "Luis Chávez"]}},
        "comunidades": [
            {"nombre": "C.C. Pampa Grande", "distrito": "HUALGAYOC", "familias": 320,
             "control": "Vía principal de acceso", "paros_24m": 2, "sector": "A", "acceso": "carretera"},
            {"nombre": "Caserío El Tingo", "distrito": "BAMBAMARCA", "familias": 140,
             "control": "fuente de agua de la operacion", "sector": "A", "lat": -6.68, "lon": -78.52},
            {"nombre": "C.C. Lagunas Altas", "provincia": "SAN MIGUEL", "distrito": "LLAPA", "familias": 210,
             "control": "Ruta de concentrado", "sector": "A", "acceso": "a pie"}]}]}


def test_referencia_tiene_todo_el_pais():
    ref = territorio.referencia()
    assert len(ref) > 1800 and ref["departamento"].nunique() == 25
    assert ref[["lat", "lon"]].notna().all().all()
    assert "APURÍMAC" in territorio.departamentos() and "ANTABAMBA" in territorio.provincias("apurimac")


def test_el_demo_se_construye_igual_que_el_versionado(tmp_path):
    territorio.construir(territorio.perfil_demo(), tmp_path)
    nuevo = pd.read_parquet(tmp_path / "comunidades.parquet")
    versionado = pd.read_parquet(territorio.load_config().processed_dir / "comunidades.parquet")
    assert list(nuevo["id"]) == list(versionado["id"])
    assert (nuevo[["lat", "lon", "pobreza_pct", "horas_viaje"]].values ==
            versionado[["lat", "lon", "pobreza_pct", "horas_viaje"]].values).all()


def test_completar_escribe_como_el_inei_y_pone_codigos():
    p = territorio.completar(EMPRESA)
    m = p["minas"][0]
    assert m["id"] == "CERRO" and m["departamento"] == "CAJAMARCA" and m["oficina_distrito"] == "BAMBAMARCA"
    assert [c["id"] for c in m["comunidades"]] == ["CERRO-01", "CERRO-02", "CERRO-03"]
    assert m["comunidades"][1]["control"] == "Fuente de agua de la operación"  # sin tildes ni mayusculas
    assert territorio.validar(p) == []


def test_validar_explica_el_error_y_sugiere():
    malo = territorio.completar(EMPRESA | {"minas": [EMPRESA["minas"][0] | {"centro_distrito": "Hualgayok"}]})
    errores = territorio.validar(malo)
    assert any("¿Quisiste decir HUALGAYOC" in e for e in errores)
    sin_tope = territorio.completar(EMPRESA | {"aprobacion": {"niveles": [{"rol": "Gerente", "max_usd": 100}]}})
    assert any("sin tope" in e for e in territorio.validar(sin_tope))


def test_excel_ida_y_vuelta():
    p = territorio.completar(EMPRESA)
    p2, avisos = territorio.de_excel(territorio.a_excel(p))
    assert avisos == []
    assert territorio.firma(p2) == territorio.firma(p)


def test_excel_invalido_no_rompe():
    perfil, avisos = territorio.de_excel(b"esto no es un excel")
    assert perfil is None and avisos


def test_aplicar_empresa_nueva_y_volver_al_demo(base):
    assert len(base.peticiones()) > 0
    res = territorio.aplicar(EMPRESA)
    assert res["vaciada"] and res["comunidades"] == 3
    assert base.empresa()["nombre"] == "Minera Cerro Azul S.A.A." and territorio.es_propia()
    assert [m["id"] for m in base.minas()] == ["CERRO"] and len(base.peticiones()) == 0
    coms = base.comunidades().set_index("id")
    assert coms.loc["CERRO-02", "lat"] == -6.68                     # coordenadas de la empresa
    assert coms.loc["CERRO-03", "provincia"] == "SAN MIGUEL"         # otra provincia del departamento
    assert coms["pobreza_pct"].notna().all()
    # Cuatro niveles de aprobacion: decide el que corresponde al monto
    assert decision.quien_decide(10_000) == (1, "Jefe de Relaciones Comunitarias")
    assert decision.quien_decide(900_000) == (3, "Vicepresidente de Asuntos Corporativos")
    assert decision.quien_decide(9_000_000) == (4, "Directorio")
    territorio.volver_al_demo()
    assert not territorio.es_propia() and len(base.peticiones()) > 0


def test_editar_el_demo_conserva_las_peticiones(base):
    n = len(base.peticiones())
    p = territorio.perfil_activo()
    p["minas"][0]["costo_dia_usd"] = 3_500_000
    res = territorio.aplicar(p)
    assert not res["vaciada"] and len(base.peticiones()) == n
    assert base.costo_dia("WAYRA") == 3_500_000


@pytest.mark.parametrize("nombre,esperado", [("Unidad Minera Santa Rosa", "ROSA"), ("Proyecto Tía María", "TIA"),
                                             ("", "UNIDAD")])
def test_codigo_de_unidad(nombre, esperado):
    assert territorio.nuevo_id(nombre, set()) == esperado
