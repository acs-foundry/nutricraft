"""T49: NutriUAX pasa a llamarse NutriCraft (v1.1). Lo de la v1.0 sigue funcionando con aviso."""
from __future__ import annotations

import warnings

import pytest


def test_import_antiguo_devuelve_los_mismos_modulos():
    import nutricraft.composicion as nuevo

    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        import nutriuax
        import nutriuax.composicion as antiguo
    assert antiguo is nuevo and nutriuax.__version__ == "1.1.0"
    assert any(issubclass(a.category, DeprecationWarning) for a in avisos)


def test_variables_de_entorno_antiguas(monkeypatch):
    from nutricraft import entorno

    monkeypatch.delenv("NUTRICRAFT_TABLAS", raising=False)
    monkeypatch.setenv("NUTRIUAX_TABLAS", "/tmp/antiguo")
    assert entorno("TABLAS") == "/tmp/antiguo"
    monkeypatch.setenv("NUTRICRAFT_TABLAS", "/tmp/nuevo")
    assert entorno("TABLAS") == "/tmp/nuevo"


def test_hogares_guardados_en_la_carpeta_antigua(monkeypatch, tmp_path):
    from nutricraft import hogares

    monkeypatch.delenv("NUTRICRAFT_HOGARES", raising=False)
    monkeypatch.delenv("NUTRIUAX_HOGARES", raising=False)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    antigua = tmp_path / ".config" / "nutriuax" / "hogares"
    antigua.mkdir(parents=True)
    assert hogares.directorio() == antigua
    (tmp_path / ".config" / "nutricraft" / "hogares").mkdir(parents=True)
    assert hogares.directorio() == tmp_path / ".config" / "nutricraft" / "hogares"


def test_scripts_nuevos_y_antiguos():
    tomllib = pytest.importorskip("tomllib")
    from pathlib import Path

    scripts = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts["nutricraft-cli"] == scripts["nutriuax-cli"] == "nutricraft.cli:main"
    assert scripts["nutricraft"] == scripts["nutriuax"] == "nutricraft.cli:launch_gui"
