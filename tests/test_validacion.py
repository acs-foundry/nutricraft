"""T35: validación frente a Odimet (protocolo en validacion/odimet/protocolo.md). Aquí se prueban la generación
determinista de los registros y el análisis con valores de Odimet simulados; los reales los introduce SM."""
from __future__ import annotations

import pandas as pd
import pytest

from nutriuax import validacion as v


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
    res = pd.read_csv(generado / "nutriuax_resultados.csv")
    assert set(res["configuracion"]) == {"A_fdc", "B_ciqual"}
    assert set(v.VARIABLES) <= set(res.columns)
    plantilla = pd.read_csv(generado / "odimet_resultados.csv")
    assert list(plantilla["registro"]) == sorted(reg["registro"].unique())
    assert plantilla[v.VARIABLES].isna().all().all()


def test_generar_es_determinista(generado, tmp_path):
    v.generar(tmp_path, n_por_perfil=1, perfiles=("uax_mediterranea", "erc_nd"), tiempo_max=10)
    for f in ("registros.csv", "nutriuax_resultados.csv"):
        pd.testing.assert_frame_equal(pd.read_csv(generado / f), pd.read_csv(tmp_path / f))


def test_hidratos_disponibles_es_hc_menos_fibra(generado):
    res = pd.read_csv(generado / "nutriuax_resultados.csv")
    assert (res["hc_disp"] - (res["hc_dif"] - res["fibra"])).abs().max() < 2e-3  # redondeo a 3 decimales


def test_analizar_sin_datos_de_odimet_avisa(generado):
    with pytest.raises(ValueError, match="sin valores de Odimet"):
        v.analizar(generado)


def _simular_odimet(d, factor_a: float, factor_b: float):
    """Odimet simulado: A difiere de Odimet en `factor_a`, B en `factor_b` (relativo)."""
    res = pd.read_csv(d / "nutriuax_resultados.csv")
    b = res[res["configuracion"] == "B_ciqual"].set_index("registro")[v.VARIABLES]
    a = res[res["configuracion"] == "A_fdc"].set_index("registro")[v.VARIABLES]
    # Odimet tal que B = Odimet·(1+factor_b); A se ignora para el valor, pero el sesgo de A sale de los datos
    od = b / (1 + factor_b)
    od.reset_index().to_csv(d / "odimet_resultados.csv", index=False)
    return a, b, od


def test_analizar_calcula_sesgo_y_limites(generado, tmp_path):
    for f in ("registros.csv", "nutriuax_resultados.csv"):
        (tmp_path / f).write_bytes((generado / f).read_bytes())
    _simular_odimet(tmp_path, 0.0, 0.03)
    inf = v.analizar(tmp_path)
    b = inf["tabla"].set_index(["configuracion", "variable"])
    assert b.loc[("B_ciqual", "kcal"), "sesgo_rel"] == pytest.approx(0.03, abs=1e-9)
    assert b.loc[("B_ciqual", "kcal"), "lda_inf_rel"] == pytest.approx(0.03, abs=1e-9)  # sin dispersión
    assert {"sesgo_rel", "lda_inf_rel", "lda_sup_rel", "cumple"} <= set(inf["tabla"].columns)
    assert (tmp_path / "informe.md").exists()


def test_regla_de_decision(generado, tmp_path):
    for f in ("registros.csv", "nutriuax_resultados.csv"):
        (tmp_path / f).write_bytes((generado / f).read_bytes())
    _simular_odimet(tmp_path, 0.0, 0.02)  # B dentro de criterio
    assert v.analizar(tmp_path)["cumple_B"] is True
    _simular_odimet(tmp_path, 0.0, 0.20)  # B fuera (20 % en todo)
    inf = v.analizar(tmp_path)
    assert inf["cumple_B"] is False and inf["activar_ciqual"] is False
