"""NutriCraft (antes NutriUAX) · nutrición clínica, optimización de menús con control de aminoácidos ramificados y
renal, encuestas dietéticas, intercambios, fármaco-nutriente y CLI/MCP compatibles con Anything-Craft."""
from __future__ import annotations

import os

__version__ = "1.1.0"

__all__ = ["__version__", "entorno"]


def entorno(nombre: str, defecto: str | None = None) -> str | None:
    """Variable de entorno `NUTRICRAFT_<nombre>`; acepta también el nombre anterior `NUTRIUAX_<nombre>` (v1.0)."""
    return os.environ.get(f"NUTRICRAFT_{nombre}") or os.environ.get(f"NUTRIUAX_{nombre}") or defecto
