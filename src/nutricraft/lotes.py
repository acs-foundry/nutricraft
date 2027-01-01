"""Procesado por lotes de encuestas dietéticas para N participantes (H-002 · Bloque C).

Reutiliza directamente las funciones clínicas validadas de `encuestas.py` (`calcular_registro_diario`,
`calcular_ffq_predimed`, `calcular_medas14`, `proteina_maroni`, `evaluar_adherencia`) sobre ficheros
Excel (`.xlsx`) o CSV/TSV de múltiples participantes y momentos, generando un paquete reproducible
importable por `oa import --formato mixed --roles roles.yaml`:

- `[<prefijo>_]ingesta_por_unidad.csv` (`unit_id`, `momento` opcional y columnas con unidades explícitas)
- `diccionario.csv` (`variable,tipo,unidad,descripcion`)
- `manifest.json` (versión de NutriCraft, catálogo y capa de composición, SHA-256 de entrada y salidas,
  rutas relativas al manifiesto y `filas_rechazadas` con motivo)
- `roles.yaml` (`unit_id: unit_id`, `momento: design:time`, resto `clinical:covariate`)

Reglas de integridad (H-002 C2–C3 y DEC-2201f47c):
- Toda columna se lee como texto (`dtype=str`, `keep_default_na=False`) antes de limpiar cabeceras,
  preservando ceros a la izquierda en `unit_id` (p. ej. `"001"`) y `momento` (p. ej. `"01"`).
- Nunca inventa ni recorta `unit_id`: rechaza columna ausente, valores vacíos o con espacios laterales.
- Duplicados en mismo `(unit_id, momento)` (o mismo `(unit_id, momento, dia, comida, alimento)` en diario
  y `(unit_id, momento, alimento)` en FFQ) bloquean el lote citando las filas exactas (1-based).
- Un participante con un campo inválido se registra en `manifest.json["filas_rechazadas"]` con motivo
  claro y el lote termina con código de salida distinto de 0 (`3` parcial, `2` bloqueo / `--estricto`).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

from . import __version__, composicion, encuestas

SCHEMA_VERSION = "nutricraft.survey_batch.v1"
EXIT_OK = 0
EXIT_BLOCKED = 2
EXIT_PARTIAL_REJECTED = 3
_PREFIX_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}$")

TIPOS_ALIAS: dict[str, str] = {
    "auto": "auto",
    "encuesta": "encuesta",
    "adherencia_auto": "adherencia_auto",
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

# Metadatos por columna para `diccionario.csv` y contrato `oa import`: (tipo, unidad, descripcion).
COLUMN_META: dict[str, tuple[str, str, str]] = {
    "unit_id": ("string", "id", "Identificador de unidad experimental (participante), preservado sin modificar"),
    "momento": ("string", "momento", "Visita o momento temporal del estudio"),
    "tipo_encuesta": ("category", "categoria", "Tipo de encuesta dietetica procesada (diary, ffq, medas14, adherence)"),
    "dias_n": ("integer", "dias", "Numero de dias con registro valido en el diario dietetico"),
    "items_activos_n": ("integer", "conteo", "Numero de items con frecuencia distinta de nunca en el FFQ"),
    "energia_kcal": ("numeric", "kcal/dia", "Ingesta energetica media diaria"),
    "proteina_g": ("numeric", "g/dia", "Ingesta proteica total media diaria"),
    "proteina_g_kg": ("numeric", "g/kg/dia", "Ingesta proteica media diaria por kg de peso corporal"),
    "leu_mg": ("numeric", "mg/dia", "Ingesta media diaria de leucina"),
    "ile_mg": ("numeric", "mg/dia", "Ingesta media diaria de isoleucina"),
    "val_mg": ("numeric", "mg/dia", "Ingesta media diaria de valina"),
    "bcaa_total_mg": ("numeric", "mg/dia", "Ingesta media diaria total de BCAA (Leu + Ile + Val)"),
    "leu_mg_kg": ("numeric", "mg/kg/dia", "Ingesta media diaria de leucina por kg de peso corporal"),
    "ile_mg_kg": ("numeric", "mg/kg/dia", "Ingesta media diaria de isoleucina por kg de peso corporal"),
    "val_mg_kg": ("numeric", "mg/kg/dia", "Ingesta media diaria de valina por kg de peso corporal"),
    "bcaa_total_mg_kg": ("numeric", "mg/kg/dia", "Ingesta media diaria total de BCAA por kg de peso corporal"),
    "grasa_g": ("numeric", "g/dia", "Ingesta media diaria de grasa total"),
    "hc_g": ("numeric", "g/dia", "Ingesta media diaria de hidratos de carbono"),
    "fibra_g": ("numeric", "g/dia", "Ingesta media diaria de fibra dietetica"),
    "sodio_mg": ("numeric", "mg/dia", "Ingesta media diaria de sodio"),
    "potasio_mg": ("numeric", "mg/dia", "Ingesta media diaria de potasio"),
    "fosforo_mg": ("numeric", "mg/dia", "Ingesta media diaria de fosforo"),
    "brazo": ("category", "categoria", "Brazo de intervencion dietetica asignado"),
    "adherencia_clase": ("category", "categoria", "Clasificacion combinada de adherencia (adherente, parcial, no_adherente)"),
    "proteina_media_g_kg": ("numeric", "g/kg/dia", "Proteina media diaria del registro por kg de peso corporal"),
    "proteina_ok": ("binary", "0/1", "Cumple criterio de dias minimos en rango proteico objetivo (1=si, 0=no)"),
    "maroni_proteina_g": ("numeric", "g/dia", "Ingesta proteica estimada por formula de Maroni desde NUU 24 h"),
    "maroni_ok": ("binary", "0/1", "Coherencia entre proteina estimada por Maroni y registro dietetico (1=si, 0=no)"),
    "medas14": ("integer", "puntos (0-14)", "Puntuacion MEDAS-14 de adherencia a dieta mediterranea (0-14)"),
    "medas14_categoria": ("category", "categoria", "Categoria MEDAS-14 (adherente >=9, parcial 7-8, no_adherente <7)"),
}

UNITS_BY_COLUMN: dict[str, str] = {col: meta[1] for col, meta in COLUMN_META.items()}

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
_BOOL_TRUE = {"1", "1.0", "true", "t", "si", "sí", "s", "yes", "y", "verdadero"}
_BOOL_FALSE = {"0", "0.0", "false", "f", "no", "n", "falso"}
_MISSING_TOKENS = {"", "na", "n/a", "nan", "none", "null"}
_FFQ_FREQ_MAP = {k.strip().lower(): k for k in encuestas.FRECUENCIAS_FFQ}


class LoteRechazadoError(ValueError):
    """Error cuando el lote queda bloqueado por filas rechazadas (--estricto o sin filas válidas)."""

    def __init__(
        self,
        message: str,
        *,
        filas_rechazadas: list[dict[str, Any]],
        manifest_path: str | None = None,
    ) -> None:
        super().__init__(message)
        self.filas_rechazadas = filas_rechazadas
        self.manifest_path = manifest_path


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _rel_path(target: Path, base_dir: Path | None) -> str:
    if base_dir is not None:
        try:
            return Path(os.path.relpath(target.resolve(), base_dir.resolve())).as_posix()
        except ValueError:
            return target.resolve().as_posix()
    return target.name


def _format_rechazo(r: dict[str, Any]) -> str:
    mom = r.get("momento")
    mom_txt = f", momento={mom}" if mom else ""
    return f"Fila {r['fila']} (unit_id={r['unit_id']}{mom_txt}, campo={r['campo']}): {r['motivo']}"


def redactar_valores(result: dict[str, Any]) -> dict[str, Any]:
    """Copia del resultado sin el `valor` crudo de las filas rechazadas (para devolver por MCP)."""
    out = dict(result)
    if "filas_rechazadas" in out:
        out["filas_rechazadas"] = [{k: v for k, v in r.items() if k != "valor"} for r in out["filas_rechazadas"]]
    return out


def _col_alias(df: pd.DataFrame, *cands: str) -> str | None:
    lower_map = {c.lower(): c for c in df.columns}
    for cand in cands:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def normalizar_prefijo(prefijo: str | None) -> str:
    if not prefijo:
        return ""
    clean = str(prefijo).strip().lower().rstrip("_")
    if not clean:
        return ""
    if not _PREFIX_RE.fullmatch(clean):
        raise ValueError(
            f"Prefijo inválido «{prefijo}»: usa 1–24 caracteres [a-z0-9_] empezando por letra."
        )
    return clean


def normalizar_tipo(tipo: str, df: pd.DataFrame | None = None) -> str:
    key = str(tipo or "auto").strip().lower()
    if key not in TIPOS_ALIAS:
        valid = ", ".join(sorted({"auto", "encuesta", "diary", "ffq", "medas14", "adherence"}))
        raise ValueError(f"Tipo de encuesta por lotes no admitido «{tipo}» (usa: {valid}).")
    norm = TIPOS_ALIAS[key]
    if norm not in ("auto", "encuesta", "adherencia_auto") or df is None:
        return norm
    is_ffq = bool(_col_alias(df, "frecuencia", "frequency") and _col_alias(df, "racion_g", "portion_g", "serving_g"))
    is_diary = bool(_col_alias(df, "alimento", "food") and _col_alias(df, "gramos", "grams", "amount_g"))
    has_prot_d = any(c.lower().startswith("proteina_d") for c in df.columns)
    is_adh = bool(
        _col_alias(df, "brazo", "arm", "nuu_g_dia", "nuu_g_d", "uun_g_d", "proteinas_diarias_g", "daily_protein_g")
        or has_prot_d
    )
    is_medas = any(f in df.columns for f in MEDAS14_FIELDS)
    if norm == "encuesta":
        if is_ffq:
            return "ffq"
        if is_diary:
            return "diary"
        raise ValueError(
            "No se puede autodetectar el tipo de encuesta: proporciona columnas de diario "
            "(«alimento», «gramos») o de FFQ («alimento», «racion_g», «frecuencia»), o indica --tipo."
        )
    if norm == "adherencia_auto":
        if is_adh:
            return "adherence"
        if is_medas:
            return "medas14"
        raise ValueError(
            "No se puede autodetectar adherencia/MEDAS-14: proporciona columnas de adherencia "
            "(«brazo», «proteina_d*», «nuu_g_dia») o los ítems MEDAS-14."
        )
    for ok, kind in ((is_ffq, "ffq"), (is_diary, "diary"), (is_adh, "adherence"), (is_medas, "medas14")):
        if ok:
            return kind
    raise ValueError("No se puede autodetectar el tipo de tabla: indica --tipo {diary|ffq|medas14|adherence}.")


def _resolver_hoja_excel(sheet_names: list[str], hoja: str | int | None, tipo_hint: str) -> str:
    if not sheet_names:
        raise ValueError("El libro Excel no contiene ninguna hoja.")
    if hoja is not None:
        s_hoja = str(hoja)
        if s_hoja in sheet_names:
            return s_hoja
        if isinstance(hoja, int) or s_hoja.isdigit():
            idx = int(hoja)
            if 0 <= idx < len(sheet_names):
                return sheet_names[idx]
        raise ValueError(f"La hoja Excel «{hoja}» no existe (disponibles: {', '.join(sheet_names)}).")
    if len(sheet_names) == 1:
        return sheet_names[0]
    lower_map = {n.strip().lower(): n for n in sheet_names}
    prefs: tuple[str, ...] = ()
    if tipo_hint in ("adherencia_auto", "adherence", "adherencia"):
        prefs = ("adherencia", "adherence", "medas14", "medas")
    elif tipo_hint in ("medas14", "medas"):
        prefs = ("medas14", "medas", "adherencia", "adherence")
    elif tipo_hint in ("ffq", "ffq_predimed"):
        prefs = ("ffq", "ffq_predimed")
    elif tipo_hint in ("diary", "diario", "registro", "registro_3d", "encuesta"):
        prefs = ("diario", "diary", "diario3d", "registro", "ffq")
    for pref in prefs:
        if pref in lower_map:
            return lower_map[pref]
    return sheet_names[0]


def _cell_to_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "True" if val else "False"
    if isinstance(val, float) and val.is_integer():
        return str(int(val))
    return str(val)


def _comprobar_cabeceras_unicas(headers: list[str]) -> None:
    """Falla con un mensaje claro si dos cabeceras coinciden tras limpiar espacios."""
    vistas: dict[str, int] = {}
    dups: list[str] = []
    for i, h in enumerate(headers, start=1):
        if h in vistas:
            dups.append(f"«{h}» (columnas {vistas[h]} y {i})")
        else:
            vistas[h] = i
    if dups:
        raise ValueError(
            "Cabeceras duplicadas tras limpiar espacios: " + "; ".join(dups) + ". Renombra o elimina la columna repetida."
        )


def _leer_xlsx_como_texto(
    entrada: Path, hoja: str | int | None, tipo_hint: str
) -> tuple[pd.DataFrame, list[int], str, dict[str, list[int]]]:
    """Lee una hoja `.xlsx` con openpyxl conservando texto exacto, filas reales 1-based y celdas numéricas."""
    wb = openpyxl.load_workbook(entrada, read_only=True, data_only=True)
    try:
        sheet_name = _resolver_hoja_excel(list(wb.sheetnames), hoja, tipo_hint)
        ws = wb[sheet_name]
        rows_iter = ws.iter_rows(values_only=False)
        header_cells = next(rows_iter, None)
        if header_cells is None:
            return pd.DataFrame(), [], sheet_name, {}
        headers = [_cell_to_text(c.value).strip() for c in header_cells]
        while headers and not headers[-1]:
            headers.pop()
        _comprobar_cabeceras_unicas(headers)
        n_cols = len(headers)
        data_rows: list[list[str]] = []
        row_nums: list[int] = []
        numeric_cells: dict[str, list[int]] = {}
        for r_idx, row_cells in enumerate(rows_iter, start=2):
            vals = [_cell_to_text(row_cells[i].value) if i < len(row_cells) else "" for i in range(n_cols)]
            if not any(v.strip() for v in vals):
                continue
            data_rows.append(vals)
            row_nums.append(r_idx)
            for i in range(min(n_cols, len(row_cells))):
                cell = row_cells[i]
                if cell.data_type == "n" and cell.value is not None and not isinstance(cell.value, bool):
                    numeric_cells.setdefault(headers[i], []).append(r_idx)
    finally:
        wb.close()
    df = pd.DataFrame(data_rows, columns=headers, dtype=str)
    return df, row_nums, sheet_name, numeric_cells


def _leer_tabla_lote(
    entrada: Path,
    hoja: str | int | None = None,
    tipo_hint: str = "auto",
) -> tuple[pd.DataFrame, list[int], str | None, dict[str, list[int]]]:
    if not entrada.is_file():
        raise FileNotFoundError(f"No existe el fichero de entrada: {entrada}")
    ext = entrada.suffix.lower()
    if ext == ".xlsx":
        return _leer_xlsx_como_texto(entrada, hoja, tipo_hint)
    if ext == ".xls":
        raise ValueError("El formato legado .xls no está soportado; guarda el fichero como .xlsx, .csv o .tsv.")
    if ext == ".tsv":
        raw = pd.read_csv(
            entrada, sep="\t", dtype=str, keep_default_na=False, header=None, skip_blank_lines=False,
            encoding="utf-8-sig",
        )
    elif ext in (".csv", ".txt"):
        raw = pd.read_csv(
            entrada, sep=None, engine="python", dtype=str, keep_default_na=False, header=None,
            skip_blank_lines=False, encoding="utf-8-sig",
        )
    else:
        raise ValueError(f"Formato no admitido «{ext}»: usa .xlsx, .csv o .tsv.")
    if raw.empty:
        return pd.DataFrame(), [], None, {}
    raw = raw.fillna("")
    headers = [str(c).strip() for c in raw.iloc[0]]
    _comprobar_cabeceras_unicas(headers)
    body = raw.iloc[1:]
    # Filas 1-based = línea física del fichero (cabecera = 1); las líneas en blanco se descartan pero cuentan.
    keep = [bool(any(str(v).strip() for v in row)) for row in body.itertuples(index=False, name=None)]
    row_nums = [int(i) + 1 for i, k in zip(body.index, keep, strict=True) if k]
    df = body.loc[keep].copy()
    df.columns = headers
    df = df.reset_index(drop=True)
    return df, row_nums, None, {}


def _extraer_ids_y_momentos(
    df: pd.DataFrame,
    row_nums: list[int],
    numeric_cells: dict[str, list[int]],
    *,
    columna_id: str = "unit_id",
    columna_momento: str | None = None,
    estricto: bool = False,
) -> tuple[pd.Series, pd.Series | None, str | None, list[str]]:
    if columna_id not in df.columns:
        raise ValueError(
            f"Falta la columna de identificador «{columna_id}» en la entrada "
            "(NutriCraft nunca inventa identificadores)."
        )
    raw_ids = df[columna_id].astype(str)
    avisos: list[str] = []

    vacios = [row_nums[i] for i, v in enumerate(raw_ids) if v.strip() == "" or v.strip().lower() in _MISSING_TOKENS]
    if vacios:
        raise ValueError(
            f"Valores vacíos o nulos en «{columna_id}» (filas {vacios[:10]}): "
            "todos los registros deben traer su unit_id."
        )
    con_espacios = [row_nums[i] for i, v in enumerate(raw_ids) if v != v.strip()]
    if con_espacios:
        raise ValueError(
            f"Valores en «{columna_id}» con espacios al inicio o final (filas {con_espacios[:10]}): "
            "NutriCraft no recorta ni transforma identificadores; corrige el fichero de entrada."
        )

    num_id_rows = numeric_cells.get(columna_id) or []
    if num_id_rows:
        msg = (
            f"Columna «{columna_id}» almacenada como número en .xlsx (filas {num_id_rows[:10]}): "
            "Excel puede haber perdido ceros a la izquierda; formatea la columna como texto."
        )
        if estricto:
            raise ValueError(msg)
        avisos.append(msg)

    m_col = columna_momento
    if m_col is None:
        for cand in ("momento", "visit", "visita", "timepoint", "time"):
            hit = _col_alias(df, cand)
            if hit:
                m_col = hit
                break
    elif m_col and m_col not in df.columns:
        raise ValueError(f"La columna de momento/visita «{m_col}» no existe en la entrada.")

    if m_col:
        raw_m = df[m_col].astype(str)
        vac_m = [row_nums[i] for i, v in enumerate(raw_m) if v.strip() == "" or v.strip().lower() in _MISSING_TOKENS]
        if vac_m:
            raise ValueError(f"Valores vacíos en la columna de momento «{m_col}» (filas {vac_m[:10]}).")
        esp_m = [row_nums[i] for i, v in enumerate(raw_m) if v != v.strip()]
        if esp_m:
            raise ValueError(f"Valores en «{m_col}» con espacios al inicio o final (filas {esp_m[:10]}).")
        num_m_rows = numeric_cells.get(m_col) or []
        if num_m_rows:
            msg_m = (
                f"Columna «{m_col}» almacenada como número en .xlsx (filas {num_m_rows[:10]}): "
                "formatea la columna como texto si contiene ceros a la izquierda."
            )
            if estricto:
                raise ValueError(msg_m)
            avisos.append(msg_m)
        return raw_ids, raw_m, m_col, avisos
    return raw_ids, None, None, avisos


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str):
        return val.strip().lower() in _MISSING_TOKENS
    try:
        return bool(pd.isna(val))
    except (TypeError, ValueError):
        return False


def _parse_bool_strict(val: Any, campo: str) -> bool:
    if isinstance(val, bool):
        return val
    if _is_missing(val):
        raise ValueError(f"campo booleano «{campo}» vacío")
    txt = str(val).strip().lower()
    if txt in _BOOL_TRUE:
        return True
    if txt in _BOOL_FALSE:
        return False
    raise ValueError(f"valor booleano inválido en «{campo}»: {val!r} (esperado true/false, sí/no o 1/0)")


def _parse_float_strict(
    val: Any,
    campo: str,
    *,
    allow_none: bool = False,
    min_val: float | None = None,
    max_val: float | None = None,
) -> float | None:
    if _is_missing(val):
        if allow_none:
            return None
        raise ValueError(f"campo numérico obligatorio «{campo}» vacío")
    if isinstance(val, bool):
        raise ValueError(f"valor numérico inválido en «{campo}»: {val!r}")
    txt = str(val).strip().replace(",", ".")
    try:
        num = float(txt)
    except ValueError as exc:
        raise ValueError(f"valor no numérico en «{campo}»: {val!r}") from exc
    if not math.isfinite(num):
        raise ValueError(f"valor no finito en «{campo}»: {val!r}")
    if min_val is not None and num < min_val:
        raise ValueError(f"valor fuera de rango en «{campo}» ({num} < {min_val})")
    if max_val is not None and num > max_val:
        raise ValueError(f"valor fuera de rango en «{campo}» ({num} > {max_val})")
    return num


def _parse_int_strict(
    val: Any,
    campo: str,
    *,
    allow_none: bool = False,
    min_val: int | None = None,
    max_val: int | None = None,
) -> int | None:
    num = _parse_float_strict(val, campo, allow_none=allow_none)
    if num is None:
        return None
    if abs(num - round(num)) > 1e-9:
        raise ValueError(f"valor no entero en «{campo}»: {val!r}")
    ival = round(num)
    if min_val is not None and ival < min_val:
        raise ValueError(f"valor fuera de rango en «{campo}» ({ival} < {min_val})")
    if max_val is not None and ival > max_val:
        raise ValueError(f"valor fuera de rango en «{campo}» ({ival} > {max_val})")
    return ival


def _parse_float_list_strict(
    row: pd.Series,
    df: pd.DataFrame,
    list_col: str | None,
    prefix: str,
    campo_label: str,
) -> list[float]:
    if list_col and not _is_missing(row[list_col]):
        raw = str(row[list_col]).strip()
        sep = ";" if ";" in raw else ("," if "," in raw else "|")
        vals: list[float] = []
        for tok in raw.split(sep):
            if tok.strip():
                v = _parse_float_strict(tok, campo_label, min_val=0.0)
                assert v is not None
                vals.append(v)
        return vals
    cols = sorted(c for c in df.columns if c.lower().startswith(prefix))
    out: list[float] = []
    for c in cols:
        if not _is_missing(row[c]):
            v = _parse_float_strict(row[c], c, min_val=0.0)
            assert v is not None
            out.append(v)
    return out


def _rechazo(
    fila: int, uid: str, momento: str | None, campo: str, valor: Any, motivo: str
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "fila": int(fila),
        "unit_id": uid,
        "campo": campo,
        "valor": None if _is_missing(valor) else str(valor),
        "motivo": motivo,
    }
    if momento is not None:
        entry["momento"] = momento
    return entry


def _check_duplicates(
    keys: list[tuple[str, ...]],
    row_nums: list[int],
    label: str,
    fmt_key: Any,
) -> None:
    buckets: dict[tuple[str, ...], list[int]] = {}
    for k, fnum in zip(keys, row_nums, strict=True):
        buckets.setdefault(k, []).append(fnum)
    dups = [(k, filas) for k, filas in buckets.items() if len(filas) > 1]
    if dups:
        detalle = "; ".join(f"{fmt_key(k)} en filas {filas}" for k, filas in sorted(dups)[:10])
        raise ValueError(f"{label}: {detalle}.")


def _extract_group_scalar(
    sub: pd.DataFrame,
    col: str | None,
    uid: str,
    mom_opt: str | None,
    *,
    min_val: float,
    max_val: float,
) -> tuple[float | None, dict[str, Any] | None]:
    if not col:
        return None, None
    resolved: float | None = None
    for _, r in sub.iterrows():
        if not _is_missing(r[col]):
            try:
                val = _parse_float_strict(r[col], col, min_val=min_val, max_val=max_val)
            except ValueError as exc:
                return None, _rechazo(int(r["_fila"]), uid, mom_opt, col, r[col], str(exc))
            if resolved is None:
                resolved = val
    return resolved, None


def _parse_medas_row(
    r: pd.Series, present: list[str], fila_n: int, uid: str, mom_opt: str | None
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    resp: dict[str, Any] = {}
    for f in present:
        try:
            if f in MEDAS14_BOOL_FIELDS:
                resp[f] = _parse_bool_strict(r[f], f)
            else:
                v = _parse_float_strict(r[f], f, allow_none=True, min_val=0.0, max_val=200.0)
                if v is not None:
                    resp[f] = v
        except ValueError as exc:
            return None, _rechazo(fila_n, uid, mom_opt, f, r[f], str(exc))
    return resp, None


def _medas_puntuar(resp: dict[str, Any], tag: str, avisos: list[str]) -> tuple[int | None, str | None]:
    """MEDAS-14 solo si están los 14 ítems; con huecos deja vacío y avisa (no cuentan como «no cumple»)."""
    faltan = [f for f in MEDAS14_FIELDS if f not in resp]
    if faltan:
        avisos.append(
            f"{tag} MEDAS-14 incompleto (faltan: {', '.join(faltan)}): medas14 y medas14_categoria quedan vacíos; "
            "un ítem vacío no se cuenta como «no cumple»."
        )
        return None, None
    med = encuestas.calcular_medas14(resp)
    return int(med.puntuacion), med.categoria


def _medas_categoria_desde_puntos(puntos: int | None) -> str | None:
    if puntos is None:
        return None
    cfg = encuestas.cargar_config_adherencia().get("medas14", {})
    adh_min = int(cfg.get("adherente_min", 9))
    par_min = int(cfg.get("parcial_min", 7))
    return "adherente" if puntos >= adh_min else ("parcial" if puntos >= par_min else "no_adherente")


def _fila_nutrientes_oa(
    uid: str,
    momento: str | None,
    survey_type: str,
    res: dict[str, Any],
    *,
    con_peso_col: bool,
    con_peso_fila: bool,
) -> dict[str, Any]:
    media = res.get("media") or {}
    row: dict[str, Any] = {"unit_id": uid}
    if momento is not None:
        row["momento"] = momento
    row["tipo_encuesta"] = survey_type
    if survey_type == "diary":
        row["dias_n"] = int(media.get("dias", 0))
    else:
        row["items_activos_n"] = int(res.get("items_activos", 0))
    row["energia_kcal"] = round(float(media.get("kcal", 0.0)), 2)
    row["proteina_g"] = round(float(media.get("proteina", 0.0)), 2)
    if con_peso_col:
        row["proteina_g_kg"] = round(float(media.get("proteina_gkg", 0.0)), 3) if con_peso_fila else None
    row["leu_mg"] = round(float(media.get("leu", 0.0)), 2)
    row["ile_mg"] = round(float(media.get("ile", 0.0)), 2)
    row["val_mg"] = round(float(media.get("val", 0.0)), 2)
    row["bcaa_total_mg"] = round(float(media.get("bcaa_mg", 0.0)), 2)
    if con_peso_col:
        row["leu_mg_kg"] = round(float(media.get("leu_mgkg", 0.0)), 2) if con_peso_fila else None
        row["ile_mg_kg"] = round(float(media.get("ile_mgkg", 0.0)), 2) if con_peso_fila else None
        row["val_mg_kg"] = round(float(media.get("val_mgkg", 0.0)), 2) if con_peso_fila else None
        row["bcaa_total_mg_kg"] = round(float(media.get("bcaa_mgkg", 0.0)), 2) if con_peso_fila else None
    row.update(
        {
            "grasa_g": round(float(media.get("grasa", 0.0)), 2),
            "hc_g": round(float(media.get("hc", 0.0)), 2),
            "fibra_g": round(float(media.get("fibra", 0.0)), 2),
            "sodio_mg": round(float(media.get("sodio", 0.0)), 2),
            "potasio_mg": round(float(media.get("potasio", 0.0)), 2),
            "fosforo_mg": round(float(media.get("fosforo", 0.0)), 2),
        }
    )
    return row


def _dia_clave(val: Any) -> str:
    """Clave de comparación del día: numérica si es entero (`1`, `01` y `1.0` coinciden); si no, el texto."""
    try:
        d = _parse_int_strict(val, "dia")
    except ValueError:
        return str(val).strip()
    return str(d)


def _procesar_diary(
    df: pd.DataFrame,
    row_nums: list[int],
    uids: pd.Series,
    momentos: pd.Series | None,
    comp: composicion.Composicion,
    peso_kg_defecto: float | None,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    c_al = _col_alias(df, "alimento", "food")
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

    # Bloquea duplicados exactos (unit_id, momento, dia, comida, alimento) citando filas 1-based
    dup_keys: list[tuple[str, ...]] = []
    for idx in range(len(df)):
        uid = str(uids.iloc[idx])
        mom = str(momentos.iloc[idx]) if momentos is not None else ""
        dia_k = "1" if not c_dia or _is_missing(df[c_dia].iloc[idx]) else _dia_clave(df[c_dia].iloc[idx])
        com_k = "C" if not c_com or _is_missing(df[c_com].iloc[idx]) else str(df[c_com].iloc[idx]).strip()
        al_k = "" if _is_missing(df[c_al].iloc[idx]) else str(df[c_al].iloc[idx]).strip()
        dup_keys.append((uid, mom, dia_k, com_k, al_k))
    _check_duplicates(
        dup_keys,
        row_nums,
        "registro duplicado en diario (mismo unit_id, momento, día, comida y alimento)",
        lambda k: f"{k[0]}{f' (momento={k[1]})' if k[1] else ''} día={k[2]} comida={k[3]} «{k[4]}»",
    )

    work = df.copy()
    work["_fila"] = row_nums
    work["_uid"] = uids
    work["_mom"] = momentos if momentos is not None else ""
    keys = sorted(set(zip(work["_uid"], work["_mom"], strict=True)))
    con_peso_global = (c_peso is not None) or (peso_kg_defecto is not None)
    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    rechazadas: list[dict[str, Any]] = []

    for uid, mom in keys:
        sub = work[(work["_uid"] == uid) & (work["_mom"] == mom)]
        mom_opt = mom if momentos is not None else None
        peso_res, bad = _extract_group_scalar(sub, c_peso, uid, mom_opt, min_val=10.0, max_val=300.0)
        if bad is not None:
            rechazadas.append(bad)
            continue
        lbm, bad = _extract_group_scalar(sub, c_lbm, uid, mom_opt, min_val=10.0, max_val=200.0)
        if bad is not None:
            rechazadas.append(bad)
            continue
        peso = peso_res if peso_res is not None else (float(peso_kg_defecto) if peso_kg_defecto is not None else 70.0)

        registros: list[dict[str, Any]] = []
        for _, r in sub.iterrows():
            fila_n = int(r["_fila"])
            if _is_missing(r[c_al]):
                bad = _rechazo(fila_n, uid, mom_opt, c_al, r[c_al], f"campo obligatorio «{c_al}» vacío")
                break
            try:
                g_val = _parse_float_strict(r[c_g], c_g, min_val=0.0001, max_val=10000.0)
                assert g_val is not None
            except ValueError as exc:
                bad = _rechazo(fila_n, uid, mom_opt, c_g, r[c_g], str(exc))
                break
            dia_val = 1
            if c_dia and not _is_missing(r[c_dia]):
                try:
                    d_parsed = _parse_int_strict(r[c_dia], c_dia, min_val=1, max_val=365)
                    assert d_parsed is not None
                    dia_val = d_parsed
                except ValueError as exc:
                    bad = _rechazo(fila_n, uid, mom_opt, c_dia, r[c_dia], str(exc))
                    break
            registros.append(
                {
                    "participante": uid,
                    "dia": dia_val,
                    "comida": str(r[c_com]).strip() if c_com and not _is_missing(r[c_com]) else "C",
                    "alimento": str(r[c_al]).strip(),
                    "gramos": g_val,
                    "unidad": str(r[c_uni]).strip() if c_uni and not _is_missing(r[c_uni]) else "g",
                    "estado": str(r[c_est]).strip() if c_est and not _is_missing(r[c_est]) else "crudo",
                    "tecnica": str(r[c_tec]).strip() if c_tec and not _is_missing(r[c_tec]) else "",
                }
            )
        if bad is not None:
            rechazadas.append(bad)
            continue
        res = encuestas.calcular_registro_diario(registros, comp, peso_kg=peso, masa_magra_kg=lbm)
        for av in res.get("avisos") or []:
            avisos.append(f"[{uid}{f'/{mom}' if mom else ''}] {av}")
        if not res.get("media"):
            rechazadas.append(
                _rechazo(
                    int(sub["_fila"].iloc[0]),
                    uid,
                    mom_opt,
                    c_al,
                    registros[0]["alimento"],
                    "ningún alimento del participante pudo resolverse en el catálogo ni en FDC",
                )
            )
            continue
        con_peso_fila = (peso_res is not None) or (peso_kg_defecto is not None)
        rows_out.append(
            _fila_nutrientes_oa(uid, mom_opt, "diary", res, con_peso_col=con_peso_global, con_peso_fila=con_peso_fila)
        )
    return rows_out, avisos, rechazadas


def _procesar_ffq(
    df: pd.DataFrame,
    row_nums: list[int],
    uids: pd.Series,
    momentos: pd.Series | None,
    comp: composicion.Composicion,
    peso_kg_defecto: float | None,
    ventana: str,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    c_al = _col_alias(df, "alimento", "food")
    c_rac = _col_alias(df, "racion_g", "portion_g", "serving_g")
    c_freq = _col_alias(df, "frecuencia", "frequency")
    if not c_al or not c_rac or not c_freq:
        raise ValueError("El FFQ por lotes requiere columnas «alimento», «racion_g» y «frecuencia».")
    c_est = _col_alias(df, "estado", "state")
    c_peso = _col_alias(df, "peso_kg", "weight_kg", "peso")

    ffq_keys = [
        (
            str(uids.iloc[i]),
            str(momentos.iloc[i]) if momentos is not None else "",
            "" if _is_missing(df[c_al].iloc[i]) else str(df[c_al].iloc[i]).strip(),
        )
        for i in range(len(df))
    ]
    _check_duplicates(
        ffq_keys,
        row_nums,
        "unit_id duplicado en el mismo momento en FFQ",
        lambda k: f"{k[0]}{f' (momento={k[1]})' if k[1] else ''} ítem «{k[2]}»",
    )

    work = df.copy()
    work["_fila"] = row_nums
    work["_uid"] = uids
    work["_mom"] = momentos if momentos is not None else ""
    keys = sorted(set(zip(work["_uid"], work["_mom"], strict=True)))
    con_peso_global = (c_peso is not None) or (peso_kg_defecto is not None)
    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    rechazadas: list[dict[str, Any]] = []

    for uid, mom in keys:
        sub = work[(work["_uid"] == uid) & (work["_mom"] == mom)]
        mom_opt = mom if momentos is not None else None
        peso_res, bad = _extract_group_scalar(sub, c_peso, uid, mom_opt, min_val=10.0, max_val=300.0)
        if bad is not None:
            rechazadas.append(bad)
            continue
        peso = peso_res if peso_res is not None else (float(peso_kg_defecto) if peso_kg_defecto is not None else 70.0)

        respuestas: list[dict[str, Any]] = []
        for _, r in sub.iterrows():
            fila_n = int(r["_fila"])
            if _is_missing(r[c_al]):
                bad = _rechazo(fila_n, uid, mom_opt, c_al, r[c_al], f"campo obligatorio «{c_al}» vacío")
                break
            try:
                rac_val = _parse_float_strict(r[c_rac], c_rac, min_val=0.0001, max_val=5000.0)
                assert rac_val is not None
            except ValueError as exc:
                bad = _rechazo(fila_n, uid, mom_opt, c_rac, r[c_rac], str(exc))
                break
            if _is_missing(r[c_freq]):
                bad = _rechazo(fila_n, uid, mom_opt, c_freq, r[c_freq], f"campo obligatorio «{c_freq}» vacío")
                break
            freq_raw = str(r[c_freq]).strip().lower()
            if freq_raw not in _FFQ_FREQ_MAP:
                valid_f = ", ".join(encuestas.FRECUENCIAS_FFQ.keys())
                bad = _rechazo(
                    fila_n, uid, mom_opt, c_freq, r[c_freq], f"frecuencia FFQ desconocida «{r[c_freq]}» (válidas: {valid_f})"
                )
                break
            respuestas.append(
                {
                    "participante": uid,
                    "alimento": str(r[c_al]).strip(),
                    "racion_g": rac_val,
                    "frecuencia": _FFQ_FREQ_MAP[freq_raw],
                    "estado": str(r[c_est]).strip() if c_est and not _is_missing(r[c_est]) else "crudo",
                }
            )
        if bad is not None:
            rechazadas.append(bad)
            continue
        res = encuestas.calcular_ffq_predimed(respuestas, comp, peso_kg=peso, ventana=ventana)
        for av in res.get("avisos") or []:
            avisos.append(f"[{uid}{f'/{mom}' if mom else ''}] {av}")
        if res.get("items_activos", 0) > 0 and not res.get("media"):
            rechazadas.append(
                _rechazo(
                    int(sub["_fila"].iloc[0]),
                    uid,
                    mom_opt,
                    c_al,
                    respuestas[0]["alimento"],
                    "ningún ítem FFQ del participante pudo resolverse en el catálogo ni en FDC",
                )
            )
            continue
        con_peso_fila = (peso_res is not None) or (peso_kg_defecto is not None)
        rows_out.append(
            _fila_nutrientes_oa(uid, mom_opt, "ffq", res, con_peso_col=con_peso_global, con_peso_fila=con_peso_fila)
        )
    return rows_out, avisos, rechazadas


def _procesar_medas14(
    df: pd.DataFrame, row_nums: list[int], uids: pd.Series, momentos: pd.Series | None
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    um_keys = [(str(uids.iloc[i]), str(momentos.iloc[i]) if momentos is not None else "") for i in range(len(df))]
    _check_duplicates(
        um_keys,
        row_nums,
        "unit_id duplicado en el mismo momento",
        lambda k: f"{k[0]}{f' (momento={k[1]})' if k[1] else ''}",
    )
    present = [f for f in MEDAS14_FIELDS if f in df.columns]
    if not present:
        raise ValueError(
            f"La tabla MEDAS-14 no contiene ninguna de las 14 columnas esperadas (p. ej. {MEDAS14_FIELDS[0]}…)."
        )
    work = df.copy()
    work["_fila"] = row_nums
    work["_uid"] = uids
    work["_mom"] = momentos if momentos is not None else ""
    work = work.sort_values(by=["_uid", "_mom"], kind="mergesort")

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    rechazadas: list[dict[str, Any]] = []
    for _, r in work.iterrows():
        uid = str(r["_uid"])
        mom_opt = str(r["_mom"]) if momentos is not None else None
        resp, bad = _parse_medas_row(r, present, int(r["_fila"]), uid, mom_opt)
        if bad is not None or resp is None:
            if bad is not None:
                rechazadas.append(bad)
            continue
        tag = f"[{uid}{f'/{mom_opt}' if mom_opt else ''}]"
        pts, cat = _medas_puntuar(resp, tag, avisos)
        rec: dict[str, Any] = {"unit_id": uid}
        if mom_opt is not None:
            rec["momento"] = mom_opt
        rec["medas14"] = pts
        rec["medas14_categoria"] = cat
        rows_out.append(rec)
    return rows_out, avisos, rechazadas


_COLUMNAS_ENTERAS = frozenset({"proteina_ok", "maroni_ok", "medas14", "dias_n", "items_activos_n"})


def _bool_to_bin(val: bool | None) -> int | None:
    if val is None:
        return None
    return 1 if bool(val) else 0


def _procesar_adherence(
    df: pd.DataFrame,
    row_nums: list[int],
    uids: pd.Series,
    momentos: pd.Series | None,
    peso_kg_defecto: float | None,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    um_keys = [(str(uids.iloc[i]), str(momentos.iloc[i]) if momentos is not None else "") for i in range(len(df))]
    _check_duplicates(
        um_keys,
        row_nums,
        "unit_id duplicado en el mismo momento",
        lambda k: f"{k[0]}{f' (momento={k[1]})' if k[1] else ''}",
    )
    cfg_adh = encuestas.cargar_config_adherencia()
    valid_brazos = set((cfg_adh.get("proteina") or {}).get("objetivo_gkg", {}).keys())

    c_brazo = _col_alias(df, "brazo", "arm")
    c_peso = _col_alias(df, "peso_kg", "weight_kg", "peso")
    c_nuu = _col_alias(df, "nuu_g_dia", "nuu_g_d", "uun_g_d")
    c_med_pts = _col_alias(df, "medas14_puntos", "medas14_score_pts", "medas14")
    c_prot_list = _col_alias(df, "proteinas_diarias_g", "daily_protein_g")
    c_kcal_list = _col_alias(df, "kcal_diarias", "daily_kcal")
    medas_present = [f for f in MEDAS14_FIELDS if f in df.columns]

    work = df.copy()
    work["_fila"] = row_nums
    work["_uid"] = uids
    work["_mom"] = momentos if momentos is not None else ""
    work = work.sort_values(by=["_uid", "_mom"], kind="mergesort")

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    rechazadas: list[dict[str, Any]] = []

    for _, r in work.iterrows():
        uid = str(r["_uid"])
        mom = str(r["_mom"])
        mom_opt = mom if momentos is not None else None
        tag = f"[{uid}{f'/{mom}' if mom else ''}]"
        fila_n = int(r["_fila"])

        try:
            peso_parsed = (
                _parse_float_strict(r[c_peso], c_peso, allow_none=True, min_val=10.0, max_val=300.0)
                if c_peso
                else None
            )
        except ValueError as exc:
            rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_peso or "peso_kg", r[c_peso], str(exc)))
            continue
        peso = peso_parsed if peso_parsed is not None else peso_kg_defecto

        brazo: str | None = (
            str(r[c_brazo]).strip().lower() if c_brazo and not _is_missing(r[c_brazo]) else None
        )
        if brazo is not None and valid_brazos and brazo not in valid_brazos:
            rechazadas.append(
                _rechazo(
                    fila_n,
                    uid,
                    mom_opt,
                    c_brazo or "brazo",
                    r[c_brazo],
                    f"brazo desconocido «{brazo}» (válidos: {', '.join(sorted(valid_brazos))})",
                )
            )
            continue

        try:
            nuu = (
                _parse_float_strict(r[c_nuu], c_nuu, allow_none=True, min_val=0.0, max_val=100.0)
                if c_nuu
                else None
            )
        except ValueError as exc:
            rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_nuu or "nuu_g_dia", r[c_nuu], str(exc)))
            continue

        med_pts: int | None = None
        med_cat: str | None = None
        if medas_present:
            resp, bad = _parse_medas_row(r, medas_present, fila_n, uid, mom_opt)
            if bad is not None or resp is None:
                if bad is not None:
                    rechazadas.append(bad)
                continue
            med_pts, med_cat = _medas_puntuar(resp, tag, avisos)
        elif c_med_pts and not _is_missing(r[c_med_pts]):
            try:
                med_pts = _parse_int_strict(r[c_med_pts], c_med_pts, min_val=0, max_val=14)
            except ValueError as exc:
                rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_med_pts, r[c_med_pts], str(exc)))
                continue

        try:
            prots = _parse_float_list_strict(r, df, c_prot_list, "proteina_d", c_prot_list or "proteina_d")
            kcals = _parse_float_list_strict(r, df, c_kcal_list, "kcal_d", c_kcal_list or "kcal_d")
        except ValueError as exc:
            rechazadas.append(_rechazo(fila_n, uid, mom_opt, "proteina_d/kcal_d", None, str(exc)))
            continue

        rec: dict[str, Any] = {"unit_id": uid}
        if mom_opt is not None:
            rec["momento"] = mom_opt

        if prots and peso is not None and brazo is not None:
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
                    "brazo": adh.brazo,
                    "adherencia_clase": adh.clasificacion,
                    "proteina_media_g_kg": adh.proteina_media_gkg,
                    "proteina_ok": _bool_to_bin(adh.proteina_ok),
                    "maroni_proteina_g": adh.maroni_proteina_g,
                    "maroni_ok": _bool_to_bin(adh.maroni_ok),
                    "medas14": adh.medas14,
                    "medas14_categoria": med_cat or adh.medas14_estado,
                }
            )
            for nota in adh.notas:
                avisos.append(f"{tag} {nota}")
        else:
            if prots and peso is None:
                avisos.append(f"{tag} sin peso_kg: se omiten proteina_media_g_kg, proteina_ok y Maroni.")
            if prots and brazo is None:
                avisos.append(f"{tag} sin brazo asignado: se omite clasificación de adherencia proteica.")
            if nuu is not None and peso is None:
                avisos.append(f"{tag} sin peso_kg: no se puede calcular proteína de Maroni.")
            prot_mean_gkg = round((sum(prots) / len(prots)) / peso, 2) if (prots and peso is not None) else None
            maroni = encuestas.proteina_maroni(nuu, peso) if (nuu is not None and peso is not None) else None
            if med_pts is None and maroni is None and prot_mean_gkg is None:
                rechazadas.append(
                    _rechazo(
                        fila_n, uid, mom_opt, "adherencia", None,
                        f"participante «{uid}» sin datos evaluables (faltan proteínas+peso, NUU+peso o MEDAS-14)",
                    )
                )
                continue
            rec.update(
                {
                    "brazo": brazo,
                    "adherencia_clase": None,
                    "proteina_media_g_kg": prot_mean_gkg,
                    "proteina_ok": None,
                    "maroni_proteina_g": maroni,
                    "maroni_ok": None,
                    "medas14": med_pts,
                    "medas14_categoria": med_cat or _medas_categoria_desde_puntos(med_pts),
                }
            )
        rows_out.append(rec)
    return rows_out, avisos, rechazadas


def _apply_column_prefix(rows: list[dict[str, Any]], prefijo: str) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Prefija las columnas de medida (nunca `unit_id` ni `momento`) para combinar varias encuestas en `oa`."""
    if not prefijo:
        return rows, {}
    renames: dict[str, str] = {}
    out: list[dict[str, Any]] = []
    for r in rows:
        nr: dict[str, Any] = {}
        for k, v in r.items():
            if k in ("unit_id", "momento"):
                nr[k] = v
            else:
                nk = f"{prefijo}_{k}"
                renames[nk] = k
                nr[nk] = v
        out.append(nr)
    return out, renames


