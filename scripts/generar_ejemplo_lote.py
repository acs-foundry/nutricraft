"""Genera el conjunto sintético reproducible de ejemplo para H-002 (C5).

Crea `examples/lote_sintetico.xlsx` con 20 participantes 100 % inventados (`syn-U001`..`syn-U020`)
en 2 momentos (`T0`, `T1`) y 3 hojas (`diario`, `ffq`, `adherencia`), junto con sus salidas
esperadas en `examples/salida_esperada/{diario,ffq,adherencia}/`.

Uso:
    python scripts/generar_ejemplo_lote.py [--base-dir .]
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import os
import random
import zipfile
from pathlib import Path

import openpyxl
import pandas as pd

from nutricraft import lotes

_FIXED_DT = dt.datetime(2026, 12, 10, 0, 0, 0)
_FIXED_ZIP_TIME = (2026, 12, 10, 0, 0, 0)


def _write_deterministic_xlsx(xlsx_path: Path, sheets: list[tuple[str, pd.DataFrame]]) -> None:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets:
            df.to_excel(xw, index=False, sheet_name=name)
    buf.seek(0)
    wb = openpyxl.load_workbook(buf)
    wb.properties.creator = "NutriCraft"
    wb.properties.lastModifiedBy = "NutriCraft"
    wb.properties.created = _FIXED_DT
    wb.properties.modified = _FIXED_DT
    wb_buf = io.BytesIO()
    wb.save(wb_buf)
    wb.close()
    wb_buf.seek(0)
    out_buf = io.BytesIO()
    with zipfile.ZipFile(wb_buf, "r") as zin, zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in sorted(zin.infolist(), key=lambda item: item.filename):
            data = zin.read(info.filename)
            if info.filename == "docProps/core.xml":
                data = (
                    b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                    b'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                    b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                    b'<dc:creator>NutriCraft</dc:creator>'
                    b'<dcterms:created xsi:type="dcterms:W3CDTF">2026-12-10T00:00:00Z</dcterms:created>'
                    b'<dcterms:modified xsi:type="dcterms:W3CDTF">2026-12-10T00:00:00Z</dcterms:modified>'
                    b'<cp:lastModifiedBy>NutriCraft</cp:lastModifiedBy></cp:coreProperties>'
                )
            new_info = zipfile.ZipInfo(filename=info.filename, date_time=_FIXED_ZIP_TIME)
            new_info.compress_type = zipfile.ZIP_DEFLATED
            new_info.external_attr = 0o644 << 16
            zout.writestr(new_info, data)
    xlsx_path.write_bytes(out_buf.getvalue())


def _build_synthetic_sheets() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = random.Random(20261210)
    desayunos = [
        [("avena", 50, "crudo"), ("leche_semi", 200, "crudo"), ("nueces", 20, "crudo")],
        [("pan_integral", 60, "crudo"), ("aove", 10, "crudo"), ("tomate", 80, "crudo"), ("yogur_griego", 125, "crudo")],
        [("avena", 60, "crudo"), ("yogur_griego", 150, "crudo"), ("manzana", 150, "crudo"), ("almendras", 25, "crudo")],
    ]
    comidas_med = [
        [("lentejas", 200, "cocinado"), ("arroz_integral", 120, "cocinado"), ("tomate", 120, "crudo"), ("aove", 15, "crudo")],
        [("garbanzos", 180, "cocinado"), ("merluza", 150, "cocinado"), ("brocoli", 150, "cocinado"), ("aove", 15, "crudo")],
        [("pasta_integral", 160, "cocinado"), ("pollo_pechuga", 130, "cocinado"), ("lechuga", 80, "crudo"), ("aove", 12, "crudo")],
    ]
    comidas_hp = [
        [("pollo_pechuga", 200, "cocinado"), ("arroz_integral", 150, "cocinado"), ("brocoli", 150, "cocinado"), ("aove", 12, "crudo")],
        [("salmon", 180, "cocinado"), ("patata", 180, "cocinado"), ("espinacas", 150, "cocinado"), ("aove", 10, "crudo")],
        [("pavo_pechuga", 200, "cocinado"), ("lentejas", 180, "cocinado"), ("tomate", 120, "crudo"), ("aove", 10, "crudo")],
    ]
    cenas_med = [
        [("merluza", 140, "cocinado"), ("patata", 150, "cocinado"), ("lechuga", 80, "crudo"), ("aove", 10, "crudo")],
        [("huevo", 120, "crudo"), ("espinacas", 150, "cocinado"), ("pan_integral", 40, "crudo"), ("aove", 10, "crudo")],
        [("tofu", 140, "crudo"), ("brocoli", 160, "cocinado"), ("naranja", 180, "crudo"), ("aove", 10, "crudo")],
    ]
    cenas_hp = [
        [("ternera_magra", 170, "cocinado"), ("tomate", 120, "crudo"), ("pan_integral", 50, "crudo"), ("aove", 10, "crudo")],
        [("sardinas", 160, "cocinado"), ("queso_fresco", 80, "crudo"), ("lechuga", 80, "crudo"), ("aove", 10, "crudo")],
        [("huevo", 120, "crudo"), ("proteina_suero", 30, "crudo"), ("platano", 120, "crudo"), ("yogur_griego", 125, "crudo")],
    ]

    ffq_items = [
        ("aove", 10.0, "crudo", ("4-6/dia", "2-3/dia", "1/dia")),
        ("pan_integral", 60.0, "crudo", ("1/dia", "2-3/dia", "5-6/sem")),
        ("lentejas", 200.0, "cocinado", ("2-4/sem", "1/sem", "5-6/sem")),
        ("pollo_pechuga", 150.0, "cocinado", ("2-4/sem", "5-6/sem", "1/dia")),
        ("merluza", 150.0, "cocinado", ("2-4/sem", "1/sem", "5-6/sem")),
        ("salmon", 130.0, "cocinado", ("1/sem", "2-4/sem", "1-3/mes")),
        ("huevo", 60.0, "crudo", ("2-4/sem", "5-6/sem", "1/dia")),
        ("yogur_griego", 125.0, "crudo", ("1/dia", "5-6/sem", "2-3/dia")),
        ("tomate", 150.0, "crudo", ("1/dia", "2-3/dia", "5-6/sem")),
        ("manzana", 150.0, "crudo", ("1/dia", "2-3/dia", "5-6/sem")),
        ("nueces", 30.0, "crudo", ("2-4/sem", "5-6/sem", "1/dia")),
        ("proteina_suero", 30.0, "crudo", ("nunca", "1-3/mes", "1/dia")),
    ]

    diary_rows: list[dict[str, object]] = []
    ffq_rows: list[dict[str, object]] = []
    adh_rows: list[dict[str, object]] = []

    for i in range(1, 21):
        uid = f"syn-U{i:03d}"
        brazo = "mediterranea" if (i % 2 == 1) else "hiperproteica"
        peso_base = round(56.0 + (i * 1.9) + rng.uniform(-1.5, 1.5), 1)

        for m_idx, momento in enumerate(("T0", "T1")):
            peso = round(peso_base + (0.0 if m_idx == 0 else rng.uniform(-1.2, 0.8)), 1)
            scale = 1.0 + (0.05 if (brazo == "hiperproteica" and m_idx == 1) else (-0.03 if m_idx == 1 else 0.0))

            # --- Hoja 1: registro de 3 días ---
            for dia in (1, 2, 3):
                des = desayunos[(i + dia + m_idx) % len(desayunos)]
                com_pool = comidas_med if brazo == "mediterranea" else comidas_hp
                cen_pool = cenas_med if brazo == "mediterranea" else cenas_hp
                com = com_pool[(i + dia + m_idx) % len(com_pool)]
                cen = cen_pool[(i + dia + m_idx) % len(cen_pool)]
                for meal_code, items in (("D", des), ("C", com), ("X", cen)):
                    for al, g_base, estado in items:
                        g_val = round(g_base * scale * (0.95 + 0.02 * ((i + dia) % 6)), 1)
                        diary_rows.append(
                            {
                                "unit_id": uid,
                                "momento": momento,
                                "dia": dia,
                                "comida": meal_code,
                                "alimento": al,
                                "gramos": g_val,
                                "unidad": "g",
                                "estado": estado,
                                "peso_kg": peso,
                            }
                        )

            # --- Hoja 2: FFQ PREDIMED-Plus ---
            for j, (al, rac, est, freqs) in enumerate(ffq_items):
                if al == "proteina_suero":
                    freq = "1/dia" if (brazo == "hiperproteica" and m_idx == 1) else ("1-3/mes" if i % 5 == 0 else "nunca")
                elif al == "aove" and i == 1 and m_idx == 1:
                    freq = ">6/dia"
                else:
                    freq = freqs[(i + j + m_idx) % len(freqs)]
                ffq_rows.append(
                    {
                        "unit_id": uid,
                        "momento": momento,
                        "alimento": al,
                        "racion_g": rac,
                        "frecuencia": freq,
                        "estado": est,
                        "peso_kg": peso,
                    }
                )

            # --- Hoja 3: Adherencia (MEDAS-14 + proteínas 3d + Maroni NUU 24h) ---
            # Variamos adherente / parcial / no_adherente de forma reproducible
            tier = (i + m_idx) % 4  # 0,1 -> adherente; 2 -> parcial; 3 -> baja
            target_gkg = 1.05 if brazo == "mediterranea" else 2.05
            if tier == 3:
                target_gkg = 0.65 if brazo == "mediterranea" else 1.15
            elif tier == 2:
                target_gkg = 0.90 if brazo == "mediterranea" else 1.75
            p1 = round(peso * target_gkg * 0.98, 1)
            p2 = round(peso * target_gkg * 1.02, 1)
            p3 = round(peso * target_gkg * 1.00, 1)
            kcal_base = round(peso * (29.0 if brazo == "mediterranea" else 33.0), 0)
            p_mean = (p1 + p2 + p3) / 3.0
            nuu = round(max(2.0, (p_mean / 6.25) - 0.031 * peso + (0.3 if tier < 3 else 2.4)), 2)

            high_med = tier in (0, 1)
            mid_med = tier == 2
            adh_rows.append(
                {
                    "unit_id": uid,
                    "momento": momento,
                    "brazo": brazo,
                    "peso_kg": peso,
                    "proteina_d1_g": p1,
                    "proteina_d2_g": p2,
                    "proteina_d3_g": p3,
                    "kcal_d1": kcal_base,
                    "kcal_d2": kcal_base + 50,
                    "kcal_d3": kcal_base - 40,
                    "nuu_g_dia": nuu,
                    "aove_grasa_principal": bool(high_med or mid_med),
                    "aove_cucharadas_dia": 4.5 if high_med else (3.0 if mid_med else 1.5),
                    "verdura_raciones_dia": 2.5 if high_med else (2.0 if mid_med else 1.0),
                    "fruta_raciones_dia": 3.0 if high_med else (2.0 if mid_med else 1.0),
                    "carne_roja_raciones_dia": 0.4 if high_med else (0.8 if mid_med else 1.8),
                    "mantequilla_raciones_dia": 0.0 if (high_med or mid_med) else 1.5,
                    "bebidas_azucaradas_dia": 0.0 if (high_med or mid_med) else 2.0,
                    "vino_copas_semana": 7.0 if (high_med and i % 3 == 0) else 0.0,
                    "legumbres_raciones_semana": 3.5 if high_med else (3.0 if mid_med else 1.0),
                    "pescado_marisco_semana": 3.5 if high_med else (2.0 if mid_med else 1.0),
                    "bolleria_comercial_semana": 1.0 if (high_med or mid_med) else 4.0,
                    "frutos_secos_semana": 3.5 if high_med else (2.0 if mid_med else 0.5),
                    "prefiere_ave_sobre_roja": bool(high_med or mid_med),
                    "sofrito_semana": 2.5 if high_med else (2.0 if mid_med else 0.5),
                }
            )

    return pd.DataFrame(diary_rows), pd.DataFrame(ffq_rows), pd.DataFrame(adh_rows)


def generar_ejemplos(base_dir: Path) -> None:
    prev_cwd = Path.cwd()
    base_dir = base_dir.resolve()
    ex_dir = base_dir / "examples"
    ex_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = ex_dir / "lote_sintetico.xlsx"

    df_diary, df_ffq, df_adh = _build_synthetic_sheets()
    _write_deterministic_xlsx(xlsx_path, [("diario", df_diary), ("ffq", df_ffq), ("adherencia", df_adh)])

    os.chdir(base_dir)
    try:
        out_base = Path("examples") / "salida_esperada"
        lotes.procesar_lote_encuestas(
            Path("examples") / "lote_sintetico.xlsx",
            "encuesta",
            hoja="diario",
            salida_dir=out_base / "diario",
        )
        lotes.procesar_lote_encuestas(
            Path("examples") / "lote_sintetico.xlsx",
            "encuesta",
            hoja="ffq",
            salida_dir=out_base / "ffq",
        )
        lotes.procesar_lote_encuestas(
            Path("examples") / "lote_sintetico.xlsx",
            "adherencia_auto",
            hoja="adherencia",
            salida_dir=out_base / "adherencia",
        )
    finally:
        os.chdir(prev_cwd)


def main() -> None:
    ap = argparse.ArgumentParser(description="Genera examples/lote_sintetico.xlsx y examples/salida_esperada/")
    ap.add_argument("--base-dir", type=Path, default=Path("."))
    args = ap.parse_args()
    generar_ejemplos(args.base_dir)
    print(f"Generado correctamente en {args.base_dir.resolve() / 'examples'}")


if __name__ == "__main__":
    main()
