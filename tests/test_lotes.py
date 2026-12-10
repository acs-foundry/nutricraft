"""Tests de modo por lotes de encuestas (H-002 · Bloque C: C1–C5).

Todos los participantes son 100 % sintéticos (nunca datos reales).
Comprueba:
- Paridad numérica exacta entre `nutricraft-cli lote encuesta|adherencia` y la CLI participante a
  participante (`nutricraft-cli encuesta` / `nutricraft-cli adherencia`) sobre los 20 participantes ×
  2 momentos de `examples/lote_sintetico.xlsx`.
- Contrato de salida C2 (`ingesta_por_unidad.csv`, `diccionario.csv`, `manifest.json`, `roles.yaml`)
  con unidades explícitas, versión, capa de composición y SHA-256 de entrada y salidas.
- Integridad C3: preservación literal de `unit_id` (incl. ceros a la izquierda), bloqueo de duplicados
  en el mismo momento citando las filas exactas, y registro de filas inválidas en `manifest.json`
  (`filas_rechazadas`) con error claro.
- Flujo CLI + MCP STDIO (`nutricraft_survey_batch`) confinado por `PathSandbox`.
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

REPO_ROOT = Path(__file__).resolve().parents[1]
EJEMPLO_XLSX = REPO_ROOT / "examples" / "lote_sintetico.xlsx"
SALIDA_ESPERADA = REPO_ROOT / "examples" / "salida_esperada"


def test_h002_paridad_cli_20_participantes_lote_sintetico(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Criterio 1 + C5: los 20 participantes × 2 momentos de `examples/lote_sintetico.xlsx`
    coinciden exactamente con la CLI individual (`encuesta` y `adherencia`) y con `salida_esperada/`."""
    assert EJEMPLO_XLSX.is_file(), "Falta examples/lote_sintetico.xlsx"

    # --- 1) Diario de 3 días (20 participantes × 2 momentos = 40 filas) ---
    out_diario = tmp_path / "diario"
    rc = cli.main([
        "lote", "encuesta",
        "--entrada", str(EJEMPLO_XLSX),
        "--hoja", "diario",
        "--salida", str(out_diario),
    ])
    assert rc == 0
    res_d = json.loads(capsys.readouterr().out)
    assert res_d["tipo"] == "diary"
    assert res_d["n_units"] == 20
    assert res_d["n_output_rows"] == 40
    assert res_d["n_filas_rechazadas"] == 0

    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml", "manifest.json"):
        assert (out_diario / fname).is_file()
    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml"):
        assert (out_diario / fname).read_bytes() == (SALIDA_ESPERADA / "diario" / fname).read_bytes()

    man_d = json.loads((out_diario / "manifest.json").read_text(encoding="utf-8"))
    assert man_d["nutricraft_version"] == res_d["nutricraft_version"]
    assert man_d["catalogo"] == "base"
    assert man_d["capa_composicion"]
    assert man_d["entrada"]["sha256"] == hashlib.sha256(EJEMPLO_XLSX.read_bytes()).hexdigest()
    assert man_d["salidas"]["ingesta_por_unidad.csv"]["sha256"] == hashlib.sha256(
        (out_diario / "ingesta_por_unidad.csv").read_bytes()
    ).hexdigest()
    assert man_d["filas_rechazadas"] == []

    # Paridad participante a participante frente a `nutricraft-cli encuesta --tipo diario`
    df_d_in = pd.read_excel(EJEMPLO_XLSX, sheet_name="diario", dtype={"unit_id": str})
    df_d_out = pd.read_csv(out_diario / "ingesta_por_unidad.csv", dtype={"unit_id": str})
    assert len(df_d_out) == 40

    tmp_json = tmp_path / "ind_diario.json"
    for row in df_d_out.to_dict(orient="records"):
        sub = df_d_in[(df_d_in["unit_id"] == row["unit_id"]) & (df_d_in["momento"] == row["momento"])]
        peso = float(sub["peso_kg"].iloc[0])
        regs = [
            {
                "participante": row["unit_id"],
                "dia": int(r["dia"]),
                "comida": str(r["comida"]),
                "alimento": str(r["alimento"]),
                "gramos": float(r["gramos"]),
                "unidad": str(r["unidad"]),
                "estado": str(r["estado"]),
            }
            for _, r in sub.iterrows()
        ]
        tmp_json.write_text(json.dumps({"registros": regs}), encoding="utf-8")
        assert cli.main(["encuesta", "--tipo", "diario", "--entrada", str(tmp_json), "--peso", str(peso)]) == 0
        ref = json.loads(capsys.readouterr().out)["media"]
        assert row["energia_kcal"] == pytest.approx(ref["kcal"], abs=1e-6)
        assert row["proteina_g"] == pytest.approx(ref["proteina"], abs=1e-6)
        assert row["proteina_g_kg"] == pytest.approx(ref["proteina_gkg"], abs=1e-6)
        assert row["leu_mg"] == pytest.approx(ref["leu"], abs=1e-6)
        assert row["ile_mg"] == pytest.approx(ref["ile"], abs=1e-6)
        assert row["val_mg"] == pytest.approx(ref["val"], abs=1e-6)
        assert row["bcaa_total_mg"] == pytest.approx(ref["bcaa_mg"], abs=1e-6)
        assert row["grasa_g"] == pytest.approx(ref["grasa"], abs=1e-6)
        assert row["hc_g"] == pytest.approx(ref["hc"], abs=1e-6)
        assert row["fibra_g"] == pytest.approx(ref["fibra"], abs=1e-6)
        assert row["sodio_mg"] == pytest.approx(ref["sodio"], abs=1e-6)
        assert row["potasio_mg"] == pytest.approx(ref["potasio"], abs=1e-6)
        assert row["fosforo_mg"] == pytest.approx(ref["fosforo"], abs=1e-6)

    # --- 2) FFQ PREDIMED-Plus (20 participantes × 2 momentos = 40 filas) ---
    out_ffq = tmp_path / "ffq"
    rc = cli.main([
        "lote", "encuesta",
        "--entrada", str(EJEMPLO_XLSX),
        "--hoja", "ffq",
        "--salida", str(out_ffq),
    ])
    assert rc == 0
    res_f = json.loads(capsys.readouterr().out)
    assert res_f["tipo"] == "ffq" and res_f["n_units"] == 20 and res_f["n_output_rows"] == 40
    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml"):
        assert (out_ffq / fname).read_bytes() == (SALIDA_ESPERADA / "ffq" / fname).read_bytes()

    df_f_in = pd.read_excel(EJEMPLO_XLSX, sheet_name="ffq", dtype={"unit_id": str})
    df_f_out = pd.read_csv(out_ffq / "ingesta_por_unidad.csv", dtype={"unit_id": str})
    tmp_ffq_json = tmp_path / "ind_ffq.json"
    for row in df_f_out.to_dict(orient="records"):
        sub = df_f_in[(df_f_in["unit_id"] == row["unit_id"]) & (df_f_in["momento"] == row["momento"])]
        peso = float(sub["peso_kg"].iloc[0])
        resps = [
            {
                "participante": row["unit_id"],
                "alimento": str(r["alimento"]),
                "racion_g": float(r["racion_g"]),
                "frecuencia": str(r["frecuencia"]),
                "estado": str(r["estado"]),
            }
            for _, r in sub.iterrows()
        ]
        tmp_ffq_json.write_text(json.dumps({"respuestas": resps}), encoding="utf-8")
        assert cli.main(["encuesta", "--tipo", "ffq", "--entrada", str(tmp_ffq_json), "--peso", str(peso)]) == 0
        ref = json.loads(capsys.readouterr().out)["media"]
        assert row["energia_kcal"] == pytest.approx(ref["kcal"], abs=1e-6)
        assert row["proteina_g"] == pytest.approx(ref["proteina"], abs=1e-6)
        assert row["proteina_g_kg"] == pytest.approx(ref["proteina_gkg"], abs=1e-6)
        assert row["leu_mg"] == pytest.approx(ref["leu"], abs=1e-6)
        assert row["ile_mg"] == pytest.approx(ref["ile"], abs=1e-6)
        assert row["val_mg"] == pytest.approx(ref["val"], abs=1e-6)
        assert row["bcaa_total_mg"] == pytest.approx(ref["bcaa_mg"], abs=1e-6)

    # --- 3) Adherencia + MEDAS-14 + Maroni (autoseleccionando hoja `adherencia` sin --hoja) ---
    out_adh = tmp_path / "adherencia"
    rc = cli.main([
        "lote", "adherencia",
        "--entrada", str(EJEMPLO_XLSX),
        "--salida", str(out_adh),
    ])
    assert rc == 0
    res_a = json.loads(capsys.readouterr().out)
    assert res_a["tipo"] == "adherence" and res_a["n_units"] == 20 and res_a["n_output_rows"] == 40
    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml"):
        assert (out_adh / fname).read_bytes() == (SALIDA_ESPERADA / "adherencia" / fname).read_bytes()

    df_a_in = pd.read_excel(EJEMPLO_XLSX, sheet_name="adherencia", dtype={"unit_id": str})
    df_a_out = pd.read_csv(out_adh / "ingesta_por_unidad.csv", dtype={"unit_id": str})
    tmp_adh_json = tmp_path / "ind_adh.json"
    for row in df_a_out.to_dict(orient="records"):
        r = df_a_in[(df_a_in["unit_id"] == row["unit_id"]) & (df_a_in["momento"] == row["momento"])].iloc[0]
        medas_resp = {
            f: (bool(r[f]) if f in lotes.MEDAS14_BOOL_FIELDS else float(r[f]))
            for f in lotes.MEDAS14_FIELDS
        }
        payload = {
            "participante": row["unit_id"],
            "brazo": str(r["brazo"]),
            "peso_kg": float(r["peso_kg"]),
            "proteinas_diarias_g": [float(r["proteina_d1_g"]), float(r["proteina_d2_g"]), float(r["proteina_d3_g"])],
            "kcal_diarias": [float(r["kcal_d1"]), float(r["kcal_d2"]), float(r["kcal_d3"])],
            "nuu_g_dia": float(r["nuu_g_dia"]),
            "medas14_respuestas": medas_resp,
        }
        tmp_adh_json.write_text(json.dumps(payload), encoding="utf-8")
        assert cli.main(["adherencia", "--entrada", str(tmp_adh_json)]) == 0
        ref_cli = json.loads(capsys.readouterr().out)
        ref_adh = ref_cli["adherencia"]
        assert row["brazo"] == ref_adh["brazo"]
        assert row["adherencia_clase"] == ref_adh["clasificacion"]
        assert row["proteina_media_g_kg"] == pytest.approx(ref_adh["proteina_media_gkg"], abs=1e-6)
        assert bool(row["proteina_ok"]) is bool(ref_adh["proteina_ok"])
        assert row["maroni_proteina_g"] == pytest.approx(ref_adh["maroni_proteina_g"], abs=1e-6)
        assert bool(row["maroni_ok"]) is bool(ref_adh["maroni_ok"])
        assert int(row["medas14"]) == int(ref_cli["medas14"]["puntuacion"])
        assert row["medas14_categoria"] == ref_cli["medas14"]["categoria"]