def _generar_diccionario_csv(cols: list[str], orig_by_col: dict[str, str]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["variable", "tipo", "unidad", "descripcion"])
    for c in cols:
        base_c = orig_by_col.get(c, c)
        tipo, unidad, desc = COLUMN_META.get(base_c, ("string", "", f"Variable {c}"))
        writer.writerow([c, tipo, unidad, desc])
    return buf.getvalue().encode("utf-8")


def _generar_roles_yaml(cols: list[str], csv_name: str, orig_by_col: dict[str, str] | None = None) -> bytes:
    lines = [
        f"# Roles para `oa import <proyecto> {csv_name} --capa clinica --formato mixed --roles roles.yaml`",
        "columns:",
    ]
    for c in cols:
        if c == "unit_id":
            role = "unit_id"
        elif c == "momento":
            role = "design:time"
        elif (orig_by_col or {}).get(c, c) == "tipo_encuesta":
            role = "ignore"  # constante por fichero: no es covariable de análisis
        else:
            role = "clinical:covariate"
        lines.append(f"  {c}: {role}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _write_bundle(
    *,
    salida_dir: Path | None,
    salida_csv: Path | None,
    manifiesto_json: Path | None,
    csv_name: str,
    rows_out: list[dict[str, Any]],
    csv_bytes: bytes,
    output_sha: str,
    dict_bytes: bytes,
    dict_sha: str,
    roles_bytes: bytes,
    roles_sha: str,
) -> tuple[Path | None, Path | None, Path | None, Path | None, dict[str, dict[str, str]]]:
    out_csv_path: Path | None = None
    dict_path: Path | None = None
    roles_path: Path | None = None
    man_path: Path | None = Path(manifiesto_json) if manifiesto_json is not None else None

    if salida_dir is not None:
        out_root = Path(salida_dir)
        out_root.mkdir(parents=True, exist_ok=True)
        out_csv_path = out_root / csv_name
        dict_path = out_root / "diccionario.csv"
        roles_path = out_root / "roles.yaml"
        if man_path is None:
            man_path = out_root / "manifest.json"
    elif salida_csv is not None:
        out_csv_path = Path(salida_csv)
        out_csv_path.parent.mkdir(parents=True, exist_ok=True)

    rel_base = man_path.parent if man_path is not None else (out_csv_path.parent if out_csv_path else None)
    salidas_meta: dict[str, dict[str, str]] = {}

    if out_csv_path is not None:
        if rows_out:
            out_csv_path.write_bytes(csv_bytes)
            salidas_meta[out_csv_path.name] = {
                "file": out_csv_path.name,
                "path": _rel_path(out_csv_path, rel_base),
                "sha256": output_sha,
            }
        else:
            # Evita dejar un CSV antiguo de una ejecución previa junto a un manifiesto sin filas válidas
            out_csv_path.unlink(missing_ok=True)
    if dict_path is not None:
        dict_path.write_bytes(dict_bytes)
        salidas_meta["diccionario.csv"] = {
            "file": dict_path.name,
            "path": _rel_path(dict_path, rel_base),
            "sha256": dict_sha,
        }
    if roles_path is not None:
        roles_path.write_bytes(roles_bytes)
        salidas_meta["roles.yaml"] = {
            "file": roles_path.name,
            "path": _rel_path(roles_path, rel_base),
            "sha256": roles_sha,
        }
    return out_csv_path, dict_path, roles_path, man_path, salidas_meta


