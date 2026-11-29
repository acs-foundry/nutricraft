"""T45: recetario ampliado (data/recetas_ampliadas.json = base de la v1.0 sin cambios + recetas españolas propias) y
editor de recetas (`nutricraft-cli receta calcular`, comando MCP `recipe.calculate`)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from nutricraft import commands
from nutricraft import recetas as rc
from nutricraft.__main__ import main as cli
from nutricraft.sandbox import PathSandbox

RAIZ = Path(__file__).resolve().parents[1]
BASE = RAIZ / "data" / "recetas_base.json"
AMPL = RAIZ / "data" / "recetas_ampliadas.json"
SECCIONES = {"fruteria", "despensa", "pescaderia", "carniceria", "lacteos", "refrigerados", "congelados"}
KCAL_POR_ROL = {"principal": (200, 900), "primero": (60, 500), "postre": (60, 400), "desayuno": (150, 600),
                "guarnicion": (40, 400)}


@pytest.fixture(scope="module")
def ampliadas():
    return rc.cargar_recetas(AMPL)


def test_ampliadas_contiene_la_base_sin_cambios():
    base = json.loads(BASE.read_text(encoding="utf-8"))
    ampl = json.loads(AMPL.read_text(encoding="utf-8"))
    assert ampl[: len(base)] == base
    assert len(ampl) >= 100


def test_recetas_bien_formadas(ampliadas):
    crudas = json.loads(AMPL.read_text(encoding="utf-8"))
    ids = [r["id"] for r in crudas]
    assert len(ids) == len(set(ids))
    for r in crudas:
        assert r["categoria"] in rc.ROL_POR_CATEGORIA, r["id"]
        assert set(r["comidas"]) <= set(rc.COMIDAS_BIBLIOTECA) | {"media_manana"}, r["id"]
        for i in r["ingredientes"]:
            assert i["u"] in ("g", "ml", "ud") and i["q"] > 0 and i["s"] in SECCIONES, (r["id"], i)


def test_cobertura_completa_de_las_recetas(ampliadas):
    bajas = [(r.id, round(r.cobertura, 2), r.avisos) for r in ampliadas if r.cobertura < 0.95]
    assert not bajas, bajas


def test_energia_razonable_por_racion(ampliadas):
    fuera = [(r.id, r.rol, round(r.nutrientes["kcal"])) for r in ampliadas if r.rol in KCAL_POR_ROL
             and not KCAL_POR_ROL[r.rol][0] <= r.nutrientes["kcal"] <= KCAL_POR_ROL[r.rol][1]]
    assert not fuera, fuera


def test_alergenos_deducidos_de_los_ingredientes(ampliadas):
    por_id = {r.id: r for r in ampliadas}
    assert {"crustaceos", "moluscos"} <= por_id["es-paella-marisco"].alergenos
    assert "gluten" in por_id["es-fideua"].alergenos
    assert "sesamo" in por_id["es-hummus-crudites"].alergenos
    assert "leche" in por_id["es-cuajada-miel"].alergenos


def test_menu_de_hogar_con_el_recetario_ampliado(tmp_path):
    entrada = RAIZ / "docs" / "ejemplos" / "entrada_hogar_sintetico.json"
    sal = tmp_path / "menu.json"
    t0 = time.perf_counter()
    assert cli(["menu", "--entrada", str(entrada), "--salida", str(sal), "--recetas", str(AMPL)]) == 0
    assert time.perf_counter() - t0 < 90
    ent, out = json.loads(entrada.read_text(encoding="utf-8")), json.loads(sal.read_text(encoding="utf-8"))
    alergias = {m["id"]: set(m.get("alergias", [])) for m in ent["hogar"]["miembros"]}
    recs = {r.id: r for r in rc.cargar_recetas(AMPL)}
    usados = set()
    for c in out["menu"]:
        for p in c["platos"]:
            usados.add(p["receta"])
            for mid in p["raciones"]:
                assert not (recs[p["receta"]].alergenos & alergias[mid]), (p["receta"], mid)
    assert usados - {r["id"] for r in json.loads(BASE.read_text(encoding="utf-8"))}  # usa recetas nuevas


RECETA_PROPIA = {"id": "mi-receta", "nombre": "Garbanzos con hierbas raras", "categoria": "legumbre",
                 "comidas": ["comida"], "grupos": ["legumbre"], "alergenos": [],
                 "ingredientes": [{"n": "garbanzos", "q": 70, "u": "g", "s": "despensa"},
                                  {"n": "aceite de oliva", "q": 10, "u": "ml", "s": "despensa"},
                                  {"n": "hierba de los montes", "q": 20, "u": "g", "s": "fruteria"}]}


def test_comando_recipe_calculate():
    r = commands.dispatch("recipe.calculate", {"recetas": [RECETA_PROPIA]}, PathSandbox())
    x = r["recetas"][0]
    assert x["id"] == "mi-receta" and x["rol"] == "principal"
    assert x["sin_equivalencia"] == ["hierba de los montes"]
    assert 0.7 < x["cobertura"] < 1 and x["nutrientes"]["proteina"] > 10
    assert r["cobertura_minima"] == rc.cobertura_minima() and r["todas_validas"] is False


def test_cli_receta_calcular(tmp_path, capsys):
    f = tmp_path / "mis_recetas.json"
    f.write_text(json.dumps([RECETA_PROPIA]), encoding="utf-8")
    assert cli(["receta", "calcular", str(f)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["recetas"][0]["sin_equivalencia"] == ["hierba de los montes"]
    assert cli(["receta", "calcular", str(f), "--estricto"]) == 1  # cobertura < mínima


@pytest.mark.parametrize("nombre, alimento", [
    ("aguacate", "aguacate"),            # «agua.*» no debe cazar «aguacate» (fallo de la v1.0)
    ("agua", "nulo"), ("agua mineral", "nulo"),
    ("queso fresco", "queso_fresco"), ("quesos frescos", "queso_fresco"),  # «fresco» no se quita tras «queso»
    ("tomates frescos", "tomate"),
    ("atun en lata", "atun_lata"), ("atun", "atun"),  # el atún en lata no es fresco
    ("habas secas", "habas_secas"), ("habas", "habas_tiernas"),
    ("higado de ternera", "higado_ternera"), ("cardo", "cardo"), ("arandanos", "arandano"),
])
def test_equivalencias_corregidas(nombre, alimento):
    from nutricraft import equivalencias as eq
    assert eq.resolver(nombre, 100, "g", eq.cargar()).alimento == alimento
