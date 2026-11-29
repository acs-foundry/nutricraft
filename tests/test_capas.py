"""T36: composición por capas con procedencia por nutriente (ADR-0008).

Con la prioridad por defecto (USDA FDC sobre la semilla) todo debe quedar exactamente como en la v1.0; las capas
extra (CIQUAL, tablas locales no redistribuibles) solo actúan si la prioridad las nombra.
"""
from __future__ import annotations

import io
import shutil
from pathlib import Path

import pandas as pd
import pytest

from nutricraft import composicion as c
from nutricraft import exportar
from nutricraft import generador as g
from nutricraft import objetivos as o

DATA = Path(c.DATA_DIR)


@pytest.fixture
def datos(tmp_path, monkeypatch) -> Path:
    """Copia mínima de data/ (catálogo + FDC) en una carpeta temporal y sin tablas de usuario."""
    for f in ("alimentos.csv", "composicion_fdc.csv"):
        shutil.copy(DATA / f, tmp_path / f)
    monkeypatch.setenv("NUTRICRAFT_TABLAS", str(tmp_path / "sin_tablas_usuario"))
    return tmp_path


def _capa(d: Path, nombre: str, filas: list[dict], cita: str | None = None) -> None:
    (d / "capas").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(filas).to_csv(d / "capas" / f"{nombre}.csv", index=False)
    if cita:
        (d / "capas" / f"{nombre}.toml").write_text(f'cita = "{cita}"\nlicencia = "Licence Ouverte 2.0"\n')


def _prioridad(d: Path, texto: str) -> None:
    (d / "fuentes.toml").write_text(texto)


def test_por_defecto_igual_que_v1_y_con_procedencia(datos):
    comp = c.cargar(datos)
    assert comp.fuente in ("fdc", "mixta")
    t = comp.tabla
    fdc = pd.read_csv(datos / "composicion_fdc.csv").set_index("id")
    for n in c.NUTRIENTES:
        col = t[f"fuente_{n}"]
        assert set(col) <= {"fdc", "semilla", "estimado"}
        # lo que trae FDC viene de FDC
        con_fdc = [i for i in t.index if i in fdc.index and pd.notna(fdc.at[i, n])] if n in fdc.columns else []
        assert (col.loc[con_fdc] == "fdc").all()
    # aminoácidos estimados por patrón = «estimado», coherente con las banderas de la v1.0
    for a in c.AMINOACIDOS:
        assert ((t[f"fuente_{a}"] == "estimado") == t[f"{a}_estimado"]).all()


def test_capas_extra_no_actuan_si_la_prioridad_no_las_nombra(datos):
    base = c.cargar(datos).tabla
    _capa(datos, "ciqual", [{"id": "leche_entera", "kcal": 64.0, "sodio": 40.0}])
    t = c.cargar(datos).tabla
    pd.testing.assert_frame_equal(t[c.NUTRIENTES], base[c.NUTRIENTES])


def test_prioridad_por_grupo_y_procedencia(datos):
    _capa(datos, "ciqual", [{"id": "leche_entera", "kcal": 64.0, "proteina": 3.2, "sodio": 40.0, "potasio": None,
                             "leu": 999.0}], cita="ANSES-CIQUAL 2020")
    _prioridad(datos, '[prioridad]\nmacros = ["ciqual", "fdc", "semilla"]\n'
                      'minerales = ["ciqual", "fdc", "semilla"]\naminoacidos = ["fdc", "semilla"]\n')
    comp = c.cargar(datos)
    v1 = pd.read_csv(datos / "composicion_fdc.csv").set_index("id").loc["leche_entera"]
    r = comp.tabla.loc["leche_entera"]
    assert (r["kcal"], r["fuente_kcal"]) == (64.0, "ciqual")
    assert (r["sodio"], r["fuente_sodio"]) == (40.0, "ciqual")
    # hueco en la capa: cae a la siguiente
    assert (r["potasio"], r["fuente_potasio"]) == (v1["potasio"], "fdc")
    # los aminoácidos no miran CIQUAL aunque traiga columna
    assert (r["leu"], r["fuente_leu"]) == (v1["leu"], "fdc")
    # el resto del catálogo, intacto
    assert comp.tabla.loc["garbanzos_cocidos" if "garbanzos_cocidos" in comp.tabla.index
                          else comp.tabla.index[-1], "fuente_kcal"] in ("fdc", "semilla")
    assert comp.citas["ciqual"].startswith("ANSES-CIQUAL 2020")
    assert "ciqual" in comp.fuente


