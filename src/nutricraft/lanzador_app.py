"""Lanzador congelable de escritorio para NutriCraft (T56 / PyInstaller).

Arranca Streamlit en el mismo proceso (sin `sys.executable -m`, compatible con ejecutables PyInstaller),
escuchando solo en `127.0.0.1` en un puerto libre (8501 si está libre), sin telemetría y abriendo el
navegador predeterminado salvo `--sin-navegador` / `--headless`.

El lanzador web de servicios systemd en Linux (`nutricraft.lanzador`, T30) no se modifica.
"""
from __future__ import annotations

import argparse
import os
import socket
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from . import entorno
from .rutas import raiz_paquete

__all__ = ["raiz_paquete", "ruta_app", "puerto_libre", "opciones_streamlit", "main"]


def ruta_app() -> Path:
    """Ruta a `app.py` (en `_MEIPASS` si está congelado o en la raíz del paquete si no lo está)."""
    return raiz_paquete() / "app.py"


def puerto_libre(preferido: int = 8501, host: str = "127.0.0.1") -> int:
    """Devuelve `preferido` si está libre; si no (o si es 0), elige un puerto efímero disponible."""
    if preferido > 0:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, preferido))
                return preferido
            except OSError:
                pass
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def opciones_streamlit(port: int, host: str = "127.0.0.1") -> dict[str, Any]:
    """Opciones de arranque de Streamlit sin telemetría ni aviso de correo y solo en local."""
    return {
        "server.address": host,
        "server.port": int(port),
        "server.headless": True,
        "browser.gatherUsageStats": False,
        "global.developmentMode": False,
    }


def _abrir_cuando_liste(url: str, timeout_s: float = 60.0) -> None:
    health = f"{url}/_stcore/health"
    limite = time.monotonic() + timeout_s
    while time.monotonic() < limite:
        try:
            with urllib.request.urlopen(health, timeout=1.0) as resp:  # noqa: S310
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.3)


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada del ejecutable de escritorio `NutriCraft`."""
    ap = argparse.ArgumentParser(prog="NutriCraft", description="NutriCraft Studio (lanzador local)")
    ap.add_argument("--modo", choices=("estudio", "consulta", "hogar"), default=entorno("MODO", "consulta"))
    ap.add_argument("--port", type=int, default=8501)
    ap.add_argument("--sin-navegador", "--no-browser", action="store_true", dest="sin_navegador")
    ap.add_argument("--headless", action="store_true", dest="sin_navegador")
    a = ap.parse_args(argv)

    os.environ["NUTRICRAFT_MODO"] = a.modo
    host = "127.0.0.1"
    port = puerto_libre(preferido=a.port, host=host)
    url = f"http://{host}:{port}"

    if not a.sin_navegador:
        threading.Thread(target=_abrir_cuando_liste, args=(url,), daemon=True).start()

    from streamlit.web import bootstrap

    app_path = str(ruta_app())
    opts = opciones_streamlit(port=port, host=host)
    os.environ["STREAMLIT_SERVER_ADDRESS"] = host
    os.environ["STREAMLIT_SERVER_PORT"] = str(port)
    os.environ["STREAMLIT_SERVER_HEADLESS"] = "true"
    os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    os.environ["STREAMLIT_GLOBAL_DEVELOPMENT_MODE"] = "false"
    if hasattr(bootstrap, "load_config_options"):
        bootstrap.load_config_options(opts)
    bootstrap.run(app_path, False, [], opts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
