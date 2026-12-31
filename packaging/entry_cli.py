"""Punto de entrada PyInstaller para nutricraft-cli (evita importaciones relativas)."""

from nutricraft.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
