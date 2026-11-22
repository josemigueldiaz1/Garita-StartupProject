"""Utilidades de texto y formato compartidas por el pipeline, el motor y la app."""

from __future__ import annotations

import math
import re
import unicodedata


def normalizar(s) -> str:
    """Minusculas, sin tildes ni signos raros: para comparar texto escrito de mil formas."""
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.lower()).strip()


def usd(x, corto: bool = True) -> str:
    """US$ 1.2 M, US$ 350 mil o US$ 9,500."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    x = float(x)
    signo = "-" if x < 0 else ""
    a = abs(x)
    if corto and a >= 1e6:
        return f"{signo}US$ {a / 1e6:,.1f} M"
    if corto and a >= 1e4:
        return f"{signo}US$ {a / 1e3:,.0f} mil"
    return f"{signo}US$ {a:,.0f}"


def pen(x, corto: bool = True) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "—"
    x = float(x)
    if corto and abs(x) >= 1e6:
        return f"S/ {x / 1e6:,.1f} M"
    if corto and abs(x) >= 1e4:
        return f"S/ {x / 1e3:,.0f} mil"
    return f"S/ {x:,.0f}"


def horas_txt(h: float) -> str:
    """3 h, 45 min, 2.5 días."""
    if h is None or (isinstance(h, float) and math.isnan(h)):
        return "—"
    if abs(h) < 1:
        return f"{max(1, round(h * 60))} min"
    if abs(h) < 48:
        return f"{h:.0f} h" if abs(h) >= 10 else f"{h:.1f} h".replace(".0 h", " h")
    return f"{h / 24:.1f} días".replace(".0 días", " días")


def redondear(x: float) -> float:
    """Redondeo amable para negociar: 1,234,567 -> 1,230,000; 48,712 -> 49,000."""
    if not x:
        return 0.0
    a = abs(x)
    paso = 10_000 if a >= 1e6 else 1_000 if a >= 1e5 else 500 if a >= 1e4 else 100
    return float(round(x / paso) * paso)
