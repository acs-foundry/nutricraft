"""Verificación reproducible de integración NutriCraft → Omics-analyst (`oa import ... --roles`).

Crea un proyecto `oa` sintético temporal con un bloque ómico y diseño (`paciente`, `visita`),
ejecuta `nutricraft-cli lote` sobre las tres hojas de `examples/lote_sintetico.xlsx` (`diario`,
`ffq` y `adherencia`) usando `--prefijo` para evitar colisión de nombres de fichero y columnas,
importa **las tres tablas en el mismo proyecto `oa`** con sus respectivos `roles.yaml`, ejecuta
`oa validate` y comprueba que `data/clinical.parquet` contiene las 40 muestras y todas las columnas
sin valores faltantes.

Uso:
    OA_PYTHON=<venv_oa>/bin/python R_LIBS=<rlib>:<fw_r_lib> \
      python scripts/verificar_oa_import_lotes.py [--oa-src <ruta_oa_src>]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
EJEMPLO_XLSX = REPO_ROOT / "examples" / "lote_sintetico.xlsx"


def _run(cmd: list[str], env: dict[str, str], label: str) -> str:
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"[{label}] falló (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return proc.stdout


def main() -> int:
    ap = argparse.ArgumentParser(description="Verifica oa import de diario + ffq + adherencia en el mismo proyecto oa.")
    ap.add_argument("--oa-python", default=os.environ.get("OA_PYTHON", sys.executable))
    ap.add_argument("--oa-src", default=os.environ.get("OA_SRC", ""))
    ap.add_argument("--r-libs", default=os.environ.get("R_LIBS", ""))
    args = ap.parse_args()

    nutri_env = os.environ.copy()
    nutri_env["PYTHONPATH"] = str(REPO_ROOT / "src") + (
        os.pathsep + nutri_env["PYTHONPATH"] if nutri_env.get("PYTHONPATH") else ""
    )
    oa_env = os.environ.copy()
    if args.oa_src:
        oa_env["PYTHONPATH"] = args.oa_src
    if args.r_libs:
        oa_env["R_LIBS"] = args.r_libs

    with tempfile.TemporaryDirectory(prefix="nutri_oa_3tables_") as td:
        tmp = Path(td)
        proj = tmp / "proj_3tablas"

        # 1) Base ómica + diseño (paciente -> design:pairing, visita -> design:time; NO llamarla unit_id)
        omics_rows = []
        for i in range(1, 21):
            uid = f"syn-U{i:03d}"
            grp = "mediterranea" if i % 2 == 1 else "hiperproteica"
            for t in ("T0", "T1"):
                omics_rows.append(
                    {
                        "sample_id": f"S_{uid}_{t}",
                        "paciente": uid,
                        "visita": t,
                        "group": grp,
                        "prot:P00001": 10.0 + i * 0.2,
                        "prot:P00002": 12.5 + (1.0 if t == "T1" else 0.0),
                        "prot:P00003": 8.4 + i * 0.1,
                    }
                )
        omics_csv = tmp / "omics_base.csv"
        pd.DataFrame(omics_rows).to_csv(omics_csv, index=False)

        _run([args.oa_python, "-m", "oa", "init", str(proj), "--organismo", "human", "--sensibilidad", "internal"], oa_env, "oa init")
        _run([args.oa_python, "-m", "oa", "import", str(proj), str(omics_csv), "--capa", "proteomica", "--formato", "mixed"], oa_env, "oa import omics")
        _run([args.oa_python, "-m", "oa", "roles", str(proj), "--confirmar"], oa_env, "oa roles --confirmar")

        # 2) Generar los 3 paquetes de NutriCraft con --prefijo (diario, ffq, adherencia)
        specs = [
            ("encuesta", "diario", "diario"),
            ("encuesta", "ffq", "ffq"),
            ("adherencia", "adherencia", "adherencia"),
        ]
        for modo, hoja, pref in specs:
            out_dir = tmp / f"lote_{pref}"
            _run(
                [
                    sys.executable, "-m", "nutricraft", "lote", modo,
                    "--entrada", str(EJEMPLO_XLSX),
                    "--hoja", hoja,
                    "--prefijo", pref,
                    "--salida", str(out_dir),
                ],
                nutri_env,
                f"nutricraft lote {pref}",
            )
            csv_file = out_dir / f"{pref}_ingesta_por_unidad.csv"
            roles_file = out_dir / "roles.yaml"
            _run(
                [
                    args.oa_python, "-m", "oa", "import", str(proj), str(csv_file),
                    "--capa", "clinica", "--formato", "mixed", "--roles", str(roles_file),
                ],
                oa_env,
                f"oa import {pref}",
            )

        val_out = _run([args.oa_python, "-m", "oa", "validate", str(proj)], oa_env, "oa validate")
        r_check = _run(
            [
                "Rscript", "-e",
                f'cl <- as.data.frame(nanoparquet::read_parquet("{proj}/data/clinical.parquet")); '
                'stopifnot(nrow(cl) == 40L, sum(is.na(cl)) == 0L); '
                'stopifnot(all(c("diario_energia_kcal", "diario_leu_mg", "ffq_energia_kcal", "ffq_leu_mg", '
                '"adherencia_medas14", "adherencia_maroni_proteina_g", "adherencia_proteina_ok") %in% names(cl))); '
                'stopifnot(abs(cl$diario_energia_kcal[1] - 1467.41) < 1e-6, '
                'abs(cl$ffq_energia_kcal[1] - 1559.50) < 1e-6, '
                'as.integer(cl$adherencia_medas14[1]) == 13L); '
                'cat("THREE_TABLES_SAME_OA_PROJECT_OK:", nrow(cl), "samples x", ncol(cl), "cols; NAs:", sum(is.na(cl)), "\\n")',
            ],
            oa_env,
            "verify clinical.parquet",
        )
        print(val_out.strip())
        print(r_check.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