def test_lote_preserva_ceros_izquierda_y_sin_peso_omite_g_kg(tmp_path: Path) -> None:
    """C2 + C3: `unit_id` como '001' se preserva literal y `proteina_g_kg` solo aparece si hay peso."""
    rows = [
        {"unit_id": "001", "dia": 1, "comida": "D", "alimento": "avena", "gramos": 60, "estado": "crudo"},
        {"unit_id": "001", "dia": 1, "comida": "C", "alimento": "pollo_pechuga", "gramos": 150, "estado": "cocinado"},
        {"unit_id": "SYN_002", "dia": 1, "comida": "C", "alimento": "lentejas", "gramos": 200, "estado": "cocinado"},
    ]
    xlsx = tmp_path / "sin_peso.xlsx"
    pd.DataFrame(rows).to_excel(xlsx, index=False, sheet_name="Diario3D")
    out_dir = tmp_path / "paquete"

    res = lotes.procesar_lote_encuestas(xlsx, "diary", salida_dir=out_dir, hoja="Diario3D")
    assert res["unit_ids"] == ["001", "SYN_002"]
    assert "proteina_g_kg" not in res["columns"]
    assert {"unit_id", "energia_kcal", "proteina_g", "leu_mg", "ile_mg", "val_mg", "bcaa_total_mg"} <= set(res["columns"])

    csv_df = pd.read_csv(out_dir / "ingesta_por_unidad.csv", dtype={"unit_id": str})
    assert list(csv_df["unit_id"]) == ["001", "SYN_002"]

    dic_df = pd.read_csv(out_dir / "diccionario.csv")
    assert list(dic_df.columns) == ["variable", "tipo", "unidad", "descripcion"]
    assert list(dic_df["variable"]) == res["columns"]

    roles_txt = (out_dir / "roles.yaml").read_text(encoding="utf-8")
    assert "  unit_id: unit_id" in roles_txt
    assert "  energia_kcal: clinical:covariate" in roles_txt
    assert "design:time" not in roles_txt


