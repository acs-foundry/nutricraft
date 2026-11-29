"""T46: documentos para el participante (menú semanal, lista de la compra, cambios equivalentes, pautas por fármaco)."""
from __future__ import annotations

import math

import pytest

from nutricraft import commands
from nutricraft import composicion as c
from nutricraft import generador as g
from nutricraft import objetivos as o
from nutricraft import participante as pt
from nutricraft.sandbox import PathSandbox


@pytest.fixture(scope="module")
def caso():
    comp = c.cargar()
    persona = o.Persona(codigo="P017", sexo="H", edad=62, peso=74, talla=171)
    obj = o.calcular_objetivos(persona, o.PERFILES["erc_nd"])
    menu = g.generar(comp, obj, dias=3, semilla=1, tiempo_max=15)
    return comp, persona, menu


@pytest.fixture(scope="module")
def doc(caso):
    comp, persona, menu = caso
    return pt.documento(menu, persona, comp, medicamentos=["ieca_ara2"], erc_doble_coccion=True)


def test_estructura_y_seudonimo(doc):
    assert doc["codigo"] == "P017"
    assert {"menu", "compra", "cambios", "farmacos", "consejos", "aviso"} <= set(doc)
    assert [d["dia"] for d in doc["menu"]] == ["Lunes", "Martes", "Miércoles"]


def test_menu_en_peso_de_plato_y_medidas_caseras(doc, caso):
    _, _, menu = caso
    lineas = [l for d in doc["menu"] for comida in d["comidas"] for l in comida["alimentos"]]
    assert len(lineas) == len(menu.items)
    assert all(l["gramos_plato"] > 0 for l in lineas)
    aceites = [l for l in lineas if "aceite" in l["nombre"].lower()]
    assert aceites and all("cucharada" in l["medida"] for l in aceites)


def test_lista_de_la_compra_en_crudo_por_seccion(doc, caso):
    comp, _, menu = caso
    from nutricraft import coccion
    e = coccion.enriquecer_menu_coccion(menu.items, comp, erc_doble_coccion=True)
    crudo = e.groupby("nombre")["gramos_crudo"].sum()
    items = {i["nombre_menu"]: i for s in doc["compra"] for i in s["alimentos"]}
    assert set(items) == set(crudo.index)
    for nombre, total in crudo.items():
        assert items[nombre]["gramos_compra"] >= total - 1e-6  # nunca se queda corto
        assert items[nombre]["gramos_compra"] - total < 50 + 1e-6
    assert {s["seccion"] for s in doc["compra"]} <= set(pt.SECCIONES.values())


def test_cambios_equivalentes_del_mismo_grupo(doc, caso):
    comp, _, _ = caso
    from nutricraft import intercambios as ic
    assert doc["cambios"]
    for cambio in doc["cambios"]:
        grupo = cambio["grupo"]
        assert cambio["opciones"] and len(cambio["opciones"]) <= 5
        for op in cambio["opciones"]:
            assert op["id"] != cambio["id"]
            assert ic.gramos_por_intercambio(op["id"], comp)[0] == grupo


def test_pautas_por_farmaco_en_lenguaje_llano(doc):
    assert doc["farmacos"] and doc["farmacos"][0]["que_hacer"]
    assert "consejos" in doc and any("remojo" in t or "doble cocción" in t for t in doc["consejos"])


def test_markdown_y_html(doc):
    md = pt.a_markdown(doc)
    assert "# Tu plan de alimentación" in md and "## Lista de la compra" in md and "P017" in md
    html = pt.a_html(doc)
    assert "<html" in html and "@media print" in html and "http" not in html.replace("http-equiv", "")
    assert "Estudio de prueba" not in html
    assert "Estudio de prueba" in pt.a_html(doc, cabecera="Estudio de prueba")


def test_exportar_y_comando(tmp_path, caso):
    comp, persona, menu = caso
    res = pt.exportar(menu, persona, comp, tmp_path, formatos=("md", "html"))
    assert set(res["archivos"]) == {"md", "html"}
    r = commands.dispatch("participant.documents",
                          {"perfil": "uax_mediterranea", "dias": 2, "codigo": "P099", "output_dir": str(tmp_path / "x"),
                           "formatos": ["md", "html"], "tiempo_max": 10},
                          PathSandbox.from_args(write_roots=[str(tmp_path)]))
    assert set(r["archivos"]) == {"md", "html"}
    assert "P099" in (tmp_path / "x" / "plan_P099_uax_mediterranea.md").read_text(encoding="utf-8")


def test_redondeo_de_compra():
    assert pt.redondear_compra(12) == 50 and pt.redondear_compra(260) == 300
    assert pt.redondear_compra(1710) == 1750 and pt.redondear_compra(1700) == 1700 and math.isclose(pt.redondear_compra(0.4), 50)


def test_orden_de_comidas(doc):
    orden = ["Desayuno", "Media mañana", "Comida", "Merienda", "Cena"]
    for d in doc["menu"]:
        vistas = [c["comida"] for c in d["comidas"]]
        assert vistas == [x for x in orden if x in vistas]


def test_nombres_y_unidades_de_compra():
    assert pt.nombre_compra("Arroz blanco cocido") == "Arroz blanco"
    assert pt.nombre_compra("Atún al natural (lata)") == "Atún (lata)"
    assert pt.nombre_compra("Merluza a la plancha") == "Merluza"
    assert pt.unidades_compra("manzana", 1200) == "unas 7 piezas"
    assert pt.unidades_compra("aove", 500) == ""
    assert pt.unidades_compra("huevo", 450) == "unos 8 huevos"


def test_cambios_renales_no_empeoran_sodio_potasio_fosforo(doc, caso):
    comp, _, _ = caso
    t = comp.tabla
    for cambio in doc["cambios"]:
        for op in cambio["opciones"]:
            assert "alto_sodio" not in t.at[op["id"], "etiquetas_set"], (cambio["id"], op["id"])
            for m in ("sodio", "potasio", "fosforo"):
                orig = t.at[cambio["id"], m] * cambio["gramos"] / 100
                assert t.at[op["id"], m] * op["gramos"] / 100 <= 1.10 * orig + 1 + 0.06 * t.at[op["id"], m], (
                    cambio["id"], op["id"], m)


def test_pautas_llanas_para_todos_los_farmacos():
    from nutricraft import farmacos
    assert set(pt.PAUTAS_LLANAS) == set(farmacos.VADEMECUM)
    for texto in pt.PAUTAS_LLANAS.values():
        assert not any(x in texto for x in ("KCl", "ERC", "mg/día", "g/kg", "INR", "≥"))
