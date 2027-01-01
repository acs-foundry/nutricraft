"""Tests de modo por lotes de encuestas (H-002 · Bloque C: C1–C5 + revisión I0).

Todos los participantes son 100 % sintéticos (nunca datos reales).
Comprueba:
- Paridad numérica exacta entre `nutricraft-cli lote encuesta|adherencia` y la CLI participante a
  participante (`nutricraft-cli encuesta` / `nutricraft-cli adherencia`) sobre los 20 participantes ×
  2 momentos de `examples/lote_sintetico.xlsx`.
- Contrato C2 (`ingesta_por_unidad.csv`, `diccionario.csv`, `manifest.json` con rutas relativas y
  SHA-256, `roles.yaml` con `clinical:covariate`), `--prefijo` para combinar tablas en un mismo
  proyecto `oa`, y ausencia de `"rows"` en respuestas CLI/MCP.
- Integridad C3 + DEC-2201f47c: lectura como texto antes de limpiar cabeceras (`"unit_id "` / `"001"`,
  `"01"` en `momento`), rechazo de espacios laterales en `unit_id`, aviso/rechazo de celdas numéricas
  en `.xlsx`, bloqueo de duplicados en diario/FFQ/adherencia/MEDAS-14 con filas 1-based exactas,
  código de salida `3` en lotes parciales con filas rechazadas (sin `--estricto`) y `2` en bloqueo /
  `--estricto`, limpieza de CSV obsoleto con 0 filas válidas.
- Adherencia sin supuestos silenciosos (sin 70 kg ni `mediterranea` por defecto; `0`/`1` en booleanos).
- Confinamiento MCP (`PathSandbox`, límite `MAX_READ_BYTES` y symlinks en hijos de `output_dir`).
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path

import openpyxl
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
    assert "rows" not in res_d  # privacidad: CLI/MCP no devuelve filas individuales
    assert res_d["tipo"] == "diary" and res_d["n_units"] == 20 and res_d["n_output_rows"] == 40
    assert res_d["n_filas_rechazadas"] == 0 and res_d["exit_code"] == 0

    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml", "manifest.json"):
        assert (out_diario / fname).is_file()
    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml"):
        assert (out_diario / fname).read_bytes().replace(b"\r\n", b"\n") == (
            SALIDA_ESPERADA / "diario" / fname
        ).read_bytes().replace(b"\r\n", b"\n")

    man_d = json.loads((out_diario / "manifest.json").read_text(encoding="utf-8"))
    assert "rows" not in man_d
    assert not Path(man_d["entrada"]["path"]).is_absolute()
    assert man_d["salidas"]["ingesta_por_unidad.csv"]["path"] == "ingesta_por_unidad.csv"
    assert man_d["oa_import_contract"]["roles_file"] == "roles.yaml"
    assert man_d["entrada"]["sha256"] == hashlib.sha256(EJEMPLO_XLSX.read_bytes()).hexdigest()
    assert man_d["salidas"]["ingesta_por_unidad.csv"]["sha256"] == hashlib.sha256(
        (out_diario / "ingesta_por_unidad.csv").read_bytes()
    ).hexdigest()

    df_d_in = pd.read_excel(EJEMPLO_XLSX, sheet_name="diario", dtype=str, keep_default_na=False)
    df_d_out = pd.read_csv(out_diario / "ingesta_por_unidad.csv", dtype={"unit_id": str, "momento": str})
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
        for col_out, col_ref in (
            ("energia_kcal", "kcal"),
            ("proteina_g", "proteina"),
            ("proteina_g_kg", "proteina_gkg"),
            ("leu_mg", "leu"),
            ("ile_mg", "ile"),
            ("val_mg", "val"),
            ("bcaa_total_mg", "bcaa_mg"),
            ("grasa_g", "grasa"),
            ("hc_g", "hc"),
            ("fibra_g", "fibra"),
            ("sodio_mg", "sodio"),
            ("potasio_mg", "potasio"),
            ("fosforo_mg", "fosforo"),
        ):
            assert row[col_out] == pytest.approx(ref[col_ref], abs=1e-6)

    # --- 2) FFQ PREDIMED-Plus (20 participantes × 2 momentos = 40 filas) ---
    out_ffq = tmp_path / "ffq"
    rc = cli.main(["lote", "encuesta", "--entrada", str(EJEMPLO_XLSX), "--hoja", "ffq", "--salida", str(out_ffq)])
    assert rc == 0
    res_f = json.loads(capsys.readouterr().out)
    assert res_f["tipo"] == "ffq" and res_f["n_units"] == 20 and res_f["n_output_rows"] == 40
    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml"):
        assert (out_ffq / fname).read_bytes().replace(b"\r\n", b"\n") == (
            SALIDA_ESPERADA / "ffq" / fname
        ).read_bytes().replace(b"\r\n", b"\n")

    df_f_in = pd.read_excel(EJEMPLO_XLSX, sheet_name="ffq", dtype=str, keep_default_na=False)
    df_f_out = pd.read_csv(out_ffq / "ingesta_por_unidad.csv", dtype={"unit_id": str, "momento": str})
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
        for col_out, col_ref in (
            ("energia_kcal", "kcal"),
            ("proteina_g", "proteina"),
            ("proteina_g_kg", "proteina_gkg"),
            ("leu_mg", "leu"),
            ("ile_mg", "ile"),
            ("val_mg", "val"),
            ("bcaa_total_mg", "bcaa_mg"),
        ):
            assert row[col_out] == pytest.approx(ref[col_ref], abs=1e-6)

    # --- 3) Adherencia + MEDAS-14 + Maroni (booleanos 0/1) ---
    out_adh = tmp_path / "adherencia"
    rc = cli.main(["lote", "adherencia", "--entrada", str(EJEMPLO_XLSX), "--salida", str(out_adh)])
    assert rc == 0
    res_a = json.loads(capsys.readouterr().out)
    assert res_a["tipo"] == "adherence" and res_a["n_units"] == 20 and res_a["n_output_rows"] == 40
    for fname in ("ingesta_por_unidad.csv", "diccionario.csv", "roles.yaml"):
        assert (out_adh / fname).read_bytes().replace(b"\r\n", b"\n") == (
            SALIDA_ESPERADA / "adherencia" / fname
        ).read_bytes().replace(b"\r\n", b"\n")

    df_a_in = pd.read_excel(EJEMPLO_XLSX, sheet_name="adherencia", dtype=str, keep_default_na=False)
    df_a_out = pd.read_csv(out_adh / "ingesta_por_unidad.csv", dtype={"unit_id": str, "momento": str})
    assert set(df_a_out["proteina_ok"].dropna().unique()) <= {0, 1}
    assert set(df_a_out["maroni_ok"].dropna().unique()) <= {0, 1}

    tmp_adh_json = tmp_path / "ind_adh.json"
    for row in df_a_out.to_dict(orient="records"):
        r = df_a_in[(df_a_in["unit_id"] == row["unit_id"]) & (df_a_in["momento"] == row["momento"])].iloc[0]
        medas_resp = {
            f: (str(r[f]).strip().lower() == "true" if f in lotes.MEDAS14_BOOL_FIELDS else float(r[f]))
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
        assert int(row["proteina_ok"]) == (1 if ref_adh["proteina_ok"] else 0)
        assert row["maroni_proteina_g"] == pytest.approx(ref_adh["maroni_proteina_g"], abs=1e-6)
        assert int(row["maroni_ok"]) == (1 if ref_adh["maroni_ok"] else 0)
        assert int(row["medas14"]) == int(ref_cli["medas14"]["puntuacion"])
        assert row["medas14_categoria"] == ref_cli["medas14"]["categoria"]


def test_c3_cabecera_con_espacio_y_ceros_izquierda_en_id_y_momento(tmp_path: Path) -> None:
    """Regresión bloqueante I0 #1: cabecera `'unit_id '` y `'momento '` preservan `'001'` y `'01'` como texto."""
    csv_sp = tmp_path / "cabecera_espacio.csv"
    csv_sp.write_text(
        "unit_id , momento ,dia,comida,alimento,gramos,estado\n"
        "001,01,1,D,avena,60,crudo\n"
        "001,01,1,C,pollo_pechuga,150,cocinado\n"
        "002,02,1,C,lentejas,200,cocinado\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "paquete"
    res = lotes.procesar_lote_encuestas(csv_sp, "diary", salida_dir=out_dir)
    assert "proteina_g_kg" not in res["columns"]
    csv_df = pd.read_csv(out_dir / "ingesta_por_unidad.csv", dtype=str)
    assert list(csv_df["unit_id"]) == ["001", "002"]
    assert list(csv_df["momento"]) == ["01", "02"]

    # También en .xlsx con cabecera con espacio y hoja con nombre numérico "2026"
    xlsx_sp = tmp_path / "cabecera_espacio.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "2026"
    ws.append(["unit_id ", "momento ", "dia", "comida", "alimento", "gramos", "estado"])
    ws.append(["001", "01", 1, "D", "avena", 60, "crudo"])
    ws.append(["002", "02", 1, "C", "lentejas", 200, "cocinado"])
    wb.save(xlsx_sp)
    wb.close()
    out_x = tmp_path / "paquete_xlsx"
    res_x = lotes.procesar_lote_encuestas(xlsx_sp, "diary", hoja="2026", salida_dir=out_x)
    assert res_x["entrada"]["hoja"] == "2026"
    x_df = pd.read_csv(out_x / "ingesta_por_unidad.csv", dtype=str)
    assert list(x_df["unit_id"]) == ["001", "002"] and list(x_df["momento"]) == ["01", "02"]

    # unit_id con espacios al principio/final se rechaza (nunca se recorta en silencio)
    ws_id = tmp_path / "espacio_en_id.csv"
    ws_id.write_text("unit_id,alimento,gramos\n 001 ,avena,60\n", encoding="utf-8")
    with pytest.raises(ValueError, match="espacios"):
        lotes.procesar_lote_encuestas(ws_id, "diary")

    # .xlsx con unit_id numérico emite aviso en manifest y bloquea con --estricto
    xlsx_num = tmp_path / "id_numerico.xlsx"
    wb2 = openpyxl.Workbook()
    ws2 = wb2.active
    assert ws2 is not None
    ws2.append(["unit_id", "alimento", "gramos"])
    ws2.append([1, "avena", 60])
    wb2.save(xlsx_num)
    wb2.close()
    res_num = lotes.procesar_lote_encuestas(xlsx_num, "diary", salida_dir=tmp_path / "out_num")
    assert any("número en .xlsx" in a for a in res_num["avisos"])
    with pytest.raises(ValueError, match="número en .xlsx"):
        lotes.procesar_lote_encuestas(xlsx_num, "diary", estricto=True)


def test_c3_duplicados_y_rechazadas_con_codigo_no_cero_dec_2201f47c(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Criterio 2 + DEC-2201f47c: duplicados (diario/FFQ/MEDAS) bloquean con filas exactas;
    un lote con filas rechazadas termina con código 3 aunque no haya `--estricto` (y 2 con `--estricto`)."""
    # 1) Duplicado en diario (mismo unit_id, momento, dia, comida, alimento) -> bloquea citando filas [2, 3]
    dup_diary = tmp_path / "dup_diary.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "momento": "T0", "dia": 1, "comida": "D", "alimento": "avena", "gramos": 50},
        {"unit_id": "SYN_1", "momento": "T0", "dia": 1, "comida": "D", "alimento": "avena", "gramos": 30},
    ]).to_csv(dup_diary, index=False)
    with pytest.raises(ValueError, match=r"duplicado en diario.*\[2, 3\]"):
        lotes.procesar_lote_encuestas(dup_diary, "diary")

    # 2) Duplicado en MEDAS-14 -> bloquea citando filas [2, 3]
    dup_medas = tmp_path / "dup_medas.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "momento": "T0", "aove_grasa_principal": True, "aove_cucharadas_dia": 4},
        {"unit_id": "SYN_1", "momento": "T0", "aove_grasa_principal": False, "aove_cucharadas_dia": 1},
    ]).to_csv(dup_medas, index=False)
    rc_dup = cli.main(["lote", "adherencia", "--entrada", str(dup_medas), "--salida", str(tmp_path / "dup_out")])
    assert rc_dup == lotes.EXIT_BLOCKED
    err_dup = capsys.readouterr().err
    assert "duplicado" in err_dup and "[2, 3]" in err_dup

    # 3) Campo inválido en FFQ SIN --estricto -> escribe CSV válido + manifest.json y sale con código 3 (DEC-2201f47c)
    bad_ffq = tmp_path / "bad_ffq.csv"
    pd.DataFrame([
        {"unit_id": "SYN_OK", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia", "peso_kg": 70},
        {"unit_id": "SYN_BAD", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "a_veces", "peso_kg": 70},
    ]).to_csv(bad_ffq, index=False)

    out_parcial = tmp_path / "bad_parcial"
    rc_p = cli.main(["lote", "encuesta", "--entrada", str(bad_ffq), "--salida", str(out_parcial)])
    assert rc_p == lotes.EXIT_PARTIAL_REJECTED
    cap_p = capsys.readouterr()
    assert "SYN_BAD" in cap_p.err and "a_veces" in cap_p.err
    out_json = json.loads(cap_p.out)
    assert "rows" not in out_json and out_json["exit_code"] == 3
    man_p = json.loads((out_parcial / "manifest.json").read_text(encoding="utf-8"))
    assert man_p["estado"] == "parcial_con_rechazos" and man_p["n_units"] == 1
    assert man_p["filas_rechazadas"][0]["fila"] == 3 and man_p["filas_rechazadas"][0]["campo"] == "frecuencia"

    # Con --estricto: escribe manifest.json y sale con código 2
    out_estricto = tmp_path / "bad_estricto"
    rc_e = cli.main(["lote", "encuesta", "--entrada", str(bad_ffq), "--salida", str(out_estricto), "--estricto"])
    assert rc_e == lotes.EXIT_BLOCKED
    assert "SYN_BAD" in capsys.readouterr().err
    assert len(json.loads((out_estricto / "manifest.json").read_text(encoding="utf-8"))["filas_rechazadas"]) == 1

    # 4) Sin filas válidas en directorio que tenía un CSV previo: borra el CSV obsoleto
    stale_dir = tmp_path / "stale_dir"
    stale_dir.mkdir()
    stale_csv = stale_dir / "ingesta_por_unidad.csv"
    stale_csv.write_text("unit_id,energia_kcal\nOLD,999\n", encoding="utf-8")
    all_bad = tmp_path / "all_bad.csv"
    pd.DataFrame([
        {"unit_id": "SYN_BAD", "alimento": "aove", "racion_g": 10, "frecuencia": "invalida"},
    ]).to_csv(all_bad, index=False)
    with pytest.raises(lotes.LoteRechazadoError):
        lotes.procesar_lote_encuestas(all_bad, "ffq", salida_dir=stale_dir)
    assert not stale_csv.exists()
    assert (stale_dir / "manifest.json").is_file()


def test_adherencia_sin_peso_ni_brazo_ni_proteinas_no_inventa_supuestos(tmp_path: Path) -> None:
    """Conviene I0: sin peso ni brazo no asume 70 kg ni mediterranea; sin proteínas, adherencia_clase vacía."""
    csv_in = tmp_path / "adh_parcial.csv"
    pd.DataFrame([
        {
            "unit_id": "SYN_SIN_PESO", "brazo": "mediterranea", "peso_kg": "",
            "proteina_d1_g": 75, "nuu_g_dia": 10.0, "medas14_puntos": 11,
        },
        {
            "unit_id": "SYN_SOLO_MEDAS", "brazo": "", "peso_kg": "",
            "proteina_d1_g": "", "nuu_g_dia": "", "medas14_puntos": 10,
        },
    ]).to_csv(csv_in, index=False)
    out_dir = tmp_path / "adh_out"
    res = lotes.procesar_lote_encuestas(csv_in, "adherence", salida_dir=out_dir)
    assert any("sin peso_kg" in a for a in res["avisos"])
    df_out = pd.read_csv(out_dir / "ingesta_por_unidad.csv", dtype={"unit_id": str})
    r1 = df_out[df_out["unit_id"] == "SYN_SIN_PESO"].iloc[0]
    assert pd.isna(r1["proteina_media_g_kg"]) and pd.isna(r1["proteina_ok"]) and pd.isna(r1["maroni_proteina_g"])
    assert pd.isna(r1["adherencia_clase"]) and int(r1["medas14"]) == 11
    r2 = df_out[df_out["unit_id"] == "SYN_SOLO_MEDAS"].iloc[0]
    assert pd.isna(r2["brazo"]) and pd.isna(r2["adherencia_clase"]) and int(r2["medas14"]) == 10


def test_prefijo_para_multiples_encuestas_y_ffq_8_semanas(tmp_path: Path) -> None:
    """Bloqueante I0 #2: `--prefijo` prefija el CSV y las columnas de medida, manteniendo `unit_id` y `momento`."""
    rows = [
        {"unit_id": "SYN_A", "visit": "V1", "alimento": "aove", "racion_g": 10, "frecuencia": "4-6/dia", "peso_kg": 75},
        {"unit_id": "SYN_A", "visit": "V1", "alimento": "lentejas", "racion_g": 200, "frecuencia": "2-4/sem", "peso_kg": 75},
    ]
    csv_in = tmp_path / "ffq_sintetico.csv"
    pd.DataFrame(rows).to_csv(csv_in, index=False)
    out_dir = tmp_path / "out_ffq"

    res = lotes.procesar_lote_encuestas(csv_in, "ffq", salida_dir=out_dir, ventana="8_semanas", prefijo="ffq")
    assert (out_dir / "ffq_ingesta_por_unidad.csv").is_file()
    assert res["columns"][:2] == ["unit_id", "momento"]
    assert "ffq_energia_kcal" in res["columns"] and "ffq_leu_mg" in res["columns"]
    assert any("8 semanas" in a for a in res["avisos"])
    roles_txt = (out_dir / "roles.yaml").read_text(encoding="utf-8")
    assert "  unit_id: unit_id" in roles_txt
    assert "  momento: design:time" in roles_txt
    assert "  ffq_energia_kcal: clinical:covariate" in roles_txt

    comp = composicion.cargar()
    ref = encuestas.calcular_ffq_predimed(rows, comp, peso_kg=75.0, ventana="8_semanas")["media"]
    df_out = pd.read_csv(out_dir / "ffq_ingesta_por_unidad.csv", dtype={"unit_id": str, "momento": str})
    assert df_out.iloc[0]["ffq_energia_kcal"] == pytest.approx(ref["kcal"], abs=1e-6)
    assert df_out.iloc[0]["ffq_leu_mg"] == pytest.approx(ref["leu"], abs=1e-6)


def test_c4_cli_y_mcp_survey_batch_sandbox_hijos_y_sin_rows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """C4 + seguridad I0: MCP no expone `rows`, confina lectura/escritura y bloquea symlinks en ficheros hijos."""
    allowed = tmp_path / "allowed"
    secret = tmp_path / "secret"
    allowed.mkdir()
    secret.mkdir()
    in_csv = allowed / "in_ffq.csv"
    pd.DataFrame([
        {"unit_id": "SYN_10", "alimento": "aove", "racion_g": 10, "frecuencia": "4-6/dia", "peso_kg": 70},
        {"unit_id": "SYN_11", "alimento": "pollo_pechuga", "racion_g": 150, "frecuencia": "2-4/sem", "peso_kg": 65},
    ]).to_csv(in_csv, index=False)

    # Plantar un symlink escapista como hijo dentro de output_dir
    out_evil = allowed / "evil_bundle"
    out_evil.mkdir()
    os.symlink(secret / "pwn.csv", out_evil / "ingesta_por_unidad.csv")

    sb = PathSandbox.from_args(read_roots=[str(allowed)], write_roots=[str(allowed)])
    out_ok = allowed / "ok_bundle"
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "nutricraft_survey_batch",
                "arguments": {"input_path": str(in_csv), "tipo": "encuesta", "output_dir": str(out_ok)},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "nutricraft_survey_batch",
                "arguments": {"input_path": str(in_csv), "tipo": "encuesta", "output_dir": str(out_evil)},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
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
    assert "rows" not in payload
    assert (out_ok / "ingesta_por_unidad.csv").is_file()
    assert lines[2]["result"]["isError"] is True
    assert "escapes allowed roots" in lines[2]["result"]["content"][0]["text"]
    assert not (secret / "pwn.csv").exists()
    assert lines[3]["result"]["isError"] is True
    assert "outside allowed roots" in lines[3]["result"]["content"][0]["text"]


# ---------------------------------------------------------------------------
# Revisión I0b (segunda ronda) · Bloque C
# ---------------------------------------------------------------------------

_MEDAS_COMPLETO = {
    "aove_grasa_principal": True, "aove_cucharadas_dia": 4, "verdura_raciones_dia": 2, "fruta_raciones_dia": 3,
    "carne_roja_raciones_dia": 0, "mantequilla_raciones_dia": 0, "bebidas_azucaradas_dia": 0,
    "vino_copas_semana": 7, "legumbres_raciones_semana": 3, "pescado_marisco_semana": 3,
    "bolleria_comercial_semana": 0, "frutos_secos_semana": 3, "prefiere_ave_sobre_roja": True,
    "sofrito_semana": 2,
}


def test_i0b_medas14_item_vacio_deja_puntuacion_vacia_y_avisa_por_participante(tmp_path: Path) -> None:
    """Conviene I0b: un ítem MEDAS-14 vacío NO cuenta como «no cumple»: `medas14` queda vacío y avisa."""
    filas = [
        {"unit_id": "SYN_OK", "peso_kg": 70, "nuu_g_dia": 8.0, **_MEDAS_COMPLETO},
        {"unit_id": "SYN_HUECO", "peso_kg": 70, "nuu_g_dia": 8.0, **{**_MEDAS_COMPLETO, "fruta_raciones_dia": ""}},
    ]
    csv_in = tmp_path / "medas.csv"
    pd.DataFrame(filas).to_csv(csv_in, index=False)
    for modo_tipo in ("medas14", "adherence"):
        out_dir = tmp_path / f"out_{modo_tipo}"
        res = lotes.procesar_lote_encuestas(csv_in, modo_tipo, salida_dir=out_dir)
        df_out = pd.read_csv(out_dir / "ingesta_por_unidad.csv", dtype={"unit_id": str})
        ok = df_out[df_out["unit_id"] == "SYN_OK"].iloc[0]
        hueco = df_out[df_out["unit_id"] == "SYN_HUECO"].iloc[0]
        assert int(ok["medas14"]) == 14
        assert pd.isna(hueco["medas14"]), modo_tipo
        assert pd.isna(hueco["medas14_categoria"]), modo_tipo
        assert any("SYN_HUECO" in a and "fruta_raciones_dia" in a for a in res["avisos"]), res["avisos"]
        assert not any("SYN_OK" in a and "MEDAS" in a for a in res["avisos"])


def test_i0b_enteros_con_vacios_se_escriben_sin_decimales(tmp_path: Path) -> None:
    """Conviene I0b: con algún vacío en la columna, `proteina_ok`/`maroni_ok`/`medas14` no salen como «1.0»."""
    csv_in = tmp_path / "adh.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "brazo": "mediterranea", "peso_kg": 70, "proteina_d1_g": 70, "kcal_d1": 2000,
         "nuu_g_dia": 8.0, "medas14_puntos": 9},
        {"unit_id": "SYN_2", "brazo": "", "peso_kg": "", "proteina_d1_g": "", "kcal_d1": "",
         "nuu_g_dia": "", "medas14_puntos": 10},
    ]).to_csv(csv_in, index=False)
    out_dir = tmp_path / "out"
    lotes.procesar_lote_encuestas(csv_in, "adherence", salida_dir=out_dir)
    lineas = (out_dir / "ingesta_por_unidad.csv").read_text(encoding="utf-8").splitlines()
    cab = lineas[0].split(",")
    fila1 = dict(zip(cab, lineas[1].split(","), strict=True))
    fila2 = dict(zip(cab, lineas[2].split(","), strict=True))
    assert fila1["medas14"] == "9" and fila2["medas14"] == "10"
    assert fila1["proteina_ok"] in ("0", "1") and fila2["proteina_ok"] == ""
    assert fila1["maroni_ok"] in ("0", "1") and fila2["maroni_ok"] == ""