def test_lote_ffq_csv_con_momento_y_ventana_8_semanas(tmp_path: Path) -> None:
    """C1 + C2: FFQ con columna `visit` mapeada a `momento` y `roles.yaml` con `design:time`."""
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
    out_dir = tmp_path / "out_ffq"

    res = lotes.procesar_lote_encuestas(csv_in, "ffq", salida_dir=out_dir, ventana="8_semanas")
    assert res["n_units"] == 2 and res["n_output_rows"] == 3
    assert res["columns"][:2] == ["unit_id", "momento"]
    assert res["oa_import_contract"]["time_column"] == "momento"
    assert "  momento: design:time" in (out_dir / "roles.yaml").read_text(encoding="utf-8")
    assert any("8 semanas" in a for a in res["avisos"])

    comp = composicion.cargar()
    ref_a_v1 = encuestas.calcular_ffq_predimed(
        [r for r in rows if r["unit_id"] == "SYN_A" and r["visit"] == "V1"],
        comp,
        peso_kg=75.0,
        ventana="8_semanas",
    )["media"]
    got_a_v1 = next(r for r in res["rows"] if r["unit_id"] == "SYN_A" and r["momento"] == "V1")
    assert got_a_v1["energia_kcal"] == pytest.approx(ref_a_v1["kcal"], abs=1e-6)
    assert got_a_v1["leu_mg"] == pytest.approx(ref_a_v1["leu"], abs=1e-6)
    assert got_a_v1["ile_mg"] == pytest.approx(ref_a_v1["ile"], abs=1e-6)
    assert got_a_v1["val_mg"] == pytest.approx(ref_a_v1["val"], abs=1e-6)
    assert got_a_v1["bcaa_total_mg"] == pytest.approx(ref_a_v1["bcaa_mg"], abs=1e-6)


