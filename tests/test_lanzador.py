"""Tests del lanzador congelable (T56 / PyInstaller) y ausencia de escrituras en el paquete."""
from __future__ import annotations

import socket
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from nutricraft import lanzador_app as lanzador
from nutricraft import objetivos as _objetivos  # noqa: F401
from nutricraft.composicion import DATA_DIR
from nutricraft.estilo import ASSETS
from nutricraft.hogares import directorio as hogares_dir
from nutricraft.perfiles import DIR_PERFILES


def test_raiz_paquete_normal_y_congelado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    esperado = Path(__file__).resolve().parents[1]
    assert lanzador.raiz_paquete() == esperado
    assert DATA_DIR == esperado / "data"
    assert ASSETS == esperado / "assets"
    assert DIR_PERFILES == esperado / "config" / "perfiles"

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert lanzador.raiz_paquete() == tmp_path
    assert lanzador.ruta_app() == tmp_path / "app.py"


def test_puerto_libre_usa_preferido_o_alternativo() -> None:
    p = lanzador.puerto_libre(preferido=0)
    assert isinstance(p, int) and p > 0

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        ocupado = sock.getsockname()[1]
        alternativo = lanzador.puerto_libre(preferido=ocupado)
        assert alternativo != ocupado
        assert alternativo > 0


def test_opciones_streamlit_desactiva_telemetria_y_fija_localhost() -> None:
    opts = lanzador.opciones_streamlit(8512)
    assert opts["server.address"] == "127.0.0.1"
    assert opts["server.port"] == 8512
    assert opts["server.headless"] is True
    assert opts["browser.gatherUsageStats"] is False
    assert opts["global.developmentMode"] is False


def test_main_arranca_streamlit_en_el_mismo_proceso(tmp_path: Path) -> None:
    app_fake = tmp_path / "app.py"
    app_fake.write_text("# fake app\n", encoding="utf-8")
    llamada: dict[str, object] = {}

    def fake_run(main_script_path: str, is_hello: bool, args: list[str], flag_options: dict) -> None:
        llamada["script"] = main_script_path
        llamada["is_hello"] = is_hello
        llamada["args"] = args
        llamada["flags"] = flag_options

    with (
        patch.object(lanzador, "ruta_app", return_value=app_fake),
        patch("streamlit.web.bootstrap.run", side_effect=fake_run),
        patch("webbrowser.open") as mock_browser,
    ):
        rc = lanzador.main(["--modo", "consulta", "--port", "8544", "--sin-navegador"])
    assert rc == 0
    assert llamada["script"] == str(app_fake)
    assert llamada["is_hello"] is False
    assert llamada["args"] == []
    flags = llamada["flags"]
    assert isinstance(flags, dict)
    assert flags["server.address"] == "127.0.0.1"
    assert flags["server.port"] == 8544
    assert flags["browser.gatherUsageStats"] is False
    mock_browser.assert_not_called()


def test_hogares_no_escribe_en_raiz_paquete(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NUTRICRAFT_HOGARES", str(tmp_path / "hogares_usuario"))
    d = hogares_dir()
    assert d.is_dir()
    assert not d.is_relative_to(lanzador.raiz_paquete())


def test_instaladores_spec_y_workflow_presentes() -> None:
    raiz = Path(__file__).resolve().parents[1]
    assert (raiz / "packaging" / "nutricraft.spec").is_file()
    assert (raiz / "packaging" / "nutricraft.iss").is_file()
    assert (raiz / "packaging" / "crear_dmg.sh").is_file()
    assert (raiz / ".github" / "workflows" / "instaladores.yml").is_file()
    assert (raiz / "docs" / "instalar.md").is_file()
