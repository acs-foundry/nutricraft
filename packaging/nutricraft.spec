# -*- mode: python ; coding: utf-8 -*-
"""Especificación PyInstaller onedir para NutriCraft (T56): genera `NutriCraft` (GUI) y `nutricraft-cli`."""
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

RAIZ = Path(SPECPATH).resolve().parent

datas = [
    (str(RAIZ / "app.py"), "."),
    (str(RAIZ / "data"), "data"),
    (str(RAIZ / "config"), "config"),
    (str(RAIZ / "schema"), "schema"),
    (str(RAIZ / "assets"), "assets"),
    (str(RAIZ / ".streamlit"), ".streamlit"),
]
highs_datas, highs_binaries, highs_hidden = collect_all("highspy")
datas += collect_data_files("streamlit")
datas += copy_metadata("streamlit")
datas += highs_datas
datas += collect_data_files("pulp")

hiddenimports = (
    collect_submodules("nutricraft")
    + collect_submodules("streamlit")
    + highs_hidden
    + ["highspy", "pulp", "openpyxl", "jsonschema", "pandas"]
)

block_cipher = None

a_gui = Analysis(
    [str(RAIZ / "packaging" / "entry_app.py")],
    pathex=[str(RAIZ / "src")],
    binaries=highs_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest"],
    noarchive=False,
)
pyz_gui = PYZ(a_gui.pure, a_gui.zipped_data, cipher=block_cipher)
exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    [],
    exclude_binaries=True,
    name="NutriCraft",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

a_cli = Analysis(
    [str(RAIZ / "packaging" / "entry_cli.py")],
    pathex=[str(RAIZ / "src")],
    binaries=highs_binaries,
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest"],
    noarchive=False,
)
pyz_cli = PYZ(a_cli.pure, a_cli.zipped_data, cipher=block_cipher)
exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    [],
    exclude_binaries=True,
    name="nutricraft-cli",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe_gui,
    a_gui.binaries,
    a_gui.zipfiles,
    a_gui.datas,
    exe_cli,
    a_cli.binaries,
    a_cli.zipfiles,
    a_cli.datas,
    strip=False,
    upx=False,
    name="NutriCraft",
)
