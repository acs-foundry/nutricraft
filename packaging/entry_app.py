"""Punto de entrada PyInstaller para la interfaz gráfica NutriCraft (evita importaciones relativas)."""

from nutricraft.lanzador_app import main

if __name__ == "__main__":
    raise SystemExit(main())
