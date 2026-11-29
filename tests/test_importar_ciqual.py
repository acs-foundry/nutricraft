"""T38: importador CIQUAL 2025 → capa `ciqual` (ADR-0008 y ADR-0009). Datos sintéticos en tests/fixtures/ciqual_mini."""
from __future__ import annotations

import math
import shutil
from pathlib import Path

import pandas as pd
import pytest

from nutricraft import composicion as c
from nutricraft import importar_ciqual as ic

FIX = Path(__file__).parent / "fixtures" / "ciqual_mini"
DATA = Path(c.DATA_DIR)


@pytest.mark.parametrize("texto, esperado", [
    ("3,2", 3.2), (" 140 ", 140.0), ("traces", 0.0), ("< 10", 5.0), ("<0,5", 0.25), ("-", None), ("", None),
    (None, None),
])
def test_valor(texto, esperado):
    v = ic.valor(texto)
    assert (v is None and esperado is None) or v == pytest.approx(esperado)


def test_leer_convierte_a_nutrientes_del_catalogo():
    t = ic.leer(FIX)
    leche = t.loc[19024]
    assert leche["nombre_en"] == "Milk, whole, UHT"
    assert leche["kcal"] == 64 and leche["proteina"] == pytest.approx(3.2) and leche["sodio"] == 40
    # hidratos por diferencia como en FDC: disponibles + fibra; sin fibra, solo los disponibles
    assert leche["hc"] == pytest.approx(4.7) and math.isnan(leche["fibra"])
    garb = t.loc[20048]
    assert garb["hc"] == pytest.approx(17 + 6.5) and garb["agsat"] == 0.0 and garb["sodio"] == 5.0
    assert set(c.AMINOACIDOS).isdisjoint(t.columns)  # CIQUAL no trae aminoácidos
    assert t.loc[19024, "confianza"] == "A"


def test_proponer_ordena_candidatos_y_respeta_el_estado():
    cat = pd.DataFrame({"id": ["garbanzos", "pollo_pechuga", "leche_entera"],
                        "busqueda_fdc": ["Chickpeas (garbanzo beans, bengal gram), mature seeds, cooked, boiled",
                                         "Chicken, broilers or fryers, breast, meat only, cooked, roasted",
                                         "Milk, whole, 3.25%"]})
    prop = ic.proponer(ic.leer(FIX), cat, n=2)
    top = prop[prop["rango"] == 1].set_index("id")
    assert top.at["garbanzos", "alim_code"] == 20048  # cocido, no el seco
    assert top.at["pollo_pechuga", "alim_code"] == 36005
    assert top.at["leche_entera", "alim_code"] == 19024
    assert (prop.groupby("id")["puntuacion"].apply(lambda s: s.is_monotonic_decreasing)).all()
    assert {"nombre_en", "puntuacion", "rango"} <= set(prop.columns)


def test_capa_solo_con_emparejamientos_revisados(tmp_path):
    emp = pd.DataFrame({"id": ["leche_entera", "garbanzos", "pollo_pechuga"], "alim_code": [19024, 20048, 36005],
                        "revision": ["claude-provisional", "dietista", "pendiente"], "nota": ["", "", ""]})
    capa = ic.capa(ic.leer(FIX), emp)
    assert list(capa["id"]) == ["leche_entera", "garbanzos"]
    assert set(c.NUTRIENTES) & set(capa.columns) == set(c.MACROS + c.MINERALES)
    assert {"alim_code", "revision", "confianza"} <= set(capa.columns)


def test_capa_rechaza_codigos_inexistentes_e_ids_duplicados():
    t = ic.leer(FIX)
    with pytest.raises(ValueError, match="no está en CIQUAL"):
        ic.capa(t, pd.DataFrame({"id": ["x"], "alim_code": [99999], "revision": ["dietista"], "nota": [""]}))
    with pytest.raises(ValueError, match="duplicad"):
        ic.capa(t, pd.DataFrame({"id": ["x", "x"], "alim_code": [19024, 20048], "revision": ["dietista"] * 2,
                                 "nota": ["", ""]}))


