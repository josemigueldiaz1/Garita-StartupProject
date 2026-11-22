"""Cada prueba usa su propia base SQLite temporal, sembrada con los datos del demo."""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


@pytest.fixture()
def base(tmp_path, monkeypatch):
    from motor import db

    monkeypatch.setattr(db, "ruta_db", lambda: tmp_path / "chasqui_test.db")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    db.iniciar()
    return db
