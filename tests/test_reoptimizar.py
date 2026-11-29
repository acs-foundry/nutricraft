"""T44: edición manual del menú con reoptimización del resto (fijar, quitar o cambiar alimentos)."""
from __future__ import annotations

import pytest

from nutricraft import composicion as c
from nutricraft import generador as g
from nutricraft import objetivos as o


@pytest.fixture(scope="module")
def base():
    comp = c.cargar()
    obj = o.calcular_objetivos(o.Persona(sexo="M", edad=40, peso=65, talla=165), o.PERFILES["uax_mediterranea"])
    menu = g.generar(comp, obj, dias=3, semilla=2, tiempo_max=20)
    return comp, obj, menu


def _lineas(menu):
    return {(r.n_dia, r.cod_comida, r.id) for r in menu.items.itertuples()}


def test_sin_cambios_el_generador_no_cambia(base):
    comp, obj, menu = base
    otra = g.generar(comp, obj, dias=3, semilla=2, tiempo_max=20, fijados=None, quitados=None, previo=None)
    assert _lineas(otra) == _lineas(menu)


def test_quitar_un_alimento_y_mantener_casi_todo(base):
    comp, obj, menu = base
    r = menu.items[menu.items["cod_comida"] == "C"].iloc[0]
    nuevo, dif = g.reoptimizar(menu, comp, [{"accion": "quitar", "n_dia": int(r.n_dia), "comida": r.cod_comida,
                                             "id": r.id}], tiempo_max=20)
    assert (int(r.n_dia), r.cod_comida, r.id) not in _lineas(nuevo)
    comunes = _lineas(menu) & _lineas(nuevo)
    assert len(comunes) >= 0.7 * len(_lineas(menu))  # estabilidad: no rehace la semana
    assert any(x["cambio"] == "sale" and x["id"] == r.id for x in dif["lineas"])


def test_fijar_con_gramos_exactos(base):
    comp, obj, menu = base
    nuevo, _ = g.reoptimizar(menu, comp, [{"accion": "fijar", "n_dia": 2, "comida": "X", "id": "salmon",
                                           "gramos": 140}], tiempo_max=20)
    fila = nuevo.items[(nuevo.items["n_dia"] == 2) & (nuevo.items["cod_comida"] == "X") & (nuevo.items["id"] == "salmon")]
    assert len(fila) == 1 and float(fila["gramos"].iloc[0]) == 140


def test_cambiar_por_otro_alimento(base):
    comp, obj, menu = base
    r = menu.items[menu.items["cod_comida"] == "C"].iloc[0]
    sustituto = next(f for f in ("lentejas", "garbanzos", "merluza", "pollo_pechuga") if f != r.id)
    nuevo, dif = g.reoptimizar(menu, comp, [{"accion": "cambiar", "n_dia": int(r.n_dia), "comida": "C",
                                             "id": r.id, "por": sustituto}], tiempo_max=20)
    ls = _lineas(nuevo)
    assert (int(r.n_dia), "C", r.id) not in ls and (int(r.n_dia), "C", sustituto) in ls
    assert {"kcal", "proteina"} <= set(dif["objetivos"][0]["delta"])


def test_errores_claros(base):
    comp, obj, menu = base
    with pytest.raises(ValueError, match="acción desconocida"):
        g.reoptimizar(menu, comp, [{"accion": "borrar", "n_dia": 1, "comida": "C", "id": "x"}])
    with pytest.raises(ValueError, match="no está en el catálogo"):
        g.reoptimizar(menu, comp, [{"accion": "fijar", "n_dia": 1, "comida": "C", "id": "no_existe"}])
    with pytest.raises(ValueError, match="día"):
        g.reoptimizar(menu, comp, [{"accion": "fijar", "n_dia": 9, "comida": "C", "id": "salmon"}])


def test_comando_y_cli_reoptimizar(base, tmp_path, capsys):
    import json

    from nutricraft import commands
    from nutricraft.__main__ import main as cli
    from nutricraft.sandbox import PathSandbox

    comp, obj, menu = base
    entrada = {"perfil": "uax_mediterranea", "sexo": "M", "edad": 40, "peso": 65, "talla": 165, "tiempo_max": 20,
               "menu_items": menu.items[["n_dia", "cod_comida", "id", "gramos"]].to_dict(orient="records"),
               "cambios": [{"accion": "fijar", "n_dia": 1, "comida": "X", "id": "salmon", "gramos": 130}]}
    r = commands.dispatch("diet.reoptimize", entrada, PathSandbox())
    assert any(x["id"] == "salmon" and x["n_dia"] == 1 and x["gramos"] == 130 for x in r["menu_items"])
    assert "lineas" in r["diferencias"]
    f = tmp_path / "entrada.json"
    f.write_text(json.dumps(entrada), encoding="utf-8")
    assert cli(["reoptimizar", "--entrada", str(f), "--salida", str(tmp_path / "s.json")]) == 0
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["estado_solver"]


def test_lineas_puestas_a_mano_fuera_del_catalogo_se_mantienen(base):
    """Un alimento añadido de la base USDA completa (o puesto en una comida no habitual) no desaparece al reoptimizar."""
    import pandas as pd

    from nutricraft import base_fdc

    comp, obj, menu = base
    if base_fdc.cargar_completa() is None:
        pytest.skip("sin base FDC completa")
    fila = base_fdc.fila_composicion("09040")  # plátano, crudo
    comp2 = comp.anadir([fila])
    extra = pd.DataFrame([dict(dia="Lunes", n_dia=1, comida="Merienda", cod_comida="M", id=fila.name,
                               nombre=fila["nombre"], gramos=120.0)])
    items = pd.concat([menu.items[["dia", "n_dia", "comida", "cod_comida", "id", "nombre", "gramos"]], extra],
                      ignore_index=True)
    editado = g.evaluar(comp2, obj, items, "editado a mano")
    r = menu.items[menu.items["cod_comida"] == "C"].iloc[0]
    nuevo, _ = g.reoptimizar(editado, comp2, [{"accion": "quitar", "n_dia": int(r.n_dia), "comida": "C", "id": r.id}],
                             tiempo_max=20)
    fila_n = nuevo.items[nuevo.items["id"] == fila.name]
    assert len(fila_n) == 1 and float(fila_n["gramos"].iloc[0]) == 120.0
