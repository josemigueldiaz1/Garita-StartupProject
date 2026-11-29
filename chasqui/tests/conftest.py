"""Cada prueba usa su propia base SQLite temporal (y por lo tanto la empresa de demostracion)."""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


@pytest.fixture(autouse=True)
def _aislar(tmp_path, monkeypatch):
    """Ninguna prueba ve la base ni la empresa propia de quien las corre."""
    from motor import db

    monkeypatch.setattr(db, "ruta_db", lambda: tmp_path / "chasqui_test.db")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)


@pytest.fixture()
def base(_aislar):
    """Base temporal sembrada con los datos del demo."""
    from motor import db

    db.iniciar()
    return db
