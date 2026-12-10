"""Procesado por lotes de encuestas dietéticas para N participantes (H-002 · Bloque C).

Reutiliza directamente las funciones clínicas validadas de `encuestas.py` (`calcular_registro_diario`,
`calcular_ffq_predimed`, `calcular_medas14`, `proteina_maroni`, `evaluar_adherencia`) sobre ficheros
Excel (`.xlsx`) o CSV/TSV de múltiples participantes y momentos, generando un paquete reproducible
importable por `oa import --formato mixed --roles roles.yaml`:

- `ingesta_por_unidad.csv` (con `unit_id`, `momento` opcional y columnas con unidades explícitas)
- `diccionario.csv` (`variable,tipo,unidad,descripcion`)
- `manifest.json` (versión de NutriCraft, catálogo y capa de composición, SHA-256 de entrada y salidas,
  `filas_rechazadas` con motivo)
- `roles.yaml` (listo para `oa import ... --roles roles.yaml`)

Reglas de integridad (H-002 C2–C3):
- Nunca inventa ni transforma `unit_id`: exige la columna, preserva la cadena literal (p. ej. `"001"`).
- Un `unit_id` repetido en el mismo `momento` (en tablas por participante, o mismo alimento repetido
  dentro del mismo `unit_id` + `momento` en FFQ) bloquea el lote indicando las filas exactas.
- Un participante con un campo inválido (gramos/ración negativos o no numéricos, frecuencia FFQ no
  reconocida, peso fuera de rango, brazo desconocido, MEDAS-14 inválido) se rechaza con motivo claro
  y queda registrado en `manifest.json` (`filas_rechazadas`).
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from . import __version__, composicion, encuestas

SCHEMA_VERSION = "nutricraft.survey_batch.v1"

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
    "proteina_ok": ("boolean", "booleano", "Cumple criterio de dias minimos en rango proteico objetivo"),
    "maroni_proteina_g": ("numeric", "g/dia", "Ingesta proteica estimada por formula de Maroni desde NUU 24 h"),
    "maroni_ok": ("boolean", "booleano", "Coherencia entre proteina estimada por Maroni y registro dietetico"),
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
_FFQ_FREQ_MAP = {k.strip().lower(): k for k in encuestas.FRECUENCIAS_FFQ}


class LoteRechazadoError(ValueError):
    """Error cuando el lote contiene filas rechazadas en modo estricto o sin filas válidas."""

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


def _col_alias(df: pd.DataFrame, *cands: str) -> str | None:
    lower_map = {c.lower(): c for c in df.columns}
    for cand in cands:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def _portable_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path)


def _format_rechazo(r: dict[str, Any]) -> str:
    mom = r.get("momento")
    mom_txt = f", momento={mom}" if mom else ""
    return f"Fila {r['fila']} (unit_id={r['unit_id']}{mom_txt}, campo={r['campo']}): {r['motivo']}"


def normalizar_tipo(tipo: str, df: pd.DataFrame | None = None) -> str:
    key = str(tipo or "auto").strip().lower()
    if key not in TIPOS_ALIAS:
        valid = ", ".join(sorted({"auto", "encuesta", "diary", "ffq", "medas14", "adherence"}))
        raise ValueError(f"Tipo de encuesta por lotes no admitido «{tipo}» (usa: {valid}).")
    norm = TIPOS_ALIAS[key]
    if norm in ("auto", "encuesta", "adherencia_auto"):
        if df is None:
            return norm
        is_ffq = bool(_col_alias(df, "frecuencia", "frequency") and _col_alias(df, "racion_g", "portion_g", "serving_g"))
        is_diary = bool(_col_alias(df, "alimento", "food", "id") and _col_alias(df, "gramos", "grams", "amount_g"))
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
        if is_ffq:
            return "ffq"
        if is_diary:
            return "diary"
        if is_adh:
            return "adherence"
        if is_medas:
            return "medas14"
        raise ValueError(
            "No se puede autodetectar el tipo de tabla: indica --tipo {diary|ffq|medas14|adherence}."
        )
    return norm


def _resolver_hoja_excel(entrada: Path, hoja: str | int | None, tipo_hint: str) -> str | int:
    if hoja is not None:
        return hoja
    with pd.ExcelFile(entrada) as xf:
        names = [str(s) for s in xf.sheet_names]
    if len(names) <= 1:
        return 0
    lower_map = {n.strip().lower(): n for n in names}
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
    return 0


def _leer_tabla_lote(
    entrada: Path,
    hoja: str | int | None = None,
    columna_id: str = "unit_id",
    tipo_hint: str = "auto",
) -> tuple[pd.DataFrame, str | int | None]:
    if not entrada.is_file():
        raise FileNotFoundError(f"No existe el fichero de entrada: {entrada}")
    ext = entrada.suffix.lower()
    hoja_resuelta: str | int | None = None
    if ext in (".xlsx", ".xls"):
        hoja_resuelta = _resolver_hoja_excel(entrada, hoja, tipo_hint)
        df = pd.read_excel(entrada, sheet_name=hoja_resuelta, dtype={columna_id: str})
    elif ext == ".tsv":
        df = pd.read_csv(entrada, sep="\t", dtype={columna_id: str})
    elif ext in (".csv", ".txt"):
        df = pd.read_csv(entrada, sep=None, engine="python", dtype={columna_id: str})
    else:
        raise ValueError(f"Formato no admitido «{ext}»: usa .xlsx, .csv o .tsv.")
    df.columns = [str(c).strip() for c in df.columns]
    # Guardamos el número de fila real del fichero original (1-based, fila 1 = cabecera -> datos desde fila 2).
    df = df.reset_index(drop=True)
    return df, hoja_resuelta


def _extraer_ids_y_momentos(
    df: pd.DataFrame,
    columna_id: str = "unit_id",
    columna_momento: str | None = None,
) -> tuple[pd.Series, pd.Series | None, str | None]:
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
        m_ser = df[m_col].fillna("").astype(str).str.strip()
        vac_m = df[m_col].isna() | (m_ser == "") | (m_ser.str.lower() == "nan")
        if vac_m.any():
            filas = [int(i) + 2 for i in df.index[vac_m][:10]]
            raise ValueError(f"Valores vacíos en la columna de momento «{m_col}» (filas {filas}).")
        return limpios, m_ser, m_col
    return limpios, None, None


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    try:
        if pd.isna(val):
            return True
    except (TypeError, ValueError):
        pass
    return isinstance(val, str) and not val.strip()


def _parse_bool_strict(val: Any, campo: str) -> bool:
    if isinstance(val, bool):
        return val
    if _is_missing(val):
        raise ValueError(f"campo booleano «{campo}» vacío")
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if float(val) in (0.0, 1.0):
            return float(val) == 1.0
        raise ValueError(f"valor booleano inválido en «{campo}»: {val!r} (esperado 0/1 o sí/no)")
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


def _check_unique_unit_momento(uids: pd.Series, momentos: pd.Series | None) -> None:
    """Bloquea si hay un `unit_id` duplicado en el mismo `momento`, citando las filas exactas."""
    buckets: dict[tuple[str, str], list[int]] = {}
    for idx in range(len(uids)):
        uid = str(uids.iloc[idx])
        mom = str(momentos.iloc[idx]) if momentos is not None else ""
        buckets.setdefault((uid, mom), []).append(idx + 2)
    dups = [(k, filas) for k, filas in buckets.items() if len(filas) > 1]
    if dups:
        detalle = "; ".join(
            f"{uid}{f' (momento={mom})' if mom else ''} en filas {filas}"
            for (uid, mom), filas in sorted(dups)[:10]
        )
        raise ValueError(f"unit_id duplicado en el mismo momento: {detalle}.")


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


def _rechazo(
    fila: int,
    uid: str,
    momento: str | None,
    campo: str,
    valor: Any,
    motivo: str,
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


def _procesar_diary(
    df: pd.DataFrame,
    uids: pd.Series,
    momentos: pd.Series | None,
    comp: composicion.Composicion,
    peso_kg_defecto: float | None,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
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
    work["_fila"] = [i + 2 for i in range(len(df))]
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
        first_fila = int(sub["_fila"].iloc[0])

        # Validar peso y masa magra del participante
        peso_resuelto: float | None = None
        bad_row: dict[str, Any] | None = None
        if c_peso:
            for _, r in sub.iterrows():
                if not _is_missing(r[c_peso]):
                    try:
                        p_val = _parse_float_strict(r[c_peso], c_peso, min_val=10.0, max_val=300.0)
                    except ValueError as exc:
                        bad_row = _rechazo(int(r["_fila"]), uid, mom_opt, c_peso, r[c_peso], str(exc))
                        break
                    if peso_resuelto is None:
                        peso_resuelto = p_val
        if bad_row is not None:
            rechazadas.append(bad_row)
            continue

        peso = peso_resuelto if peso_resuelto is not None else (float(peso_kg_defecto) if peso_kg_defecto is not None else 70.0)

        lbm: float | None = None
        if c_lbm:
            for _, r in sub.iterrows():
                if not _is_missing(r[c_lbm]):
                    try:
                        l_val = _parse_float_strict(r[c_lbm], c_lbm, min_val=10.0, max_val=200.0)
                    except ValueError as exc:
                        bad_row = _rechazo(int(r["_fila"]), uid, mom_opt, c_lbm, r[c_lbm], str(exc))
                        break
                    if lbm is None:
                        lbm = l_val
        if bad_row is not None:
            rechazadas.append(bad_row)
            continue

        registros: list[dict[str, Any]] = []
        for _, r in sub.iterrows():
            fila_n = int(r["_fila"])
            if _is_missing(r[c_al]):
                bad_row = _rechazo(fila_n, uid, mom_opt, c_al, r[c_al], f"campo obligatorio «{c_al}» vacío")
                break
            al_txt = str(r[c_al]).strip()
            try:
                g_val = _parse_float_strict(r[c_g], c_g, min_val=0.0001, max_val=10000.0)
                assert g_val is not None
            except ValueError as exc:
                bad_row = _rechazo(fila_n, uid, mom_opt, c_g, r[c_g], str(exc))
                break
            dia_val = 1
            if c_dia and not _is_missing(r[c_dia]):
                try:
                    d_parsed = _parse_int_strict(r[c_dia], c_dia, min_val=1, max_val=365)
                    assert d_parsed is not None
                    dia_val = d_parsed
                except ValueError as exc:
                    bad_row = _rechazo(fila_n, uid, mom_opt, c_dia, r[c_dia], str(exc))
                    break
            registros.append(
                {
                    "participante": uid,
                    "dia": dia_val,
                    "comida": str(r[c_com]).strip() if c_com and not _is_missing(r[c_com]) else "C",
                    "alimento": al_txt,
                    "gramos": g_val,
                    "unidad": str(r[c_uni]).strip() if c_uni and not _is_missing(r[c_uni]) else "g",
                    "estado": str(r[c_est]).strip() if c_est and not _is_missing(r[c_est]) else "crudo",
                    "tecnica": str(r[c_tec]).strip() if c_tec and not _is_missing(r[c_tec]) else "",
                }
            )
        if bad_row is not None:
            rechazadas.append(bad_row)
            continue
        if not registros:
            rechazadas.append(_rechazo(first_fila, uid, mom_opt, c_al, None, "sin registros válidos de alimentos"))
            continue

        res = encuestas.calcular_registro_diario(registros, comp, peso_kg=peso, masa_magra_kg=lbm)
        for av in res.get("avisos") or []:
            avisos.append(f"[{uid}{f'/{mom}' if mom else ''}] {av}")
        if not res.get("media"):
            rechazadas.append(
                _rechazo(
                    first_fila,
                    uid,
                    mom_opt,
                    c_al,
                    registros[0]["alimento"],
                    "ningún alimento del participante pudo resolverse en el catálogo ni en FDC",
                )
            )
            continue
        con_peso_fila = (peso_resuelto is not None) or (peso_kg_defecto is not None)
        rows_out.append(
            _fila_nutrientes_oa(
                uid, mom_opt, "diary", res, con_peso_col=con_peso_global, con_peso_fila=con_peso_fila
            )
        )
    return rows_out, avisos, rechazadas


def _procesar_ffq(
    df: pd.DataFrame,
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

    # Comprobar alimento duplicado dentro del mismo (unit_id, momento) en FFQ
    item_buckets: dict[tuple[str, str, str], list[int]] = {}
    for idx in range(len(df)):
        uid = str(uids.iloc[idx])
        mom = str(momentos.iloc[idx]) if momentos is not None else ""
        al_raw = "" if _is_missing(df[c_al].iloc[idx]) else str(df[c_al].iloc[idx]).strip()
        if al_raw:
            item_buckets.setdefault((uid, mom, al_raw), []).append(idx + 2)
    dup_items = [(k, filas) for k, filas in item_buckets.items() if len(filas) > 1]
    if dup_items:
        detalle = "; ".join(
            f"{uid}{f' (momento={mom})' if mom else ''} ítem «{al}» en filas {filas}"
            for (uid, mom, al), filas in sorted(dup_items)[:10]
        )
        raise ValueError(f"unit_id duplicado en el mismo momento en FFQ: {detalle}.")

    work = df.copy()
    work["_fila"] = [i + 2 for i in range(len(df))]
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
        bad_row: dict[str, Any] | None = None

        peso_resuelto: float | None = None
        if c_peso:
            for _, r in sub.iterrows():
                if not _is_missing(r[c_peso]):
                    try:
                        p_val = _parse_float_strict(r[c_peso], c_peso, min_val=10.0, max_val=300.0)
                    except ValueError as exc:
                        bad_row = _rechazo(int(r["_fila"]), uid, mom_opt, c_peso, r[c_peso], str(exc))
                        break
                    if peso_resuelto is None:
                        peso_resuelto = p_val
        if bad_row is not None:
            rechazadas.append(bad_row)
            continue

        peso = peso_resuelto if peso_resuelto is not None else (float(peso_kg_defecto) if peso_kg_defecto is not None else 70.0)

        respuestas: list[dict[str, Any]] = []
        for _, r in sub.iterrows():
            fila_n = int(r["_fila"])
            if _is_missing(r[c_al]):
                bad_row = _rechazo(fila_n, uid, mom_opt, c_al, r[c_al], f"campo obligatorio «{c_al}» vacío")
                break
            al_txt = str(r[c_al]).strip()
            try:
                rac_val = _parse_float_strict(r[c_rac], c_rac, min_val=0.0001, max_val=5000.0)
                assert rac_val is not None
            except ValueError as exc:
                bad_row = _rechazo(fila_n, uid, mom_opt, c_rac, r[c_rac], str(exc))
                break
            if _is_missing(r[c_freq]):
                bad_row = _rechazo(fila_n, uid, mom_opt, c_freq, r[c_freq], f"campo obligatorio «{c_freq}» vacío")
                break
            freq_raw = str(r[c_freq]).strip().lower()
            if freq_raw not in _FFQ_FREQ_MAP:
                valid_f = ", ".join(encuestas.FRECUENCIAS_FFQ.keys())
                bad_row = _rechazo(
                    fila_n,
                    uid,
                    mom_opt,
                    c_freq,
                    r[c_freq],
                    f"frecuencia FFQ desconocida «{r[c_freq]}» (válidas: {valid_f})",
                )
                break
            respuestas.append(
                {
                    "participante": uid,
                    "alimento": al_txt,
                    "racion_g": rac_val,
                    "frecuencia": _FFQ_FREQ_MAP[freq_raw],
                    "estado": str(r[c_est]).strip() if c_est and not _is_missing(r[c_est]) else "crudo",
                }
            )
        if bad_row is not None:
            rechazadas.append(bad_row)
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
        con_peso_fila = (peso_resuelto is not None) or (peso_kg_defecto is not None)
        rows_out.append(
            _fila_nutrientes_oa(
                uid, mom_opt, "ffq", res, con_peso_col=con_peso_global, con_peso_fila=con_peso_fila
            )
        )
    return rows_out, avisos, rechazadas


def _procesar_medas14(
    df: pd.DataFrame,
    uids: pd.Series,
    momentos: pd.Series | None,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    _check_unique_unit_momento(uids, momentos)
    present = [f for f in MEDAS14_FIELDS if f in df.columns]
    if not present:
        raise ValueError(
            "La tabla MEDAS-14 no contiene ninguna de las 14 columnas esperadas "
            f"(p. ej. {MEDAS14_FIELDS[0]}, {MEDAS14_FIELDS[1]}…)."
        )
    work = df.copy()
    work["_fila"] = [i + 2 for i in range(len(df))]
    work["_uid"] = uids
    work["_mom"] = momentos if momentos is not None else ""
    work = work.sort_values(by=["_uid", "_mom"], kind="mergesort")

    rows_out: list[dict[str, Any]] = []
    avisos: list[str] = []
    rechazadas: list[dict[str, Any]] = []
    missing = [f for f in MEDAS14_FIELDS if f not in df.columns]
    if missing:
        avisos.append(f"Columnas MEDAS-14 ausentes (se aplican valores por defecto): {', '.join(missing)}")

    for _, r in work.iterrows():
        uid = str(r["_uid"])
        mom_opt = str(r["_mom"]) if momentos is not None else None
        fila_n = int(r["_fila"])
        resp: dict[str, Any] = {}
        bad_row: dict[str, Any] | None = None
        for f in present:
            try:
                if f in MEDAS14_BOOL_FIELDS:
                    resp[f] = _parse_bool_strict(r[f], f)
                else:
                    v = _parse_float_strict(r[f], f, allow_none=True, min_val=0.0, max_val=200.0)
                    if v is not None:
                        resp[f] = v
            except ValueError as exc:
                bad_row = _rechazo(fila_n, uid, mom_opt, f, r[f], str(exc))
                break
        if bad_row is not None:
            rechazadas.append(bad_row)
            continue
        med = encuestas.calcular_medas14(resp)
        rec: dict[str, Any] = {"unit_id": uid}
        if mom_opt is not None:
            rec["momento"] = mom_opt
        rec["medas14"] = int(med.puntuacion)
        rec["medas14_categoria"] = med.categoria
        rows_out.append(rec)
    return rows_out, avisos, rechazadas


def _procesar_adherence(
    df: pd.DataFrame,
    uids: pd.Series,
    momentos: pd.Series | None,
    peso_kg_defecto: float | None,
) -> tuple[list[dict[str, Any]], list[str], list[dict[str, Any]]]:
    _check_unique_unit_momento(uids, momentos)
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
    work["_fila"] = [i + 2 for i in range(len(df))]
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
        fila_n = int(r["_fila"])
        bad_row: dict[str, Any] | None = None

        try:
            peso_parsed = (
                _parse_float_strict(r[c_peso], c_peso, allow_none=True, min_val=10.0, max_val=300.0)
                if c_peso
                else None
            )
        except ValueError as exc:
            rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_peso or "peso_kg", r[c_peso], str(exc)))
            continue
        peso = peso_parsed if peso_parsed is not None else float(peso_kg_defecto or 70.0)

        brazo = str(r[c_brazo]).strip().lower() if c_brazo and not _is_missing(r[c_brazo]) else "mediterranea"
        if valid_brazos and brazo not in valid_brazos:
            rechazadas.append(
                _rechazo(
                    fila_n,
                    uid,
                    mom_opt,
                    c_brazo or "brazo",
                    r[c_brazo] if c_brazo else brazo,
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
            resp: dict[str, Any] = {}
            for f in medas_present:
                try:
                    if f in MEDAS14_BOOL_FIELDS:
                        resp[f] = _parse_bool_strict(r[f], f)
                    else:
                        v = _parse_float_strict(r[f], f, allow_none=True, min_val=0.0, max_val=200.0)
                        if v is not None:
                            resp[f] = v
                except ValueError as exc:
                    bad_row = _rechazo(fila_n, uid, mom_opt, f, r[f], str(exc))
                    break
            if bad_row is not None:
                rechazadas.append(bad_row)
                continue
            med = encuestas.calcular_medas14(resp)
            med_pts = int(med.puntuacion)
            med_cat = med.categoria
        elif c_med_pts and not _is_missing(r[c_med_pts]):
            try:
                med_pts = _parse_int_strict(r[c_med_pts], c_med_pts, min_val=0, max_val=14)
            except ValueError as exc:
                rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_med_pts, r[c_med_pts], str(exc)))
                continue

        try:
            prots = _parse_float_list_strict(r, df, c_prot_list, "proteina_d", c_prot_list or "proteina_d")
        except ValueError as exc:
            rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_prot_list or "proteina_d", None, str(exc)))
            continue
        try:
            kcals = _parse_float_list_strict(r, df, c_kcal_list, "kcal_d", c_kcal_list or "kcal_d")
        except ValueError as exc:
            rechazadas.append(_rechazo(fila_n, uid, mom_opt, c_kcal_list or "kcal_d", None, str(exc)))
            continue

        rec: dict[str, Any] = {"unit_id": uid}
        if mom_opt is not None:
            rec["momento"] = mom_opt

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
                    "brazo": adh.brazo,
                    "adherencia_clase": adh.clasificacion,
                    "proteina_media_g_kg": adh.proteina_media_gkg,
                    "proteina_ok": adh.proteina_ok,
                    "maroni_proteina_g": adh.maroni_proteina_g,
                    "maroni_ok": adh.maroni_ok,
                    "medas14": adh.medas14,
                    "medas14_categoria": med_cat or adh.medas14_estado,
                }
            )
            for nota in adh.notas:
                avisos.append(f"[{uid}{f'/{mom}' if mom else ''}] {nota}")
        else:
            maroni = encuestas.proteina_maroni(nuu, peso) if nuu is not None else None
            if med_pts is None and maroni is None:
                rechazadas.append(
                    _rechazo(
                        fila_n,
                        uid,
                        mom_opt,
                        "adherencia",
                        None,
                        f"participante «{uid}» sin proteínas diarias, NUU ni ítems MEDAS-14",
                    )
                )
                continue
            rec.update(
                {
                    "brazo": brazo,
                    "adherencia_clase": med_cat,
                    "proteina_media_g_kg": None,
                    "proteina_ok": None,
                    "maroni_proteina_g": maroni,
                    "maroni_ok": None,
                    "medas14": med_pts,
                    "medas14_categoria": med_cat,
                }
            )
        rows_out.append(rec)
    return rows_out, avisos, rechazadas


def _generar_diccionario_csv(cols: list[str]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["variable", "tipo", "unidad", "descripcion"])
    for c in cols:
        tipo, unidad, desc = COLUMN_META.get(c, ("string", "", f"Variable {c}"))
        writer.writerow([c, tipo, unidad, desc])
    return buf.getvalue().encode("utf-8")


def _generar_roles_yaml(cols: list[str]) -> bytes:
    lines = [
        "# Roles para `oa import <proyecto> ingesta_por_unidad.csv --capa <capa> --formato mixed --roles roles.yaml`",
        "columns:",
    ]
    for c in cols:
        if c == "unit_id":
            role = "unit_id"
        elif c == "momento":
            role = "design:time"
        else:
            role = "clinical:covariate"
        lines.append(f"  {c}: {role}")
    return ("\n".join(lines) + "\n").encode("utf-8")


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
    estricto: bool = False,
) -> dict[str, Any]:
    """Procesa un Excel/CSV de N participantes y emite tabla por `unit_id`, diccionario, roles y manifiesto SHA-256."""
    in_path = Path(entrada)
    input_sha = sha256_file(in_path)
    tipo_hint = normalizar_tipo(tipo, df=None)
    df_in, hoja_resuelta = _leer_tabla_lote(in_path, hoja=hoja, columna_id=columna_id, tipo_hint=tipo_hint)
    if df_in.empty:
        raise ValueError("La tabla de entrada está vacía.")

    tipo_norm = normalizar_tipo(tipo_hint, df=df_in)
    col_mom_req = columna_momento if columna_momento is not None else columna_visita
    uids, momentos, mom_col_name = _extraer_ids_y_momentos(
        df_in, columna_id=columna_id, columna_momento=col_mom_req
    )
    comp = composicion.cargar(catalogo=catalogo) if tipo_norm in ("diary", "ffq") else None

    if tipo_norm == "diary":
        assert comp is not None
        rows_out, avisos, rechazadas = _procesar_diary(df_in, uids, momentos, comp, peso_kg_defecto)
    elif tipo_norm == "ffq":
        assert comp is not None
        rows_out, avisos, rechazadas = _procesar_ffq(df_in, uids, momentos, comp, peso_kg_defecto, ventana)
    elif tipo_norm == "medas14":
        rows_out, avisos, rechazadas = _procesar_medas14(df_in, uids, momentos)
    else:
        rows_out, avisos, rechazadas = _procesar_adherence(df_in, uids, momentos, peso_kg_defecto)

    errores = [_format_rechazo(r) for r in rechazadas]

    out_df = pd.DataFrame(rows_out)
    cols = list(out_df.columns) if not out_df.empty else (["unit_id", "momento"] if momentos is not None else ["unit_id"])
    buf = io.StringIO()
    out_df.to_csv(buf, index=False, lineterminator="\n")
    csv_bytes = buf.getvalue().encode("utf-8")
    output_sha = sha256_bytes(csv_bytes)
    dict_bytes = _generar_diccionario_csv(cols)
    dict_sha = sha256_bytes(dict_bytes)
    roles_bytes = _generar_roles_yaml(cols)
    roles_sha = sha256_bytes(roles_bytes)

    salidas_meta: dict[str, dict[str, str]] = {}
    out_csv_path: Path | None = None
    dict_path: Path | None = None
    roles_path: Path | None = None
    man_path: Path | None = Path(manifiesto_json) if manifiesto_json is not None else None

    if salida_dir is not None:
        out_root = Path(salida_dir)
        out_root.mkdir(parents=True, exist_ok=True)
        out_csv_path = out_root / "ingesta_por_unidad.csv"
        dict_path = out_root / "diccionario.csv"
        roles_path = out_root / "roles.yaml"
        if man_path is None:
            man_path = out_root / "manifest.json"
    elif salida_csv is not None:
        out_csv_path = Path(salida_csv)
        out_csv_path.parent.mkdir(parents=True, exist_ok=True)

    if out_csv_path is not None and len(rows_out) > 0:
        out_csv_path.write_bytes(csv_bytes)
        salidas_meta["ingesta_por_unidad.csv"] = {
            "file": out_csv_path.name,
            "path": _portable_path(out_csv_path),
            "sha256": output_sha,
        }
    if dict_path is not None:
        dict_path.write_bytes(dict_bytes)
        salidas_meta["diccionario.csv"] = {
            "file": dict_path.name,
            "path": _portable_path(dict_path),
            "sha256": dict_sha,
        }
    if roles_path is not None:
        roles_path.write_bytes(roles_bytes)
        salidas_meta["roles.yaml"] = {
            "file": roles_path.name,
            "path": _portable_path(roles_path),
            "sha256": roles_sha,
        }

    units = {c: UNITS_BY_COLUMN.get(c, "") for c in cols}
    in_disp = _portable_path(in_path)
    out_dir_disp = _portable_path(Path(salida_dir)) if salida_dir is not None else None
    out_csv_disp = _portable_path(out_csv_path) if out_csv_path is not None and len(rows_out) > 0 else None
    dict_disp = _portable_path(dict_path) if dict_path is not None else None
    roles_disp = _portable_path(roles_path) if roles_path is not None else None

    result: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "nutricraft_version": __version__,
        "tipo": tipo_norm,
        "estado": "ok" if not rechazadas else ("sin_filas_validas" if not rows_out else "parcial_con_rechazos"),
        "catalogo": catalogo if comp is not None else None,
        "capa_composicion": comp.fuente if comp is not None else None,
        "citas_composicion": dict(comp.citas) if comp is not None else {},
        "ventana": ventana if tipo_norm == "ffq" else None,
        "oa_import_contract": {
            "format": "mixed",
            "id_column": "unit_id",
            "id_role": "unit_id",
            "time_column": "momento" if momentos is not None else None,
            "roles_file": roles_disp,
        },
        "entrada": {
            "file": in_path.name,
            "path": in_disp,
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
        "unit_ids": sorted(out_df["unit_id"].unique().tolist()) if not out_df.empty else [],
        "columns": cols,
        "units": units,
        "input_path": in_disp,
        "input_sha256": input_sha,
        "output_dir": out_dir_disp,
        "output_path": out_csv_disp,
        "output_sha256": output_sha if len(rows_out) > 0 else None,
        "diccionario_path": dict_disp,
        "diccionario_sha256": dict_sha if dict_path is not None else None,
        "roles_path": roles_disp,
        "roles_sha256": roles_sha if roles_path is not None else None,
        "filas_rechazadas": rechazadas,
        "errores": errores,
        "avisos": avisos,
        "rows": rows_out,
    }

    if man_path is not None:
        man_path.parent.mkdir(parents=True, exist_ok=True)
        man_doc = {k: v for k, v in result.items() if k != "rows"}
        man_bytes = (json.dumps(man_doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        man_path.write_bytes(man_bytes)
        result["manifest_path"] = _portable_path(man_path)
        result["manifest_sha256"] = sha256_bytes(man_bytes)

    if rechazadas and (estricto or not rows_out):
        raise LoteRechazadoError(
            f"Lote rechazado con {len(rechazadas)} fila(s) inválida(s): " + "; ".join(errores[:5]),
            filas_rechazadas=rechazadas,
            manifest_path=result.get("manifest_path"),
        )

    return result
