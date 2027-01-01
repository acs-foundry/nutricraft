"""Punto de entrada PyInstaller para la interfaz gráfica NutriCraft (evita importaciones relativas)."""

import os
import sys
from pathlib import Path


def _fix_windows_dll_paths() -> None:
    if os.name == "nt" and hasattr(os, "add_dll_directory") and getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        for cand in (base, base / "highspy", base / "highspy.libs", base / "numpy.libs"):
            if cand.is_dir():
                os.add_dll_directory(str(cand))


_fix_windows_dll_paths()

from nutricraft.lanzador_app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
