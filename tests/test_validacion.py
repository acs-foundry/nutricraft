"""T35: validación frente a Odimet (protocolo en validacion/t35/protocolo.md). Aquí se prueban la generación
determinista de los registros y el análisis con valores de Odimet simulados; los reales los introduce el responsable del estudio."""
from __future__ import annotations

import pandas as pd
import pytest

from nutricraft import validacion as v


@pytest.fixture(scope="module")
def generado(tmp_path_factory):
    d = tmp_path_factory.mktemp("odimet")
    v.generar(d, n_por_perfil=1, perfiles=("uax_mediterranea", "erc_nd"), tiempo_max=10)
    return d


def test_generar_crea_registros_resultados_y_plantilla(generado):
    reg = pd.read_csv(generado / "registros.csv")
    assert set(reg.columns) >= {"registro", "linea", "alimento_id", "nombre", "estado", "gramos"}
    assert reg["registro"].nunique() == 2
    assert (reg["gramos"] > 0).all() and (reg["gramos"] % 5 == 0).all()
    res = pd.read_csv(generado / "nutricraft_resultados.csv")
    assert set(res["configuracion"]) == {"A_fdc", "B_ciqual"}
    assert set(v.VARIABLES) <= set(res.columns)
    plantilla = pd.read_csv(generado / "odimet_resultados.csv")
    assert list(plantilla["registro"]) == sorted(reg["registro"].unique())
    assert plantilla[v.VARIABLES].isna().all().all()


def test_generar_es_determinista(generado, tmp_path):
    v.generar(tmp_path, n_por_perfil=1, perfiles=("uax_mediterranea", "erc_nd"), tiempo_max=10)
    for f in ("registros.csv", "nutricraft_resultados.csv"):
        pd.testing.assert_frame_equal(pd.read_csv(generado / f), pd.read_csv(tmp_path / f))


def test_hidratos_disponibles_es_hc_menos_fibra(generado):
    res = pd.read_csv(generado / "nutricraft_resultados.csv")
    assert (res["hc_disp"] - (res["hc_dif"] - res["fibra"])).abs().max() < 2e-3  # redondeo a 3 decimales


def test_analizar_sin_datos_de_odimet_avisa(generado):
    with pytest.raises(ValueError, match="sin valores de Odimet"):
        v.analizar(generado)


def _simular_odimet(d, factor_a: float, factor_b: float):
    """Odimet simulado: A difiere de Odimet en `factor_a`, B en `factor_b` (relativo)."""
    res = pd.read_csv(d / "nutricraft_resultados.csv")
    b = res[res["configuracion"] == "B_ciqual"].set_index("registro")[v.VARIABLES]
    a = res[res["configuracion"] == "A_fdc"].set_index("registro")[v.VARIABLES]
    # Odimet tal que B = Odimet·(1+factor_b); A se ignora para el valor, pero el sesgo de A sale de los datos
    od = b / (1 + factor_b)
    od.reset_index().to_csv(d / "odimet_resultados.csv", index=False)
    return a, b, od


def test_analizar_calcula_sesgo_y_limites(generado, tmp_path):
    for f in ("registros.csv", "nutricraft_resultados.csv"):
        (tmp_path / f).write_bytes((generado / f).read_bytes())
    _simular_odimet(tmp_path, 0.0, 0.03)
    inf = v.analizar(tmp_path)
    b = inf["tabla"].set_index(["configuracion", "variable"])
    assert b.loc[("B_ciqual", "kcal"), "sesgo_rel"] == pytest.approx(0.03, abs=1e-9)
    assert b.loc[("B_ciqual", "kcal"), "lda_inf_rel"] == pytest.approx(0.03, abs=1e-9)  # sin dispersión
    assert {"sesgo_rel", "lda_inf_rel", "lda_sup_rel", "cumple"} <= set(inf["tabla"].columns)
    assert (tmp_path / "informe_odimet.md").exists()


def test_regla_de_decision(generado, tmp_path):
    for f in ("registros.csv", "nutricraft_resultados.csv"):
        (tmp_path / f).write_bytes((generado / f).read_bytes())
    _simular_odimet(tmp_path, 0.0, 0.02)  # B dentro de criterio
    assert v.analizar(tmp_path)["cumple_B"] is True
    _simular_odimet(tmp_path, 0.0, 0.20)  # B fuera (20 % en todo)
    inf = v.analizar(tmp_path)
    assert inf["cumple_B"] is False and inf["activar_ciqual"] is False


def _cofid_mini(ruta):
    """Libro con la misma estructura que CoFID 2021 (cabecera, fila de códigos INFOODS, fila de nombres y datos)."""
    prox_cols = ["Food Code", "Food Name", "Description", "Group", "Previous", "Main data references", "Footnote",
                 "Protein (g)", "Fat (g)", "Carbohydrate (g)", "Energy (kcal) (kcal)", "AOAC fibre (g)"]
    inor_cols = [" ", "Food Name", "Description", "Group", "Previous", "Main data references", "Footnote",
                 "Sodium (mg)", "Potassium (mg)", "Calcium (mg)", "Phosphorus (mg)"]
    prox = pd.DataFrame([["", "", "", "", "", "", "", "PROT", "FAT", "CHO", "KCALS", "AOACFIB"],
                         ["", "", "", "", "", "", "", "Protein", "Fat", "Carbohydrate", "kcal", "AOAC"],
                         ["11-001", "Food A", "", "", "", "", "", "10", "2.0", "Tr", "60", "1.5"],
                         ["11-002", "Food B", "", "", "", "", "", "1.0", "N", "20", "90", "N"]], columns=prox_cols)
    inor = pd.DataFrame([["", "", "", "", "", "", "", "NA", "K", "CA", "P"],
                         ["", "", "", "", "", "", "", "Sodium", "Potassium", "Calcium", "Phosphorus"],
                         ["11-001", "Food A", "", "", "", "", "", "100", "200", "Tr", "50"],
                         ["11-002", "Food B", "", "", "", "", "", "N", "300", "10", "20"]], columns=inor_cols)
    with pd.ExcelWriter(ruta) as xw:
        prox.to_excel(xw, sheet_name="1.3 Proximates", index=False)
        inor.to_excel(xw, sheet_name="1.4 Inorganics", index=False)


