"""Procesado por lotes de encuestas dietéticas para N participantes (Bloque C · H-002).

Reutiliza las funciones clínicas validadas de `encuestas.py` (`calcular_registro_diario`,
`calcular_ffq_predimed`, `calcular_medas14`, `proteina_maroni`, `evaluar_adherencia`) sobre
tablas CSV/TSV o Excel (.xlsx) de múltiples participantes y produce una tabla por `unit_id`
importable directamente por `oa import --formato mixed` (rol `unit_id` y columnas con unidades
explícitas), junto con las huellas SHA-256 de entrada y salida.

Reglas de integridad (H-002 C2-C3):
- Nunca inventa ni sustituye `unit_id`: exige la columna en la entrada y rechaza valores vacíos
  o nulos (preservando la cadena literal, p. ej. `"001"` no se convierte en `1`).
- En formatos anchos (`medas14`, `adherence`), rechaza `unit_id` (o `(unit_id, visit)`) duplicados.
- Salida determinista (ordenada por `unit_id` y `visit`, UTF-8 LF sin BOM) con SHA-256 reproducible.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

import pandas as pd

from . import composicion, encuestas

SCHEMA_VERSION = "nutricraft.survey_batch.v1"

TIPOS_ALIAS: dict[str, str] = {
    "diary": "diary",
    "diario": "diary",
    "registro": "diary",
    "registro_3d": "diary",
    "ffq": "ffq",
    "ffq_predimed": "ffq",
    "medas14": "medas14",
    "medas": "medas14",
    "adherence": "adherence",
    "adherencia": "adherence",
}

UNITS_BY_COLUMN: dict[str, str] = {
    "unit_id": "id",
    "visit": "timepoint",
    "survey_type": "category",
    "n_days_d": "days",
    "n_active_items": "count",
    "energy_kcal_d": "kcal/day",
    "protein_g_d": "g/day",
    "protein_g_kg_d": "g/kg/day",
    "leucine_mg_d": "mg/day",
    "isoleucine_mg_d": "mg/day",
    "valine_mg_d": "mg/day",
    "bcaa_mg_d": "mg/day",
    "leucine_mg_kg_d": "mg/kg/day",
    "isoleucine_mg_kg_d": "mg/kg/day",
    "valine_mg_kg_d": "mg/kg/day",
    "bcaa_mg_kg_d": "mg/kg/day",
    "fat_g_d": "g/day",
    "carbs_g_d": "g/day",
    "fiber_g_d": "g/day",
    "sodium_mg_d": "mg/day",
    "potassium_mg_d": "mg/day",
    "phosphorus_mg_d": "mg/day",
    "medas14_score_pts": "points (0-14)",
    "medas14_category": "category",
    "arm": "category",
    "adherence_class": "category",
    "protein_mean_g_kg_d": "g/kg/day",
    "protein_ok": "boolean",
    "maroni_protein_g_d": "g/day",
    "maroni_ok": "boolean",
}

MEDAS14_FIELDS: tuple[str, ...] = (
    "aove_grasa_principal",
    "aove_cucharadas_dia",
    "verdura_raciones_dia",
    "fruta_raciones_dia",
    "carne_roja_raciones_dia",
    "mantequilla_raciones_dia",
    "bebidas_azucaradas_dia",
    "vino_copas_semana",
    "legumbres_raciones_semana",
    "pescado_marisco_semana",
    "bolleria_comercial_semana",
    "frutos_secos_semana",
    "prefiere_ave_sobre_roja",
    "sofrito_semana",
)
MEDAS14_BOOL_FIELDS = {"aove_grasa_principal", "prefiere_ave_sobre_roja"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def normalizar_tipo(tipo: str) -> str:
    key = str(tipo or "").strip().lower()
    if key not in TIPOS_ALIAS:
        valid = ", ".join(sorted({"diary", "ffq", "medas14", "adherence"}))
        raise ValueError(f"Tipo de encuesta por lotes no admitido «{tipo}» (usa: {valid}).")
    return TIPOS_ALIAS[key]


def _leer_tabla_lote(entrada: Path, hoja: str | int = 0, columna_id: str = "unit_id") -> pd.DataFrame:
    if not entrada.is_file():
        raise FileNotFoundError(f"No existe el fichero de entrada: {entrada}")
    ext = entrada.suffix.lower()
    # Leemos toda la tabla preservando el texto de `columna_id` (sin perder ceros a la izquierda).
    if ext in (".xlsx", ".xls"):
        df = pd.read_excel(entrada, sheet_name=hoja, dtype={columna_id: str})
    elif ext == ".tsv":
        df = pd.read_csv(entrada, sep="\t", dtype={columna_id: str})
    elif ext in (".csv", ".txt"):
        df = pd.read_csv(entrada, sep=None, engine="python", dtype={columna_id: str})
    else:
        raise ValueError(f"Formato no admitido «{ext}»: usa .xlsx, .csv o .tsv.")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _extraer_ids_y_visitas(
    df: pd.DataFrame,
    columna_id: str = "unit_id",
    columna_visita: str | None = None,
) -> tuple[pd.Series, pd.Series | None]:
    if columna_id not in df.columns:
        raise ValueError(
            f"Falta la columna de identificador «{columna_id}» en la entrada "
            "(NutriCraft nunca inventa identificadores)."
        )
    raw = df[columna_id]
    nulos = raw.isna()
    limpios = raw.fillna("").astype(str).str.strip()
    vacios = nulos | (limpios == "") | (limpios.str.lower() == "nan")
    if vacios.any():
        filas = [int(i) + 2 for i in df.index[vacios][:10]]
        raise ValueError(
            f"Valores vacíos o nulos en «{columna_id}» (filas {filas}): "
            "todos los registros deben traer su unit_id."
        )

    v_col = columna_visita
    if v_col is None:
        for cand in ("visit", "visita", "timepoint", "time"):
            if cand in df.columns:
                v_col = cand
                break
    elif v_col and v_col not in df.columns:
        raise ValueError(f"La columna de visita «{v_col}» no existe en la entrada.")

    if v_col:
        v_ser = df[v_col].fillna("").astype(str).str.strip()
        if (v_ser == "").any():
            filas = [int(i) + 2 for i in df.index[v_ser == ""][:10]]
            raise ValueError(f"Valores vacíos en la columna de visita «{v_col}» (filas {filas}).")
        return limpios, v_ser
    return limpios, None


def _col_alias(df: pd.DataFrame, *cands: str) -> str | None:
    lower_map = {c.lower(): c for c in df.columns}
    for cand in cands:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return False
    if isinstance(val, (int, float)):
        return float(val) != 0.0
    txt = str(val).strip().lower()
    return txt in ("1", "true", "t", "si", "sí", "s", "yes", "y", "verdadero")


def _parse_float(val: Any, default: float | None = None) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    txt = str(val).strip().replace(",", ".")
    if not txt:
        return default
    return float(txt)


def _parse_float_list(row: pd.Series, df: pd.DataFrame, list_col: str | None, prefix: str) -> list[float]:
    if list_col and pd.notna(row[list_col]) and str(row[list_col]).strip():
        raw = str(row[list_col]).strip()
        sep = ";" if ";" in raw else ("," if "," in raw else "|")
        return [float(x.strip().replace(",", ".")) for x in raw.split(sep) if x.strip()]
    cols = sorted(c for c in df.columns if c.lower().startswith(prefix))
    out: list[float] = []
    for c in cols:
        v = _parse_float(row[c])
        if v is not None:
            out.append(v)
    return out


def _fila_nutrientes_oa(
    uid: str,
    visit: str | None,
    survey_type: str,
    res: dict[str, Any],
) -> dict[str, Any]:
    media = res.get("media") or {}
    row: dict[str, Any] = {"unit_id": uid}
    if visit is not None:
        row["visit"] = visit
    row["survey_type"] = survey_type
    if survey_type == "diary":
        row["n_days_d"] = int(media.get("dias", 0))
    else:
        row["n_active_items"] = int(res.get("items_activos", 0))
    row.update(
        {
            "energy_kcal_d": round(float(media.get("kcal", 0.0)), 2),
            "protein_g_d": round(float(media.get("proteina", 0.0)), 2),
            "protein_g_kg_d": round(float(media.get("proteina_gkg", 0.0)), 3),
            "leucine_mg_d": round(float(media.get("leu", 0.0)), 2),
            "isoleucine_mg_d": round(float(media.get("ile", 0.0)), 2),
            "valine_mg_d": round(float(media.get("val", 0.0)), 2),
            "bcaa_mg_d": round(float(media.get("bcaa_mg", 0.0)), 2),
            "leucine_mg_kg_d": round(float(media.get("leu_mgkg", 0.0)), 2),
            "isoleucine_mg_kg_d": round(float(media.get("ile_mgkg", 0.0)), 2),
            "valine_mg_kg_d": round(float(media.get("val_mgkg", 0.0)), 2),
            "bcaa_mg_kg_d": round(float(media.get("bcaa_mgkg", 0.0)), 2),
            "fat_g_d": round(float(media.get("grasa", 0.0)), 2),
            "carbs_g_d": round(float(media.get("hc", 0.0)), 2),
            "fiber_g_d": round(float(media.get("fibra", 0.0)), 2),
            "sodium_mg_d": round(float(media.get("sodio", 0.0)), 2),
            "potassium_mg_d": round(float(media.get("potasio", 0.0)), 2),
            "phosphorus_mg_d": round(float(media.get("fosforo", 0.0)), 2),
        }
    )
    return row


def _procesar_diary(
    df: pd.DataFrame,
    uids: pd.Series,
    visits: pd.Series | None,
    comp: composicion.Composicion,
    peso_kg_defecto: float,
) -> tuple[list[dict[str, Any]], list[str]]:
    c_al = _col_alias(df, "alimento", "food", "id")
    c_g = _col_alias(df, "gramos", "grams", "amount_g")
    if not c_al or not c_g:
        raise ValueError("El registro diario por lotes requiere columnas «alimento» y «gramos».")
    c_dia = _col_alias(df, "dia", "day")
    c_com = _col_alias(df, "comida", "meal")
    c_uni = _col_alias(df, "unidad", "unit")
    c_est = _col_alias(df, "estado", "state")
    c_tec = _col_alias(df, "tecnica", "technique")
    c_peso = _col_alias(df, "peso_kg", "weight_kg", "peso")
    c_lbm = _col_alias(df, "masa_magra_kg", "lbm_kg")

    work = df.copy()
    work["_uid"] = uids
    work["_visit"] = visits if visits is not None else ""
    keys = sorted(set(zip(work["_uid"], work["_visit"], strict=True)))

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    for uid, vis in keys:
        sub = work[(work["_uid"] == uid) & (work["_visit"] == vis)]
        peso_vals = [_parse_float(v) for v in sub[c_peso]] if c_peso else []
        peso_vals = [v for v in peso_vals if v is not None and v > 0]
        peso = peso_vals[0] if peso_vals else float(peso_kg_defecto)
        lbm_vals = [_parse_float(v) for v in sub[c_lbm]] if c_lbm else []
        lbm_vals = [v for v in lbm_vals if v is not None and v > 0]
        lbm = lbm_vals[0] if lbm_vals else None

        registros: list[dict[str, Any]] = []
        for _, r in sub.iterrows():
            registros.append(
                {
                    "participante": uid,
                    "dia": int(_parse_float(r[c_dia], 1.0) or 1.0) if c_dia else 1,
                    "comida": str(r[c_com]).strip() if c_com and pd.notna(r[c_com]) else "C",
                    "alimento": str(r[c_al]).strip() if pd.notna(r[c_al]) else "",
                    "gramos": float(_parse_float(r[c_g], 0.0) or 0.0),
                    "unidad": str(r[c_uni]).strip() if c_uni and pd.notna(r[c_uni]) else "g",
                    "estado": str(r[c_est]).strip() if c_est and pd.notna(r[c_est]) else "crudo",
                    "tecnica": str(r[c_tec]).strip() if c_tec and pd.notna(r[c_tec]) else "",
                }
            )
        res = encuestas.calcular_registro_diario(registros, comp, peso_kg=peso, masa_magra_kg=lbm)
        for av in res.get("avisos") or []:
            avisos.append(f"[{uid}{f'/{vis}' if vis else ''}] {av}")
        rows_out.append(_fila_nutrientes_oa(uid, vis if visits is not None else None, "diary", res))
    return rows_out, avisos


def _procesar_ffq(
    df: pd.DataFrame,
    uids: pd.Series,
    visits: pd.Series | None,
    comp: composicion.Composicion,
    peso_kg_defecto: float,
    ventana: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    c_al = _col_alias(df, "alimento", "food")
    c_rac = _col_alias(df, "racion_g", "portion_g", "serving_g")
    c_freq = _col_alias(df, "frecuencia", "frequency")
    if not c_al or not c_rac or not c_freq:
        raise ValueError("El FFQ por lotes requiere columnas «alimento», «racion_g» y «frecuencia».")
    c_est = _col_alias(df, "estado", "state")
    c_peso = _col_alias(df, "peso_kg", "weight_kg", "peso")

    work = df.copy()
    work["_uid"] = uids
    work["_visit"] = visits if visits is not None else ""
    keys = sorted(set(zip(work["_uid"], work["_visit"], strict=True)))

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    for uid, vis in keys:
        sub = work[(work["_uid"] == uid) & (work["_visit"] == vis)]
        peso_vals = [_parse_float(v) for v in sub[c_peso]] if c_peso else []
        peso_vals = [v for v in peso_vals if v is not None and v > 0]
        peso = peso_vals[0] if peso_vals else float(peso_kg_defecto)

        respuestas: list[dict[str, Any]] = []
        for _, r in sub.iterrows():
            respuestas.append(
                {
                    "participante": uid,
                    "alimento": str(r[c_al]).strip() if pd.notna(r[c_al]) else "",
                    "racion_g": float(_parse_float(r[c_rac], 0.0) or 0.0),
                    "frecuencia": str(r[c_freq]).strip() if pd.notna(r[c_freq]) else "nunca",
                    "estado": str(r[c_est]).strip() if c_est and pd.notna(r[c_est]) else "crudo",
                }
            )
        res = encuestas.calcular_ffq_predimed(respuestas, comp, peso_kg=peso, ventana=ventana)
        for av in res.get("avisos") or []:
            avisos.append(f"[{uid}{f'/{vis}' if vis else ''}] {av}")
        rows_out.append(_fila_nutrientes_oa(uid, vis if visits is not None else None, "ffq", res))
    return rows_out, avisos


def _check_unique_keys(uids: pd.Series, visits: pd.Series | None) -> None:
    keys = list(zip(uids, visits, strict=True)) if visits is not None else list(uids)
    seen: set[Any] = set()
    dups: list[str] = []
    for k in keys:
        if k in seen:
            dups.append(str(k))
        seen.add(k)
    if dups:
        raise ValueError(f"Identificadores duplicados en entrada por participante: {sorted(set(dups))[:10]}")


def _procesar_medas14(
    df: pd.DataFrame,
    uids: pd.Series,
    visits: pd.Series | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    _check_unique_keys(uids, visits)
    present = [f for f in MEDAS14_FIELDS if f in df.columns]
    if not present:
        raise ValueError(
            "La tabla MEDAS-14 no contiene ninguna de las 14 columnas esperadas "
            f"(p. ej. {MEDAS14_FIELDS[0]}, {MEDAS14_FIELDS[1]}…)."
        )
    work = df.copy()
    work["_uid"] = uids
    work["_visit"] = visits if visits is not None else ""
    work = work.sort_values(by=["_uid", "_visit"], kind="mergesort")

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    missing = [f for f in MEDAS14_FIELDS if f not in df.columns]
    if missing:
        avisos.append(f"Columnas MEDAS-14 ausentes (se aplican valores por defecto): {', '.join(missing)}")

    for _, r in work.iterrows():
        resp: dict[str, Any] = {}
        for f in present:
            if f in MEDAS14_BOOL_FIELDS:
                resp[f] = _parse_bool(r[f])
            else:
                v = _parse_float(r[f])
                if v is not None:
                    resp[f] = v
        med = encuestas.calcular_medas14(resp)
        rec: dict[str, Any] = {"unit_id": r["_uid"]}
        if visits is not None:
            rec["visit"] = r["_visit"]
        rec["medas14_score_pts"] = int(med.puntuacion)
        rec["medas14_category"] = med.categoria
        rows_out.append(rec)
    return rows_out, avisos


def _procesar_adherence(
    df: pd.DataFrame,
    uids: pd.Series,
    visits: pd.Series | None,
    peso_kg_defecto: float,
) -> tuple[list[dict[str, Any]], list[str]]:
    _check_unique_keys(uids, visits)
    c_brazo = _col_alias(df, "brazo", "arm")
    c_peso = _col_alias(df, "peso_kg", "weight_kg", "peso")
    c_nuu = _col_alias(df, "nuu_g_dia", "nuu_g_d", "uun_g_d")
    c_med_pts = _col_alias(df, "medas14_puntos", "medas14_score_pts")
    c_prot_list = _col_alias(df, "proteinas_diarias_g", "daily_protein_g")
    c_kcal_list = _col_alias(df, "kcal_diarias", "daily_kcal")
    medas_present = [f for f in MEDAS14_FIELDS if f in df.columns]

    work = df.copy()
    work["_uid"] = uids
    work["_visit"] = visits if visits is not None else ""
    work = work.sort_values(by=["_uid", "_visit"], kind="mergesort")

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    for _, r in work.iterrows():
        uid = str(r["_uid"])
        vis = str(r["_visit"])
        peso = _parse_float(r[c_peso], peso_kg_defecto) if c_peso else float(peso_kg_defecto)
        assert peso is not None
        brazo = str(r[c_brazo]).strip().lower() if c_brazo and pd.notna(r[c_brazo]) else "mediterranea"
        nuu = _parse_float(r[c_nuu]) if c_nuu else None

        med_pts: int | None = None
        med_cat: str | None = None
        if medas_present:
            resp: dict[str, Any] = {}
            for f in medas_present:
                if f in MEDAS14_BOOL_FIELDS:
                    resp[f] = _parse_bool(r[f])
                else:
                    v = _parse_float(r[f])
                    if v is not None:
                        resp[f] = v
            med = encuestas.calcular_medas14(resp)
            med_pts = int(med.puntuacion)
            med_cat = med.categoria
        elif c_med_pts and pd.notna(r[c_med_pts]):
            med_pts = int(float(r[c_med_pts]))

        prots = _parse_float_list(r, df, c_prot_list, "proteina_d")
        kcals = _parse_float_list(r, df, c_kcal_list, "kcal_d")

        rec: dict[str, Any] = {"unit_id": uid}
        if visits is not None:
            rec["visit"] = vis

        if prots:
            adh = encuestas.evaluar_adherencia(
                participante=uid,
                brazo=brazo,
                proteinas_diarias_g=prots,
                kcal_diarias=kcals,
                peso_kg=peso,
                nuu_g_dia=nuu,
                medas14_puntos=med_pts,
            )
            rec.update(
                {
                    "arm": adh.brazo,
                    "adherence_class": adh.clasificacion,
                    "protein_mean_g_kg_d": adh.proteina_media_gkg,
                    "protein_ok": adh.proteina_ok,
                    "maroni_protein_g_d": adh.maroni_proteina_g,
                    "maroni_ok": adh.maroni_ok,
                    "medas14_score_pts": adh.medas14,
                    "medas14_category": med_cat or adh.medas14_estado,
                }
            )
            for nota in adh.notas:
                avisos.append(f"[{uid}{f'/{vis}' if vis else ''}] {nota}")
        else:
            maroni = encuestas.proteina_maroni(nuu, peso) if nuu is not None else None
            if med_pts is None and maroni is None:
                raise ValueError(
                    f"Participante «{uid}»: sin proteínas diarias, NUU ni ítems MEDAS-14 para evaluar adherencia."
                )
            rec.update(
                {
                    "arm": brazo,
                    "adherence_class": med_cat,
                    "protein_mean_g_kg_d": None,
                    "protein_ok": None,
                    "maroni_protein_g_d": maroni,
                    "maroni_ok": None,
                    "medas14_score_pts": med_pts,
                    "medas14_category": med_cat,
                }
            )
        rows_out.append(rec)
    return rows_out, avisos


def procesar_lote_encuestas(
    entrada: Path,
    tipo: str,
    *,
    salida_csv: Path | None = None,
    manifiesto_json: Path | None = None,
    hoja: str | int = 0,
    columna_id: str = "unit_id",
    columna_visita: str | None = None,
    peso_kg_defecto: float = 70.0,
    ventana: str = "1_ano",
    catalogo: str = "base",
) -> dict[str, Any]:
    """Procesa un CSV/TSV o Excel de N participantes y devuelve tabla por `unit_id` + SHA-256."""
    tipo_norm = normalizar_tipo(tipo)
    in_path = Path(entrada)
    input_sha = sha256_file(in_path)
    df_in = _leer_tabla_lote(in_path, hoja=hoja, columna_id=columna_id)
    if df_in.empty:
        raise ValueError("La tabla de entrada está vacía.")

    uids, visits = _extraer_ids_y_visitas(df_in, columna_id=columna_id, columna_visita=columna_visita)
    comp = composicion.cargar(catalogo=catalogo) if tipo_norm in ("diary", "ffq") else None

    if tipo_norm == "diary":
        assert comp is not None
        rows_out, avisos = _procesar_diary(df_in, uids, visits, comp, peso_kg_defecto)
    elif tipo_norm == "ffq":
        assert comp is not None
        rows_out, avisos = _procesar_ffq(df_in, uids, visits, comp, peso_kg_defecto, ventana)
    elif tipo_norm == "medas14":
        rows_out, avisos = _procesar_medas14(df_in, uids, visits)
    else:
        rows_out, avisos = _procesar_adherence(df_in, uids, visits, peso_kg_defecto)

    out_df = pd.DataFrame(rows_out)
    buf = io.StringIO()
    out_df.to_csv(buf, index=False, lineterminator="\n")
    csv_bytes = buf.getvalue().encode("utf-8")
    output_sha = sha256_bytes(csv_bytes)

    out_path_str: str | None = None
    if salida_csv is not None:
        out_p = Path(salida_csv)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(csv_bytes)
        out_path_str = str(out_p)

    cols = list(out_df.columns)
    units = {c: UNITS_BY_COLUMN.get(c, "") for c in cols}
    result: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "tipo": tipo_norm,
        "oa_import_contract": {
            "format": "mixed",
            "id_column": "unit_id",
            "id_role": "unit_id",
            "time_column": "visit" if visits is not None else None,
        },
        "catalogo": catalogo if tipo_norm in ("diary", "ffq") else None,
        "ventana": ventana if tipo_norm == "ffq" else None,
        "n_input_rows": len(df_in),
        "n_units": int(out_df["unit_id"].nunique()),
        "n_output_rows": len(out_df),
        "unit_ids": sorted(out_df["unit_id"].unique().tolist()),
        "columns": cols,
        "units": units,
        "input_path": str(in_path),
        "input_sha256": input_sha,
        "output_path": out_path_str,
        "output_sha256": output_sha,
        "avisos": avisos,
        "rows": rows_out,
    }

    if manifiesto_json is not None:
        man_p = Path(manifiesto_json)
        man_p.parent.mkdir(parents=True, exist_ok=True)
        man_doc = {k: v for k, v in result.items() if k != "rows"}
        man_p.write_text(json.dumps(man_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result["manifest_path"] = str(man_p)

    return result