def test_escribir_capa_y_usarla_desde_composicion(tmp_path, monkeypatch):
    for f in ("alimentos.csv", "composicion_fdc.csv"):
        shutil.copy(DATA / f, tmp_path / f)
    monkeypatch.setenv("NUTRICRAFT_TABLAS", str(tmp_path / "nada"))
    emp = pd.DataFrame({"id": ["leche_entera", "garbanzos"], "alim_code": [19024, 20048],
                        "revision": ["claude-provisional", "claude-provisional"], "nota": ["", ""]})
    ic.escribir_capa(ic.capa(ic.leer(FIX), emp), tmp_path / "capas", origen=FIX)
    meta = (tmp_path / "capas" / "ciqual.toml").read_text()
    assert "ANSES" in meta and "Etalab" in meta and "sha256" in meta
    comp = c.cargar(tmp_path, prioridad={"macros": ["ciqual", "fdc", "semilla"],
                                         "minerales": ["ciqual", "fdc", "semilla"]})
    r = comp.tabla.loc["leche_entera"]
    assert (r["kcal"], r["fuente_kcal"]) == (64.0, "ciqual")
    assert r["fuente_fibra"] != "ciqual"  # CIQUAL sin fibra para la leche: cae a FDC
    assert r["fuente_leu"] == "fdc"
    assert comp.tabla.loc["garbanzos", "fuente_sodio"] == "ciqual"


def test_macros_en_bloque_y_confianza_modal():
    """Si a un alimento le falta energía, proteína, grasa o hidratos en CIQUAL, la capa no aporta ningún macro de ese
    alimento (todos caen juntos a la capa siguiente): así nunca se mezclan kcal de una tabla con macros de otra."""
    t = ic.leer(FIX).copy()
    t.loc[19024, "kcal"] = float("nan")
    emp = pd.DataFrame({"id": ["leche_entera", "garbanzos"], "alim_code": [19024, 20048],
                        "revision": ["claude-provisional"] * 2, "nota": ["", ""]})
    k = ic.capa(t, emp).set_index("id")
    assert k.loc["leche_entera", c.MACROS].isna().all()
    assert k.loc["leche_entera", "sodio"] == 40  # los minerales van uno a uno
    assert k.loc["garbanzos", c.MACROS].notna().all()
    assert ic.leer(FIX).loc[19024, "confianza"] == "A"


def test_la_busqueda_usa_la_descripcion_fdc_del_ndb():
    cat = pd.DataFrame({"id": ["leche_desnatada", "sin_ndb"], "ndb": ["01085", None],
                        "busqueda_fdc": ["01085", "chickpeas cooked"]})
    out = ic.con_descripcion_fdc(cat)
    assert out.loc[0, "busqueda_fdc"].startswith("Milk, nonfat")
    assert out.loc[1, "busqueda_fdc"] == "chickpeas cooked"


def test_emparejamiento_del_repo_completo_y_bien_formado():
    """Cada alimento del catálogo ampliado tiene exactamente una fila (revisada o `pendiente` con motivo) y la capa
    publicada coincide con las filas revisadas."""
    import csv

    filas = list(csv.reader(open(DATA / "ciqual_emparejamiento.csv", encoding="utf-8")))
    assert all(len(f) == 4 for f in filas), [f for f in filas if len(f) != 4]
    emp = pd.read_csv(DATA / "ciqual_emparejamiento.csv", dtype={"alim_code": "Int64"}, keep_default_na=False)
    cat = pd.read_csv(DATA / "catalogos" / "ampliado.csv")
    assert not emp["id"].duplicated().any()
    assert set(emp["id"]) == set(cat["id"])
    assert set(emp["revision"]) <= {"claude-provisional", "dietista", "pendiente"}
    pend = emp[emp["revision"] == "pendiente"]
    assert (pend["nota"].str.len() > 0).all() and pend["alim_code"].isna().all()
    capa = pd.read_csv(DATA / "capas" / "ciqual.csv")
    assert set(capa["id"]) == set(emp.loc[emp["revision"] != "pendiente", "id"])