def test_i0b_run_cmd_survey_batch_propaga_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Conviene I0b: `run --cmd survey.batch=…` devuelve 3 (parcial) y 2 (bloqueado), no 0."""
    csv_in = tmp_path / "ffq.csv"
    pd.DataFrame([
        {"unit_id": "SYN_OK", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia", "peso_kg": 70},
        {"unit_id": "SYN_BAD", "alimento": "aove", "racion_g": 10, "frecuencia": "a_veces", "peso_kg": 70},
    ]).to_csv(csv_in, index=False)
    roots = ["--automation-read-root", str(tmp_path), "--automation-write-root", str(tmp_path)]
    spec = "survey.batch=" + json.dumps(
        {"input_path": str(csv_in), "tipo": "ffq", "output_dir": str(tmp_path / "o1")}
    )
    rc = cli.main(["run", *roots, "--cmd", spec])
    assert rc == lotes.EXIT_PARTIAL_REJECTED
    assert json.loads(capsys.readouterr().out)["exit_code"] == 3
    spec_estricto = "survey.batch=" + json.dumps({"input_path": str(csv_in), "tipo": "ffq", "estricto": True})
    rc2 = cli.main(["run", *roots, "--cmd", spec_estricto])
    assert rc2 == lotes.EXIT_BLOCKED


def _mcp_llamar(tmp_path: Path, args: dict[str, object]) -> tuple[list[dict[str, object]], dict[str, object]]:
    sb = PathSandbox.from_args(read_roots=[str(tmp_path)], write_roots=[str(tmp_path)])
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "nutricraft_survey_batch", "arguments": args}},
    ]
    out_buf = io.BytesIO()
    mcp.serve_stdio(sb, io.BytesIO("".join(json.dumps(r) + "\n" for r in reqs).encode()), out_buf)
    lines = [json.loads(x) for x in out_buf.getvalue().decode().splitlines() if x.strip()]
    return lines[0]["result"]["tools"], lines[1]["result"]


def test_i0b_mcp_bloqueo_devuelve_exit_code_2_manifest_path_y_sin_valor(tmp_path: Path) -> None:
    """Conviene I0b + menor: el error MCP de bloqueo trae exit_code 2 y manifest_path; sin `valor` crudo;
    la herramienta documenta exit_code/estado."""
    in_csv = tmp_path / "bad.csv"
    pd.DataFrame([
        {"unit_id": "SYN_BAD", "alimento": "aove", "racion_g": 10, "frecuencia": "SECRETO_XYZ"},
    ]).to_csv(in_csv, index=False)
    tools, res = _mcp_llamar(
        tmp_path, {"input_path": str(in_csv), "tipo": "ffq", "output_dir": str(tmp_path / "o")}
    )
    tool = next(t for t in tools if t["name"] == "nutricraft_survey_batch")
    assert "exit_code" in tool["description"] and "estado" in tool["description"]
    assert res["isError"] is True
    payload = json.loads(res["content"][0]["text"])
    assert payload["exit_code"] == 2
    assert payload["manifest_path"] and Path(payload["manifest_path"]).is_file()
    assert payload["filas_rechazadas"] and "valor" not in payload["filas_rechazadas"][0]


def test_i0b_mcp_parcial_no_devuelve_valor_en_filas_rechazadas(tmp_path: Path) -> None:
    in_csv = tmp_path / "parcial.csv"
    pd.DataFrame([
        {"unit_id": "SYN_OK", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia"},
        {"unit_id": "SYN_BAD", "alimento": "aove", "racion_g": 10, "frecuencia": "SECRETO_XYZ"},
    ]).to_csv(in_csv, index=False)
    _, res = _mcp_llamar(
        tmp_path, {"input_path": str(in_csv), "tipo": "ffq", "output_dir": str(tmp_path / "o")}
    )
    assert res["isError"] is False
    payload = json.loads(res["content"][0]["text"])
    assert payload["exit_code"] == 3 and payload["estado"] == "parcial_con_rechazos"
    assert "valor" not in payload["filas_rechazadas"][0]


def test_i0b_cabeceras_duplicadas_tras_limpiar_espacios_error_claro(tmp_path: Path) -> None:
    csv_in = tmp_path / "dup_cab.csv"
    csv_in.write_text("unit_id,alimento,gramos,gramos \nSYN_1,avena,50,60\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"[Cc]abeceras duplicadas.*gramos"):
        lotes.procesar_lote_encuestas(csv_in, "diary")
    xlsx_in = tmp_path / "dup_cab.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["unit_id", "alimento", "gramos", " gramos"])
    ws.append(["SYN_1", "avena", 50, 60])
    wb.save(xlsx_in)
    wb.close()
    with pytest.raises(ValueError, match=r"[Cc]abeceras duplicadas.*gramos"):
        lotes.procesar_lote_encuestas(xlsx_in, "diary")


def test_i0b_csv_con_bom_utf8_sig_se_lee(tmp_path: Path) -> None:
    csv_in = tmp_path / "bom.csv"
    csv_in.write_bytes("unit_id,alimento,gramos\n001,avena,50\n".encode("utf-8-sig"))
    out_dir = tmp_path / "out"
    res = lotes.procesar_lote_encuestas(csv_in, "diary", salida_dir=out_dir)
    assert res["columns"][0] == "unit_id"
    assert list(pd.read_csv(out_dir / "ingesta_por_unidad.csv", dtype=str)["unit_id"]) == ["001"]
    tsv_in = tmp_path / "bom.tsv"
    tsv_in.write_bytes("unit_id\talimento\tgramos\n002\tavena\t50\n".encode("utf-8-sig"))
    res_t = lotes.procesar_lote_encuestas(tsv_in, "diary")
    assert res_t["columns"][0] == "unit_id"


def test_i0b_fila_en_csv_cuenta_lineas_en_blanco(tmp_path: Path) -> None:
    csv_in = tmp_path / "blancos.csv"
    csv_in.write_text("unit_id,alimento,gramos\nSYN_1,avena,50\n\nSYN_2,avena,xx\n", encoding="utf-8")
    res = lotes.procesar_lote_encuestas(csv_in, "diary", salida_dir=tmp_path / "o")
    assert res["filas_rechazadas"][0]["fila"] == 4  # línea física real del fichero


def test_i0b_dia_se_compara_numericamente_en_duplicados_diario(tmp_path: Path) -> None:
    csv_in = tmp_path / "dia.csv"
    csv_in.write_text(
        "unit_id,dia,comida,alimento,gramos\nSYN_1,1,D,avena,50\nSYN_1,01,D,avena,30\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match=r"duplicado en diario.*\[2, 3\]"):
        lotes.procesar_lote_encuestas(csv_in, "diary")


def test_i0b_medas14_categoria_desde_puntos_sin_proteinas(tmp_path: Path) -> None:
    csv_in = tmp_path / "puntos.csv"
    pd.DataFrame([
        {"unit_id": "SYN_A", "peso_kg": "", "nuu_g_dia": "", "proteina_d1_g": "", "medas14_puntos": 10},
        {"unit_id": "SYN_B", "peso_kg": "", "nuu_g_dia": "", "proteina_d1_g": "", "medas14_puntos": 8},
        {"unit_id": "SYN_C", "peso_kg": "", "nuu_g_dia": "", "proteina_d1_g": "", "medas14_puntos": 3},
    ]).to_csv(csv_in, index=False)
    out_dir = tmp_path / "o"
    lotes.procesar_lote_encuestas(csv_in, "adherence", salida_dir=out_dir)
    df_out = pd.read_csv(out_dir / "ingesta_por_unidad.csv", dtype={"unit_id": str}).set_index("unit_id")
    assert df_out.loc["SYN_A", "medas14_categoria"] == "adherente"
    assert df_out.loc["SYN_B", "medas14_categoria"] == "parcial"
    assert df_out.loc["SYN_C", "medas14_categoria"] == "no_adherente"


def test_i0b_roles_yaml_tipo_encuesta_ignore_y_contrato_documenta_codigos(tmp_path: Path) -> None:
    csv_in = tmp_path / "ffq.csv"
    pd.DataFrame([
        {"unit_id": "SYN_1", "momento": "T0", "alimento": "aove", "racion_g": 10, "frecuencia": "2-3/dia"},
    ]).to_csv(csv_in, index=False)
    out_dir = tmp_path / "o"
    res = lotes.procesar_lote_encuestas(csv_in, "ffq", salida_dir=out_dir, prefijo="ffq")
    roles = (out_dir / "roles.yaml").read_text(encoding="utf-8")
    assert "  ffq_tipo_encuesta: ignore" in roles
    assert "  ffq_energia_kcal: clinical:covariate" in roles
    contrato = res["oa_import_contract"]
    assert contrato["prefijo"] == "ffq"
    assert set(contrato["exit_codes"]) == {"0", "2", "3"}
    assert contrato["design_reserved_columns"] == ["unit_id", "momento"]
