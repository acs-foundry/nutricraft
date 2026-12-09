"""Tests de modo por lotes de encuestas (H-002 · Bloque C: C1–C4).

Todos los participantes son 100 % sintéticos (nunca datos reales).
Comprueba paridad numérica exacta contra `encuestas.py`, integridad de `unit_id`,
huellas SHA-256 entrada/salida, contrato `oa import` y flujo CLI + MCP STDIO con sandbox.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pandas as pd
import pytest

from nutricraft import cli, composicion, encuestas, lotes, mcp
from nutricraft.sandbox import PathSandbox


def test_lote_diary_excel_paridad_numerica_y_sha256(tmp_path: Path) -> None:
    """C1 + C2 + C3: Excel multi-participante (registro 3 días) coincide exactamente con calcular_registro_diario."""
    rows = [
        # Participante "001" (con ceros a la izquierda: debe preservarse literal, nunca convertirse en 1)
        {"unit_id": "001", "dia": 1, "comida": "D", "alimento": "avena", "gramos": 60, "estado": "crudo", "peso_kg": 72.0},
        {"unit_id": "001", "dia": 1, "comida": "C", "alimento": "pollo_pechuga", "gramos": 150, "estado": "cocinado", "peso_kg": 72.0},
        {"unit_id": "001", "dia": 2, "comida": "C", "alimento": "lentejas", "gramos": 200, "estado": "cocinado", "peso_kg": 72.0},
        {"unit_id": "001", "dia": 3, "comida": "X", "alimento": "merluza", "gramos": 180, "estado": "cocinado", "peso_kg": 72.0},
        # Participante "SYN_002"
        {"unit_id": "SYN_002", "dia": 1, "comida": "C", "alimento": "arroz_blanco", "gramos": 180, "estado": "cocinado", "peso_kg": 60.0},
        {"unit_id": "SYN_002", "dia": 1, "comida": "X", "alimento": "huevo", "gramos": 120, "estado": "crudo", "peso_kg": 60.0},
        {"unit_id": "SYN_002", "dia": 2, "comida": "C", "alimento": "pollo_pechuga", "gramos": 140, "estado": "crudo", "peso_kg": 60.0},
        {"unit_id": "SYN_002", "dia": 3, "comida": "C", "alimento": "lentejas", "gramos": 180, "estado": "cocinado", "peso_kg": 60.0},
    ]
    xlsx = tmp_path / "diario_sintetico.xlsx"
    pd.DataFrame(rows).to_excel(xlsx, index=False, sheet_name="Diario3D")
    out_csv = tmp_path / "out_diario.csv"
    man_json = tmp_path / "out_diario.manifest.json"

    res = lotes.procesar_lote_encuestas(
        xlsx, "diary", salida_csv=out_csv, manifiesto_json=man_json, hoja="Diario3D"
    )
    assert res["n_units"] == 2
    assert res["unit_ids"] == ["001", "SYN_002"]
    assert res["columns"][0] == "unit_id"
    assert res["input_sha256"] == hashlib.sha256(xlsx.read_bytes()).hexdigest()
    assert res["output_sha256"] == hashlib.sha256(out_csv.read_bytes()).hexdigest()
    assert man_json.is_file()
    man = json.loads(man_json.read_text(encoding="utf-8"))
    assert man["input_sha256"] == res["input_sha256"]
    assert man["output_sha256"] == res["output_sha256"]

    # Paridad numérica exacta frente a calcular_registro_diario individual
    comp = composicion.cargar()
    by_id = {r["unit_id"]: r for r in res["rows"]}
    for uid, peso in (("001", 72.0), ("SYN_002", 60.0)):
        sub = [dict(r, participante=uid) for r in rows if r["unit_id"] == uid]
        ref = encuestas.calcular_registro_diario(sub, comp, peso_kg=peso)["media"]
        got = by_id[uid]
        assert got["energy_kcal_d"] == pytest.approx(ref["kcal"], abs=1e-6)
        assert got["protein_g_d"] == pytest.approx(ref["proteina"], abs=1e-6)
        assert got["leucine_mg_d"] == pytest.approx(ref["leu"], abs=1e-6)
        assert got["isoleucine_mg_d"] == pytest.approx(ref["ile"], abs=1e-6)
        assert got["valine_mg_d"] == pytest.approx(ref["val"], abs=1e-6)
        assert got["bcaa_mg_d"] == pytest.approx(ref["bcaa_mg"], abs=1e-6)

    # El CSV escrito conserva el cero a la izquierda de "001"
    csv_df = pd.read_csv(out_csv, dtype={"unit_id": str})
    assert list(csv_df["unit_id"]) == ["001", "SYN_002"]


def test_lote_ffq_csv_con_visitas_paridad_numerica(tmp_path: Path) -> None:
    """C1 + C2: FFQ PREDIMED con columna visit coincide exactamente con calcular_ffq_predimed."""
    rows = [
        {"unit_id": "SYN_A", "visit": "V1", "alimento": "aove", "racion_g": 10, "frecuencia": "4-6/dia", "peso_kg": 75},
        {"unit_id": "SYN_A", "visit": "V1", "alimento": "lentejas", "racion_g": 200, "frecuencia": "2-4/sem", "peso_kg": 75},
        {"unit_id": "SYN_A", "visit": "V2", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia", "peso_kg": 75},
        {"unit_id": "SYN_A", "visit": "V2", "alimento": "merluza", "racion_g": 150, "frecuencia": "5-6/sem", "peso_kg": 75},
        {"unit_id": "SYN_B", "visit": "V1", "alimento": "manzana", "racion_g": 150, "frecuencia": "2-3/dia", "peso_kg": 68},
        {"unit_id": "SYN_B", "visit": "V1", "alimento": "pollo_pechuga", "racion_g": 150, "frecuencia": "2-4/sem", "peso_kg": 68},
    ]
    csv_in = tmp_path / "ffq_sintetico.csv"
    pd.DataFrame(rows).to_csv(csv_in, index=False)

    res = lotes.procesar_lote_encuestas(csv_in, "ffq", ventana="8_semanas")
    assert res["n_units"] == 2 and res["n_output_rows"] == 3
    assert res["columns"][:2] == ["unit_id", "visit"]
    assert res["oa_import_contract"]["time_column"] == "visit"
    assert any("8 semanas" in a for a in res["avisos"])

    comp = composicion.cargar()
    ref_a_v1 = encuestas.calcular_ffq_predimed(
        [r for r in rows if r["unit_id"] == "SYN_A" and r["visit"] == "V1"],
        comp,
        peso_kg=75.0,
        ventana="8_semanas",
    )["media"]
    got_a_v1 = next(r for r in res["rows"] if r["unit_id"] == "SYN_A" and r["visit"] == "V1")
    assert got_a_v1["energy_kcal_d"] == pytest.approx(ref_a_v1["kcal"], abs=1e-6)
    assert got_a_v1["leucine_mg_d"] == pytest.approx(ref_a_v1["leu"], abs=1e-6)
    assert got_a_v1["isoleucine_mg_d"] == pytest.approx(ref_a_v1["ile"], abs=1e-6)
    assert got_a_v1["valine_mg_d"] == pytest.approx(ref_a_v1["val"], abs=1e-6)


def test_lote_medas14_y_adherence_paridad(tmp_path: Path) -> None:
    """C1: MEDAS-14 y adherencia combinada (Maroni + proteína + MEDAS) coinciden con encuestas.py."""
    med_rows = [
        {
            "unit_id": "SYN_01",
            "aove_grasa_principal": "sí", "aove_cucharadas_dia": 4.0, "verdura_raciones_dia": 2.0,
            "fruta_raciones_dia": 3.0, "carne_roja_raciones_dia": 0.5, "mantequilla_raciones_dia": 0.0,
            "bebidas_azucaradas_dia": 0.0, "vino_copas_semana": 7.0, "legumbres_raciones_semana": 3.0,
            "pescado_marisco_semana": 3.0, "bolleria_comercial_semana": 1.0, "frutos_secos_semana": 3.0,
            "prefiere_ave_sobre_roja": True, "sofrito_semana": 2.0,
        },
        {
            "unit_id": "SYN_02",
            "aove_grasa_principal": "no", "aove_cucharadas_dia": 1.0, "verdura_raciones_dia": 1.0,
            "fruta_raciones_dia": 1.0, "carne_roja_raciones_dia": 2.0, "mantequilla_raciones_dia": 2.0,
            "bebidas_azucaradas_dia": 2.0, "vino_copas_semana": 0.0, "legumbres_raciones_semana": 0.0,
            "pescado_marisco_semana": 0.0, "bolleria_comercial_semana": 5.0, "frutos_secos_semana": 0.0,
            "prefiere_ave_sobre_roja": False, "sofrito_semana": 0.0,
        },
    ]
    adh_rows = [
        {
            "unit_id": "SYN_01", "brazo": "mediterranea", "peso_kg": 70.0,
            "proteina_d1_g": 75.0, "proteina_d2_g": 78.0, "proteina_d3_g": 80.0,
            "kcal_d1": 2100.0, "kcal_d2": 2150.0, "kcal_d3": 2050.0,
            "nuu_g_dia": 10.2, "medas14_puntos": 10,
        },
        {
            "unit_id": "SYN_02", "brazo": "hiperproteica", "peso_kg": 70.0,
            "proteinas_diarias_g": "145;150;148", "kcal_diarias": "2500;2500;2500",
            "nuu_g_dia": None, "medas14_puntos": None,
        },
    ]
    xlsx = tmp_path / "adherencia_sintetica.xlsx"
    with pd.ExcelWriter(xlsx) as xw:
        pd.DataFrame(med_rows).to_excel(xw, index=False, sheet_name="MEDAS14")
        pd.DataFrame(adh_rows).to_excel(xw, index=False, sheet_name="Adherencia")

    rm = lotes.procesar_lote_encuestas(xlsx, "medas14", hoja="MEDAS14")
    by_m = {r["unit_id"]: r for r in rm["rows"]}
    assert by_m["SYN_01"]["medas14_score_pts"] == 14 and by_m["SYN_01"]["medas14_category"] == "adherente"
    assert by_m["SYN_02"]["medas14_score_pts"] == 0 and by_m["SYN_02"]["medas14_category"] == "no_adherente"

    ra = lotes.procesar_lote_encuestas(xlsx, "adherence", hoja="Adherencia")
    by_a = {r["unit_id"]: r for r in ra["rows"]}
    ref1 = encuestas.evaluar_adherencia(
        "SYN_01", "mediterranea", [75.0, 78.0, 80.0], [2100.0, 2150.0, 2050.0],
        peso_kg=70.0, nuu_g_dia=10.2, medas14_puntos=10,
    )
    assert by_a["SYN_01"]["adherence_class"] == ref1.clasificacion == "adherente"
    assert by_a["SYN_01"]["maroni_protein_g_d"] == pytest.approx(ref1.maroni_proteina_g, abs=1e-6)
    assert by_a["SYN_02"]["adherence_class"] == "adherente"
    assert by_a["SYN_02"]["maroni_protein_g_d"] is None


def test_c3_rechaza_ids_faltantes_vacios_y_duplicados(tmp_path: Path) -> None:
    """C3: NutriCraft jamás inventa unit_id; rechaza columna ausente, nulos/vacíos y duplicados en formato ancho."""
    no_id = tmp_path / "sin_id.csv"
    pd.DataFrame([{"alimento": "avena", "gramos": 50}]).to_csv(no_id, index=False)
    with pytest.raises(ValueError, match="unit_id"):
        lotes.procesar_lote_encuestas(no_id, "diary")

    empty_id = tmp_path / "vacio_id.csv"
    pd.DataFrame([{"unit_id": "SYN_1", "alimento": "avena", "gramos": 50}, {"unit_id": " ", "alimento": "avena", "gramos": 40}]).to_csv(empty_id, index=False)
    with pytest.raises(ValueError, match="vacíos"):
        lotes.procesar_lote_encuestas(empty_id, "diary")

    dup_medas = tmp_path / "dup_medas.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "aove_grasa_principal": True, "aove_cucharadas_dia": 4},
        {"unit_id": "SYN_1", "aove_grasa_principal": False, "aove_cucharadas_dia": 1},
    ]).to_csv(dup_medas, index=False)
    with pytest.raises(ValueError, match="duplicados"):
        lotes.procesar_lote_encuestas(dup_medas, "medas14")


def test_c4_cli_y_mcp_survey_batch_con_sandbox(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """C4: suborden CLI `lote` y herramienta MCP `nutricraft_survey_batch` respetan PathSandbox."""
    in_csv = tmp_path / "in_ffq.csv"
    out_csv = tmp_path / "out_ffq.csv"
    man_json = tmp_path / "out_ffq.json"
    pd.DataFrame([
        {"unit_id": "SYN_10", "alimento": "aove", "racion_g": 10, "frecuencia": "4-6/dia"},
        {"unit_id": "SYN_10", "alimento": "lentejas", "racion_g": 200, "frecuencia": "2-4/sem"},
        {"unit_id": "SYN_11", "alimento": "pollo_pechuga", "racion_g": 150, "frecuencia": "2-4/sem"},
    ]).to_csv(in_csv, index=False)

    rc = cli.main([
        "lote", "--tipo", "ffq", "--entrada", str(in_csv),
        "--salida", str(out_csv), "--manifiesto", str(man_json),
    ])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["n_units"] == 2 and out_csv.is_file() and man_json.is_file()

    # MCP STDIO con PathSandbox
    sb = PathSandbox.from_args(read_roots=[str(tmp_path)], write_roots=[str(tmp_path)])
    out_mcp = tmp_path / "out_mcp.csv"
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "nutricraft_survey_batch",
                "arguments": {"input_path": str(in_csv), "tipo": "ffq", "output_csv": str(out_mcp)},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "nutricraft_survey_batch",
                "arguments": {"input_path": "/etc/passwd", "tipo": "ffq"},
            },
        },
    ]
    raw_in = "".join(json.dumps(r) + "\n" for r in reqs).encode("utf-8")
    out_buf = io.BytesIO()
    assert mcp.serve_stdio(sb, io.BytesIO(raw_in), out_buf) == 0
    lines = [json.loads(x) for x in out_buf.getvalue().decode("utf-8").splitlines() if x.strip()]
    assert lines[1]["result"]["isError"] is False
    payload = json.loads(lines[1]["result"]["content"][0]["text"])
    assert payload["output_sha256"] == cli_out["output_sha256"]
    assert lines[2]["result"]["isError"] is True
    assert "outside allowed roots" in lines[2]["result"]["content"][0]["text"]
