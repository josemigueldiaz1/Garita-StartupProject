"""El contrato del servidor MCP, con un cliente en memoria (como en el proyecto de la sesion 04)."""

import asyncio
import json

import pytest

fastmcp = pytest.importorskip("fastmcp")
from fastmcp import Client  # noqa: E402
from fastmcp.exceptions import ToolError  # noqa: E402


def _llamar(nombre, **args):
    from mcp_chasqui.server import mcp

    async def run():
        async with Client(mcp) as c:
            r = await c.call_tool(nombre, args)
            return r.data if r.data is not None else json.loads(r.content[0].text)

    return asyncio.run(run())


def test_lista_de_herramientas(base):
    from mcp_chasqui.server import mcp

    async def run():
        async with Client(mcp) as c:
            return {t.name for t in await c.list_tools()}

    nombres = asyncio.run(run())
    assert {"peticiones_abiertas", "ficha_peticion", "catalogo_soluciones", "costo_solucion", "plan_mina",
            "personal_terreno", "caso_negocio"} <= nombres


def test_peticiones_ordenadas_por_costo_de_esperar(base):
    filas = _llamar("peticiones_abiertas")
    assert len(filas) >= 10
    costos = [f["costo_esperar_un_dia_usd"] for f in filas]
    assert costos == sorted(costos, reverse=True)
    solo_qori = _llamar("peticiones_abiertas", mina="Qori")
    assert solo_qori and all(f["mina"] == "Unidad Qori" for f in solo_qori)


def test_ficha_y_costo(base):
    codigo = _llamar("peticiones_abiertas")[0]["codigo"]
    f = _llamar("ficha_peticion", codigo=codigo)
    assert f["recomendada"]["por_que"] and f["soluciones"]
    c = _llamar("costo_solucion", solucion_id="DEP-COLISEO", cantidad=2)
    assert c["total"] == pytest.approx(2 * _llamar("costo_solucion", solucion_id="DEP-COLISEO")["total"], rel=1e-6)


def test_errores_claros(base):
    with pytest.raises(ToolError):
        _llamar("ficha_peticion", codigo="PET-00-999")
    with pytest.raises(ToolError):
        _llamar("costo_solucion", solucion_id="NADA")
    with pytest.raises(ToolError):
        _llamar("plan_mina", mina="Atlantis")
