"""T37: catálogos con nombre. El base (v1.0, `data/alimentos.csv`) no cambia; el ampliado (`data/catalogos/ampliado.csv`)
lo contiene sin tocarlo y añade alimentos con su composición USDA FDC sacada de la base completa."""
from __future__ import annotations

import pandas as pd
import pytest

from nutricraft import base_fdc
from nutricraft import composicion as c
from nutricraft import generador as g
from nutricraft import objetivos as o


@pytest.fixture(scope="module")
def base():
    return c.cargar()


@pytest.fixture(scope="module")
def ampliado():
    return c.cargar(catalogo="ampliado")


def test_catalogos_disponibles():
    assert {"base", "ampliado"} <= set(c.catalogos())


def test_ampliado_contiene_al_base_sin_cambios(base, ampliado):
    assert set(base.tabla.index) < set(ampliado.tabla.index)
    cols = c.NUTRIENTES + [f"fuente_{n}" for n in c.NUTRIENTES] + ["grupo", "rol", "min_g", "max_g", "porcion_g"]
    pd.testing.assert_frame_equal(ampliado.tabla.loc[base.tabla.index, cols], base.tabla[cols], check_dtype=False)


def test_alimentos_nuevos_con_composicion_fdc(base, ampliado):
    nuevos = ampliado.tabla.index.difference(base.tabla.index)
    assert len(nuevos) >= 150
    t = ampliado.tabla.loc[nuevos]
    assert (t["fuente_kcal"] == "fdc").all() and (t["fuente_proteina"] == "fdc").all()
    full = base_fdc.cargar_completa().set_index("ndb")
    muestra = t.sample(20, random_state=1)
    for i, r in muestra.iterrows():
        assert r["kcal"] == pytest.approx(float(full.at[r["ndb"], "kcal"]))


# Datos oficiales que no cuadran con Atwater general, documentados en lugar de corregidos.
EXCEPCIONES_ATWATER = {
    "salvado_avena": "USDA SR 20033 da 246 kcal con factores específicos; CIQUAL (9640) da 361",
    "lima": "buena parte de los hidratos son ácidos orgánicos (cítrico), con menos energía (USDA 09159)",
    "alga_nori": "USDA 11446 usa factores específicos para algas (proteína y hidratos poco digestibles)",
    "espirulina": "USDA 11667 usa factores específicos para algas (proteína y hidratos poco digestibles)",
    "salvado_trigo": "USDA 20077 usa factores específicos para el salvado (fibra insoluble, 43 g)",
}


def test_catalogo_coherente(ampliado):
    t = ampliado.tabla
    assert not t[c.NUTRIENTES].isna().any().any(), t.index[t[c.NUTRIENTES].isna().any(axis=1)].tolist()
    assert not t.index.duplicated().any()
    assert ((t["min_g"] <= t["porcion_g"]) & (t["porcion_g"] <= t["max_g"])).all()
    assert set(t["rol"]) <= set(c.ROLES)
    # energía coherente con los macros (Atwater ±25 %, alimentos con ≥ 30 kcal; el alcohol y los polioles aparte)
    atw = 4 * t["proteina"] + 9 * t["grasa"] + 4 * (t["hc"] - t["fibra"]) + 2 * t["fibra"]
    rel = (t["kcal"] - atw).abs() / t["kcal"]
    fuera = [i for i in t.index[(t["kcal"] >= 30) & (rel >= 0.25)] if i not in EXCEPCIONES_ATWATER]
    assert not fuera, fuera


def test_catalogo_desconocido():
    with pytest.raises(ValueError, match="catálogo desconocido"):
        c.cargar(catalogo="no_existe")


def test_el_generador_resuelve_con_el_ampliado(ampliado):
    p = o.Persona(sexo="M", edad=40, peso=65, talla=165)
    obj = o.calcular_objetivos(p, o.PERFILES["uax_mediterranea"])
    menu = g.generar(ampliado, obj, dias=2, semilla=0, tiempo_max=25)
    assert menu.estado == "Optimal"
    assert len(menu.items) > 0


def test_mcp_y_cli_eligen_catalogo():
    from nutricraft import commands
    from nutricraft.sandbox import PathSandbox

    sb = PathSandbox()
    r = commands.dispatch("diet.generate", {"catalogo": "ampliado", "dias": 1, "tiempo_max": 15}, sb)
    assert r["catalogo"] == "ampliado" and r["estado_solver"] == "Optimal"
    assert commands.dispatch("diet.generate", {"dias": 1, "tiempo_max": 15}, sb)["catalogo"] == "base"
    with pytest.raises(ValueError, match="catálogo desconocido"):
        commands.dispatch("diet.generate", {"catalogo": "otro", "dias": 1}, sb)
    esquema = commands.COMMANDS["diet.generate"].input_schema
    assert set(esquema["properties"]["catalogo"]["enum"]) == set(c.catalogos())
