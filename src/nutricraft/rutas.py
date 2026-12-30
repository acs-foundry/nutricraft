"""Resolución única de la raíz del paquete, compatible con ejecución normal y PyInstaller (`sys._MEIPASS`)."""
from __future__ import annotations

import sys
from pathlib import Path


def raiz_paquete() -> Path:
    """Devuelve la carpeta raíz de recursos de NutriCraft (`data/`, `config/`, `schema/`, `assets/`, `app.py`)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]