def procesar_lote_encuestas(
    entrada: Path,
    tipo: str = "auto",
    *,
    salida_dir: Path | None = None,
    salida_csv: Path | None = None,
    manifiesto_json: Path | None = None,
    hoja: str | int | None = None,
    columna_id: str = "unit_id",
    columna_momento: str | None = None,
    columna_visita: str | None = None,
    peso_kg_defecto: float | None = None,
    ventana: str = "1_ano",
    catalogo: str = "base",
    prefijo: str | None = None,
    estricto: bool = False,
    incluir_filas: bool = False,
) -> dict[str, Any]:
    """Procesa un Excel/CSV de N participantes y emite paquete reproducible para `oa import`."""
    in_path = Path(entrada)
    input_sha = sha256_file(in_path)
    pref_clean = normalizar_prefijo(prefijo)
    tipo_hint = normalizar_tipo(tipo, df=None)
    df_in, row_nums, hoja_resuelta, numeric_cells = _leer_tabla_lote(in_path, hoja=hoja, tipo_hint=tipo_hint)
    if df_in.empty:
        raise ValueError("La tabla de entrada está vacía.")

    tipo_norm = normalizar_tipo(tipo_hint, df=df_in)
    col_mom_req = columna_momento if columna_momento is not None else columna_visita
    uids, momentos, mom_col_name, id_avisos = _extraer_ids_y_momentos(
        df_in, row_nums, numeric_cells, columna_id=columna_id, columna_momento=col_mom_req, estricto=estricto
    )
    comp = composicion.cargar(catalogo=catalogo) if tipo_norm in ("diary", "ffq") else None

    if tipo_norm == "diary":
        assert comp is not None
        rows_raw, avisos, rechazadas = _procesar_diary(df_in, row_nums, uids, momentos, comp, peso_kg_defecto)
    elif tipo_norm == "ffq":
        assert comp is not None
        rows_raw, avisos, rechazadas = _procesar_ffq(df_in, row_nums, uids, momentos, comp, peso_kg_defecto, ventana)
    elif tipo_norm == "medas14":
        rows_raw, avisos, rechazadas = _procesar_medas14(df_in, row_nums, uids, momentos)
    else:
        rows_raw, avisos, rechazadas = _procesar_adherence(df_in, row_nums, uids, momentos, peso_kg_defecto)

    avisos = id_avisos + avisos
    rows_out, orig_by_col = _apply_column_prefix(rows_raw, pref_clean)
    errores = [_format_rechazo(r) for r in rechazadas]

    out_df = pd.DataFrame(rows_out)
    for col in out_df.columns:
        if _COLUMNAS_ENTERAS.intersection({col, orig_by_col.get(col, col)}):
            out_df[col] = out_df[col].astype("Int64")  # sin «1.0»/«9.0» cuando hay vacíos
    cols = list(out_df.columns) if not out_df.empty else (["unit_id", "momento"] if momentos is not None else ["unit_id"])
    csv_name = f"{pref_clean}_ingesta_por_unidad.csv" if pref_clean else "ingesta_por_unidad.csv"
    buf = io.StringIO()
    out_df.to_csv(buf, index=False, lineterminator="\n")
    csv_bytes = buf.getvalue().encode("utf-8")
    output_sha = sha256_bytes(csv_bytes)
    dict_bytes = _generar_diccionario_csv(cols, orig_by_col)
    dict_sha = sha256_bytes(dict_bytes)
    roles_bytes = _generar_roles_yaml(cols, csv_name, orig_by_col)
    roles_sha = sha256_bytes(roles_bytes)

    out_csv_path, dict_path, roles_path, man_path, salidas_meta = _write_bundle(
        salida_dir=salida_dir,
        salida_csv=salida_csv,
        manifiesto_json=manifiesto_json,
        csv_name=csv_name,
        rows_out=rows_out,
        csv_bytes=csv_bytes,
        output_sha=output_sha,
        dict_bytes=dict_bytes,
        dict_sha=dict_sha,
        roles_bytes=roles_bytes,
        roles_sha=roles_sha,
    )

    rel_base = man_path.parent if man_path is not None else (out_csv_path.parent if out_csv_path else None)
    units = {c: UNITS_BY_COLUMN.get(orig_by_col.get(c, c), "") for c in cols}
    exit_code = EXIT_OK if not rechazadas else (EXIT_BLOCKED if (estricto or not rows_out) else EXIT_PARTIAL_REJECTED)
    estado = "ok" if not rechazadas else ("sin_filas_validas" if not rows_out else "parcial_con_rechazos")

    manifest_doc: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "nutricraft_version": __version__,
        "tipo": tipo_norm,
        "prefijo": pref_clean or None,
        "estado": estado,
        "exit_code": exit_code,
        "catalogo": catalogo if comp is not None else None,
        "capa_composicion": comp.fuente if comp is not None else None,
        "citas_composicion": dict(comp.citas) if comp is not None else {},
        "ventana": ventana if tipo_norm == "ffq" else None,
        "oa_import_contract": {
            "format": "mixed",
            "id_column": "unit_id",
            "id_role": "unit_id",
            "time_column": "momento" if momentos is not None else None,
            "prefijo": pref_clean or None,
            "exit_codes": {
                "0": "ok: todas las filas procesadas",
                "2": "bloqueado: --estricto con filas rechazadas, sin filas validas o error de entrada",
                "3": "parcial: paquete escrito con filas rechazadas (ver filas_rechazadas en el manifiesto)",
            },
            "design_reserved_columns": ["unit_id", "momento"],
            "design_note": (
                "oa aplica roles.yaml por nombre de columna en todas las tablas del proyecto: en la tabla de "
                "diseno las columnas de sujeto/tiempo no pueden llamarse unit_id ni momento."
            ),
            "roles_file": _rel_path(roles_path, rel_base) if roles_path is not None else None,
            "csv_file": csv_name,
        },
        "entrada": {
            "file": in_path.name,
            "path": _rel_path(in_path, rel_base),
            "sha256": input_sha,
            "hoja": hoja_resuelta,
            "columna_id": columna_id,
            "columna_momento": mom_col_name,
            "n_filas": len(df_in),
        },
        "salidas": salidas_meta,
        "n_input_rows": len(df_in),
        "n_units": int(out_df["unit_id"].nunique()) if not out_df.empty else 0,
        "n_output_rows": len(out_df),
        "n_filas_rechazadas": len(rechazadas),
        "columns": cols,
        "units": units,
        "input_sha256": input_sha,
        "output_sha256": output_sha if rows_out else None,
        "diccionario_sha256": dict_sha if dict_path is not None else None,
        "roles_sha256": roles_sha if roles_path is not None else None,
        "filas_rechazadas": rechazadas,
        "errores": errores,
        "avisos": avisos,
    }

    man_sha: str | None = None
    if man_path is not None:
        man_path.parent.mkdir(parents=True, exist_ok=True)
        man_bytes = (json.dumps(manifest_doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        man_path.write_bytes(man_bytes)
        man_sha = sha256_bytes(man_bytes)

    # La respuesta devuelta a CLI/MCP nunca incluye `rows` ni valores individuales de pacientes
    result: dict[str, Any] = {
        **manifest_doc,
        "input_path": str(in_path),
        "output_dir": str(salida_dir) if salida_dir is not None else None,
        "output_path": str(out_csv_path) if (out_csv_path is not None and rows_out) else None,
        "diccionario_path": str(dict_path) if dict_path is not None else None,
        "roles_path": str(roles_path) if roles_path is not None else None,
        "manifest_path": str(man_path) if man_path is not None else None,
        "manifest_sha256": man_sha,
    }
    if incluir_filas:
        result["rows"] = rows_out

    if rechazadas and (estricto or not rows_out):
        raise LoteRechazadoError(
            f"Lote rechazado con {len(rechazadas)} fila(s) inválida(s): " + "; ".join(errores[:5]),
            filas_rechazadas=rechazadas,
            manifest_path=result.get("manifest_path"),
        )
    return result