def test_prioridad_por_nutriente_manda_sobre_grupo_y_comodin(datos):
    _capa(datos, "ciqual", [{"id": "leche_entera", "kcal": 64.0, "sodio": 40.0}])
    _prioridad(datos, '[prioridad]\n"*" = ["ciqual", "fdc", "semilla"]\nminerales = ["fdc", "semilla"]\n'
                      'sodio = ["ciqual", "fdc", "semilla"]\n')
    r = c.cargar(datos).tabla.loc["leche_entera"]
    assert r["fuente_kcal"] == "ciqual" and r["fuente_sodio"] == "ciqual"
    assert r["fuente_calcio"] == "fdc"


def test_tablas_de_usuario_fuera_del_repo(datos, tmp_path, monkeypatch):
    usuario = tmp_path / "usuario"
    _capa(usuario, "bedca", [{"id": "leche_entera", "kcal": 65.0}])
    (usuario / "capas" / "bedca.csv").rename(usuario / "bedca.csv")
    (usuario / "fuentes.toml").write_text('[prioridad]\nmacros = ["bedca", "fdc", "semilla"]\n')
    monkeypatch.setenv("NUTRICRAFT_TABLAS", str(usuario))
    r = c.cargar(datos).tabla.loc["leche_entera"]
    assert (r["kcal"], r["fuente_kcal"]) == (65.0, "bedca")


def test_parametro_prioridad_manda_sobre_ficheros(datos):
    _capa(datos, "ciqual", [{"id": "leche_entera", "kcal": 64.0}])
    _prioridad(datos, '[prioridad]\nmacros = ["ciqual", "fdc", "semilla"]\n')
    r = c.cargar(datos, prioridad={"*": ["fdc", "semilla"]}).tabla.loc["leche_entera"]
    assert r["fuente_kcal"] == "fdc"


@pytest.mark.parametrize("filas, prioridad, error", [
    ([{"id": "leche_entera", "kcal": 64.0}], {"*": ["inexistente", "fdc", "semilla"]}, "capa desconocida"),
    ([{"id": "leche_entera", "kcal": 64.0}, {"id": "leche_entera", "kcal": 60.0}],
     {"*": ["ciqual", "fdc", "semilla"]}, "duplicad"),
    ([{"id": "leche_entera", "kcal": -1.0}], {"*": ["ciqual", "fdc", "semilla"]}, "negativ"),
    ([{"id": "leche_entera", "kcal": 64.0}], {"vitaminas": ["ciqual"]}, "grupo o nutriente desconocido"),
])
def test_errores_de_configuracion(datos, filas, prioridad, error):
    _capa(datos, "ciqual", filas)
    with pytest.raises(ValueError, match=error):
        c.cargar(datos, prioridad=prioridad)


def test_ids_de_capa_fuera_del_catalogo_se_avisan(datos):
    _capa(datos, "ciqual", [{"id": "leche_entera", "kcal": 64.0}, {"id": "no_existe", "kcal": 1.0}])
    comp = c.cargar(datos, prioridad={"*": ["ciqual", "fdc", "semilla"]})
    assert any("no_existe" in a for a in comp.avisos)


def test_menu_y_excel_llevan_procedencia(datos):
    _capa(datos, "ciqual", [{"id": "leche_entera", "kcal": 64.0, "sodio": 40.0}], cita="ANSES-CIQUAL 2020")
    comp = c.cargar(datos, prioridad={"macros": ["ciqual", "fdc", "semilla"],
                                      "minerales": ["ciqual", "fdc", "semilla"], "aminoacidos": ["fdc", "semilla"]})
    p = o.Persona(sexo="M", edad=40, peso=65, talla=165, codigo="P001")
    obj = o.calcular_objetivos(p, o.PERFILES["uax_mediterranea"])
    menu = g.generar(comp, obj, dias=1, semilla=0, tiempo_max=20)
    cuota = c.cuota_fuentes(comp, menu.items)
    assert set(cuota.columns) >= {"nutriente", "fuente", "fraccion"}
    for n, grp in cuota.groupby("nutriente"):
        assert grp["fraccion"].sum() == pytest.approx(1.0)
    xl = pd.read_excel(io.BytesIO(exportar.a_excel(menu, p)), sheet_name=None)
    assert {"Procedencia", "Fuentes"} <= set(xl)
    assert set(xl["Procedencia"]["nombre"]) == set(menu.items["nombre"])
    assert "ANSES-CIQUAL 2020" in xl["Fuentes"].to_string() or "leche_entera" not in set(menu.items["id"])