def test_leer_cofid(tmp_path):
    _cofid_mini(tmp_path / "c.xlsx")
    t = v.leer_cofid(tmp_path / "c.xlsx")
    assert t.loc["11-001", "proteina"] == 10 and t.loc["11-001", "hc_disp"] == 0.0  # Tr = 0
    assert pd.isna(t.loc["11-002", "grasa"]) and pd.isna(t.loc["11-002", "sodio"])  # N = sin dato
    assert t.loc["11-001", "calcio"] == 0.0 and t.loc["11-002", "potasio"] == 300


def test_referencia_desde_tabla_por_variable(tmp_path):
    _cofid_mini(tmp_path / "c.xlsx")
    tabla = v.leer_cofid(tmp_path / "c.xlsx")
    pd.DataFrame({"registro": ["R01", "R01", "R02", "R03"], "linea": [1, 2, 1, 1],
                  "alimento_id": ["a", "b", "a", "x"], "gramos": [200.0, 50.0, 100.0, 80.0]}).to_csv(
        tmp_path / "registros.csv", index=False)
    emp = pd.DataFrame({"alimento_id": ["a", "b", "x"], "codigo": ["11-001", "11-002", ""],
                        "revision": ["claude-provisional", "claude-provisional", "pendiente"], "nota": ["", "", "no"]})
    ref = v.referencia_desde_tabla(tmp_path, tabla, emp, "cofid").set_index("registro")
    assert ref.loc["R01", "proteina"] == pytest.approx(2 * 10 + 0.5 * 1.0)
    assert pd.isna(ref.loc["R01", "grasa"])  # un alimento sin dato de grasa: el registro no entra en grasa
    assert ref.loc["R01", "potasio"] == pytest.approx(2 * 200 + 0.5 * 300)
    assert ref.loc["R02", "kcal"] == pytest.approx(60)
    assert ref.loc["R03"].isna().all()  # alimento pendiente: el registro no entra en nada
    assert (tmp_path / "cofid_resultados.csv").exists()


def test_analizar_por_variable_con_huecos(generado, tmp_path):
    for f in ("registros.csv", "nutricraft_resultados.csv"):
        (tmp_path / f).write_bytes((generado / f).read_bytes())
    res = pd.read_csv(tmp_path / "nutricraft_resultados.csv")
    ref = res[res["configuracion"] == "B_ciqual"].set_index("registro")[v.VARIABLES].copy()
    ref.iloc[0, ref.columns.get_loc("fosforo")] = float("nan")
    ref.reset_index().to_csv(tmp_path / "cofid_resultados.csv", index=False)
    inf = v.analizar(tmp_path, referencia="cofid")
    t = inf["tabla"].set_index(["configuracion", "variable"])
    assert t.loc[("B_ciqual", "fosforo"), "n"] == len(ref) - 1 and t.loc[("B_ciqual", "kcal"), "n"] == len(ref)
    assert (tmp_path / "informe_cofid.md").exists()


def test_comparar_lineas_emparejadas(tmp_path):
    """Enmienda 2: NutriCraft y la referencia se suman sobre las mismas líneas (emparejadas y con valor)."""
    _cofid_mini(tmp_path / "c.xlsx")
    tabla = v.leer_cofid(tmp_path / "c.xlsx")
    pd.DataFrame({"registro": ["R01", "R01", "R01"], "linea": [1, 2, 3],
                  "alimento_id": ["leche_entera", "garbanzos", "tofu"], "gramos": [200.0, 100.0, 80.0]}).to_csv(
        tmp_path / "registros.csv", index=False)
    emp = pd.DataFrame({"alimento_id": ["leche_entera", "garbanzos", "tofu"], "codigo": ["11-001", "11-002", ""],
                        "revision": ["claude-provisional", "claude-provisional", "pendiente"], "nota": ["", "", "x"]})
    ref, nux, cob = v.comparar_lineas(tmp_path, tabla, emp, "cofid")
    ref, nux = ref.set_index("registro"), nux.set_index(["registro", "configuracion"])
    assert ref.loc["R01", "proteina"] == pytest.approx(2 * 10 + 1 * 1.0)  # tofu fuera
    assert ref.loc["R01", "grasa"] == pytest.approx(2 * 2.0)  # garbanzos sin dato de grasa en la referencia: fuera
    from nutricraft import composicion as c
    comp = c.cargar(catalogo="ampliado", prioridad={"*": ["fdc", "semilla"]})
    esperado = 2 * comp.tabla.at["leche_entera", "grasa"]
    assert nux.loc[("R01", "A_fdc"), "grasa"] == pytest.approx(esperado)  # misma línea que la referencia
    assert 0 < cob.set_index("registro").loc["R01", "cobertura_kcal"] < 1
    assert (tmp_path / "nutricraft_cofid_resultados.csv").exists()
