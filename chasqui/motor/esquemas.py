"""
Lo que el LLM debe devolver al leer una nota de campo (sesion 08: salidas estructuradas).

Un esquema Pydantic estricto: si el JSON del modelo no calza, se le devuelve el error
una vez (ver llm.py). Los campos con opciones cerradas (medida, base del reclamo) usan
Literal para que el modelo no invente categorias que el motor de riesgo no conoce.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Medida = Literal["Ninguna", "Anuncio verbal", "Ultimátum con fecha", "Medida en curso"]
Base = Literal["Incumplimiento de un acuerdo previo", "Derecho territorial o servidumbre",
               "Impacto ambiental percibido", "Impacto social (empleo, tránsito, polvo)",
               "Expectativa de beneficios o desarrollo"]
Categoria = Literal["Educacion", "Salud", "Agua y saneamiento", "Infraestructura y vivienda",
                    "Deporte y recreacion", "Conectividad", "Empleo y desarrollo economico",
                    "Medio ambiente", "Tierras y compensacion", "Cumplimiento de acuerdos", "Otro"]


# ===== HERRAMIENTA 08 · LLMs con salidas estructuradas =====
# --- 08.1 Esquema: cada cosa que pide la comunidad, ligada al catalogo
class Pedido(BaseModel):
    solucion_id: str | None = Field(None, description="ID del catálogo que mejor corresponde, o null si ninguno")
    descripcion: str = Field(..., description="Lo que piden, en pocas palabras")
    cantidad: float | None = Field(None, description="Cantidad en la unidad del catálogo (becarios, familias, km...)")


# --- 08.2 Esquema: la peticion completa
class PeticionExtraida(BaseModel):
    comunidad: str | None = Field(None, description="Nombre de la comunidad tal como aparece en la lista dada")
    titulo: str = Field(..., max_length=120, description="Qué piden, en una frase corta sin montos")
    resumen: str = Field(..., description="Dos o tres oraciones simples para el gerente")
    categoria: Categoria
    pedidos: list[Pedido] = Field(default_factory=list)
    monto_pedido: float | None = Field(None, description="Monto total que menciona la comunidad")
    moneda: Literal["PEN", "USD"] | None = None
    beneficiarios: int | None = None
    plazo_dias: int | None = Field(None, description="Días desde hoy hasta el plazo que dio la comunidad")
    medida: Medida = "Ninguna"
    tension: int = Field(2, ge=1, le=5)
    base: Base = "Expectativa de beneficios o desarrollo"
    actores_externos: list[str] = Field(default_factory=list)
    citas: list[str] = Field(default_factory=list, description="Frases textuales de la comunidad, máximo 3")
    faltantes: list[str] = Field(default_factory=list, description="Datos que faltan para decidir")
    confianza: Literal["alta", "media", "baja"] = "media"

    @field_validator("citas")
    @classmethod
    def _max_citas(cls, v: list[str]) -> list[str]:
        return [c.strip(' "“”') for c in v if c and c.strip()][:3]

    @field_validator("pedidos")
    @classmethod
    def _max_pedidos(cls, v: list[Pedido]) -> list[Pedido]:
        return v[:5]