def test_c3_duplicados_bloquean_con_filas_y_campos_invalidos_van_a_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Criterio 2 + C3: duplicados bloquean citando filas exactas; campo inválido emite error claro
    y registra la fila rechazada en `manifest.json`."""
    # 1) Falta unit_id
    no_id = tmp_path / "sin_id.csv"
    pd.DataFrame([{"alimento": "avena", "gramos": 50}]).to_csv(no_id, index=False)
    with pytest.raises(ValueError, match="unit_id"):
        lotes.procesar_lote_encuestas(no_id, "diary")

    # 2) unit_id vacío
    empty_id = tmp_path / "vacio_id.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "alimento": "avena", "gramos": 50},
        {"unit_id": " ", "alimento": "avena", "gramos": 40},
    ]).to_csv(empty_id, index=False)
    with pytest.raises(ValueError, match="filas \\[3\\]"):
        lotes.procesar_lote_encuestas(empty_id, "diary")

    # 3) unit_id duplicado en mismo momento (MEDAS-14 / adherencia) -> bloquea y cita filas [2, 3]
    dup_medas = tmp_path / "dup_medas.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "momento": "T0", "aove_grasa_principal": True, "aove_cucharadas_dia": 4},
        {"unit_id": "SYN_1", "momento": "T0", "aove_grasa_principal": False, "aove_cucharadas_dia": 1},
        {"unit_id": "SYN_1", "momento": "T1", "aove_grasa_principal": True, "aove_cucharadas_dia": 4},
    ]).to_csv(dup_medas, index=False)
    with pytest.raises(ValueError, match=r"duplicado.*SYN_1.*T0.*\[2, 3\]"):
        lotes.procesar_lote_encuestas(dup_medas, "medas14")

    rc_dup = cli.main(["lote", "adherencia", "--entrada", str(dup_medas), "--salida", str(tmp_path / "dup_out")])
    assert rc_dup == 2
    err_dup = capsys.readouterr().err
    assert "duplicado" in err_dup and "[2, 3]" in err_dup

    # 4) Mismo alimento duplicado para mismo (unit_id, momento) en FFQ -> bloquea citando filas [2, 3]
    dup_ffq = tmp_path / "dup_ffq.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "1/dia"},
        {"unit_id": "SYN_1", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia"},
    ]).to_csv(dup_ffq, index=False)
    with pytest.raises(ValueError, match=r"duplicado.*\[2, 3\]"):
        lotes.procesar_lote_encuestas(dup_ffq, "ffq")

    # 5) Participante con campo inválido en FFQ (frecuencia desconocida) -> error claro + manifest.json["filas_rechazadas"]
    bad_ffq = tmp_path / "bad_ffq.csv"
    pd.DataFrame([
        {"unit_id": "SYN_OK", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia", "peso_kg": 70},
        {"unit_id": "SYN_BAD", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "a_veces", "peso_kg": 70},
    ]).to_csv(bad_ffq, index=False)

    out_parcial = tmp_path / "bad_parcial"
    rc_p = cli.main(["lote", "encuesta", "--entrada", str(bad_ffq), "--salida", str(out_parcial)])
    assert rc_p == 0
    cap_p = capsys.readouterr()
    assert "SYN_BAD" in cap_p.err and "a_veces" in cap_p.err
    man_p = json.loads((out_parcial / "manifest.json").read_text(encoding="utf-8"))
    assert man_p["estado"] == "parcial_con_rechazos"
    assert man_p["n_units"] == 1 and man_p["unit_ids"] == ["SYN_OK"]
    assert len(man_p["filas_rechazadas"]) == 1
    rej = man_p["filas_rechazadas"][0]
    assert rej["fila"] == 3 and rej["unit_id"] == "SYN_BAD" and rej["campo"] == "frecuencia"
    assert "a_veces" in rej["motivo"]

    # En modo --estricto: escribe manifest.json con la fila rechazada y sale con error (rc=2)
    out_estricto = tmp_path / "bad_estricto"
    rc_e = cli.main(["lote", "encuesta", "--entrada", str(bad_ffq), "--salida", str(out_estricto), "--estricto"])
    assert rc_e == 2
    assert "SYN_BAD" in capsys.readouterr().err
    man_e = json.loads((out_estricto / "manifest.json").read_text(encoding="utf-8"))
    assert len(man_e["filas_rechazadas"]) == 1 and man_e["filas_rechazadas"][0]["unit_id"] == "SYN_BAD"

    # 6) Campo inválido en adherencia (brazo desconocido) y diario (gramos negativos)
    bad_adh = tmp_path / "bad_adh.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "brazo": "mediterranea", "peso_kg": 70, "proteina_d1_g": 75, "kcal_d1": 2000},
        {"unit_id": "SYN_2", "brazo": "cetogenica_inventada", "peso_kg": 70, "proteina_d1_g": 75, "kcal_d1": 2000},
    ]).to_csv(bad_adh, index=False)
    out_ba = tmp_path / "out_ba"
    res_ba = lotes.procesar_lote_encuestas(bad_adh, "adherence", salida_dir=out_ba)
    assert res_ba["n_units"] == 1 and len(res_ba["filas_rechazadas"]) == 1
    assert res_ba["filas_rechazadas"][0]["campo"] == "brazo"

    bad_diary = tmp_path / "bad_diary.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "dia": 1, "alimento": "avena", "gramos": 60, "peso_kg": 70},
        {"unit_id": "SYN_2", "dia": 1, "alimento": "avena", "gramos": -50, "peso_kg": 70},
    ]).to_csv(bad_diary, index=False)
    res_bd = lotes.procesar_lote_encuestas(bad_diary, "diary", salida_dir=tmp_path / "out_bd")
    assert res_bd["n_units"] == 1 and len(res_bd["filas_rechazadas"]) == 1
    assert res_bd["filas_rechazadas"][0]["campo"] == "gramos"


def test_c4_cli_y_mcp_survey_batch_con_sandbox(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """C4: CLI (`lote encuesta --salida dir/` y retrocompatible `--salida out.csv`) y MCP `nutricraft_survey_batch`."""
    in_csv = tmp_path / "in_ffq.csv"
    out_csv = tmp_path / "out_ffq.csv"
    man_json = tmp_path / "out_ffq.json"
    pd.DataFrame([
        {"unit_id": "SYN_10", "alimento": "aove", "racion_g": 10, "frecuencia": "4-6/dia", "peso_kg": 70},
        {"unit_id": "SYN_10", "alimento": "lentejas", "racion_g": 200, "frecuencia": "2-4/sem", "peso_kg": 70},
        {"unit_id": "SYN_11", "alimento": "pollo_pechuga", "racion_g": 150, "frecuencia": "2-4/sem", "peso_kg": 65},
    ]).to_csv(in_csv, index=False)

    # Forma retrocompatible con --salida .csv + --manifiesto
    rc = cli.main([
        "lote", "--tipo", "ffq", "--entrada", str(in_csv),
        "--salida", str(out_csv), "--manifiesto", str(man_json),
    ])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out)
    assert cli_out["n_units"] == 2 and out_csv.is_file() and man_json.is_file()

    # MCP STDIO con output_dir y PathSandbox
    sb = PathSandbox.from_args(read_roots=[str(tmp_path)], write_roots=[str(tmp_path)])
    out_mcp_dir = tmp_path / "mcp_bundle"
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "nutricraft_survey_batch",
                "arguments": {"input_path": str(in_csv), "tipo": "encuesta", "output_dir": str(out_mcp_dir)},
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
    assert (out_mcp_dir / "ingesta_por_unidad.csv").is_file()
    assert (out_mcp_dir / "diccionario.csv").is_file()
    assert (out_mcp_dir / "manifest.json").is_file()
    assert (out_mcp_dir / "roles.yaml").is_file()
    assert lines[2]["result"]["isError"] is True
    assert "outside allowed roots" in lines[2]["result"]["content"][0]["text"]
