"""Importador de la tabla CIQUAL (ANSES) como capa de composición `ciqual` (T38, ADR-0008 y ADR-0009).

Flujo:
  1. `proponer`: candidatos CIQUAL para cada alimento del catálogo, con puntuación → `data/ciqual_revision.csv`.
  2. Una persona (o Claude, marcado `claude-provisional`) fija el emparejamiento en `data/ciqual_emparejamiento.csv`
     (id, alim_code, revision, nota). Nada entra en la capa sin esa revisión.
  3. `capa`: escribe `data/capas/ciqual.csv` y `ciqual.toml` (cita, licencia, huella de los XML de origen).

CIQUAL no trae aminoácidos: siguen saliendo de USDA FDC. Los hidratos se guardan *por diferencia* como en FDC
(disponibles + fibra); la energía es la del Reglamento UE 1169/2011.

    python -m nutricraft.importar_ciqual proponer --ciqual DIR --salida data/ciqual_revision.csv
    python -m nutricraft.importar_ciqual capa --ciqual DIR --emparejamiento data/ciqual_emparejamiento.csv
"""
from __future__ import annotations

import argparse
import hashlib
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from .composicion import DATA_DIR, MACROS, MINERALES

CITA = ("ANSES (2025). Table de composition nutritionnelle des aliments Ciqual 2025. "
        "Recherche Data Gouv, doi:10.57745/RDMHWY")
LICENCIA = "Etalab 2.0 (Licence Ouverte)"
VERSION = "2025-11-03"

# código de constituyente CIQUAL -> nutriente del catálogo (hc se calcula: 31000 + 34100)
CONST = {"328": "kcal", "25000": "proteina", "40000": "grasa", "40302": "agsat", "31000": "hc_disp",
         "34100": "fibra", "10110": "sodio", "10190": "potasio", "10150": "fosforo", "10200": "calcio"}
NUTRIENTES_CIQUAL = MACROS + MINERALES
REVISADAS = {"dietista", "claude-provisional"}

_STOP = {"and", "or", "with", "without", "of", "the", "in", "a", "salt", "added", "type", "all", "commercial",
         "varietie", "variety", "average", "regular", "mature", "seed", "meat", "only", "fresh", "include",
         "prepared", "food", "product", "year", "round", "skin", "flesh", "drained", "solid", "enriched",
         "not", "fortified", "composite", "cut", "lean", "broiler", "fryer"}
_COCIDO = {"cooked", "boiled", "roasted", "grilled", "broiled", "baked", "fried", "steamed", "stewed", "heat",
           "moist", "dry", "poached", "braised"}
_CRUDO = {"raw", "dried", "uncooked"}


def valor(texto: str | None) -> float | None:
    """Valor CIQUAL a número: coma decimal; «traces» = 0; «< x» = x/2; «-» o vacío = sin dato."""
    if texto is None:
        return None
    t = texto.strip().replace(",", ".").lower()
    if t in ("", "-"):
        return None
    if t == "traces":
        return 0.0
    if t.startswith("<"):
        return float(t[1:].strip()) / 2
    return float(t)


def _xml(d: Path, prefijo: str) -> Path:
    rutas = sorted(Path(d).glob(f"{prefijo}_[0-9]*.xml"))  # alim_2025… y no alim_grp_…
    if not rutas:
        raise FileNotFoundError(f"no hay {prefijo}_*.xml en {d}")
    return rutas[-1]


def _txt(e: ET.Element, tag: str) -> str | None:
    x = e.find(tag)
    return None if x is None or x.text is None else x.text.strip()


def leer(d: Path) -> pd.DataFrame:
    """Tabla CIQUAL (índice = alim_code) con nombre_en, nombre_fr, grupo, confianza y nutrientes del catálogo."""
    alim = {}
    for _, e in ET.iterparse(_xml(d, "alim"), events=("end",)):
        if e.tag == "ALIM":
            code = int(_txt(e, "alim_code"))
            alim[code] = {"nombre_en": _txt(e, "alim_nom_eng"), "nombre_fr": _txt(e, "alim_nom_fr"),
                          "grupo": _txt(e, "alim_grp_code")}
            e.clear()
    vals: dict[int, dict[str, float]] = {k: {} for k in alim}
    conf: dict[int, list[str]] = {k: [] for k in alim}
    for _, e in ET.iterparse(_xml(d, "compo"), events=("end",)):
        if e.tag != "COMPO":
            continue
        const = _txt(e, "const_code")
        if const in CONST:
            code = int(_txt(e, "alim_code"))
            v = valor(_txt(e, "teneur"))
            if v is not None and code in vals:
                vals[code][CONST[const]] = v
                c = _txt(e, "code_confiance")
                if c:
                    conf[code].append(c)
        e.clear()
    filas = []
    for code, meta in alim.items():
        v = vals[code]
        hc = v.get("hc_disp")
        if hc is not None and v.get("fibra") is not None:
            hc += v["fibra"]
        fila = {"alim_code": code, **meta, **{n: v.get(n) for n in NUTRIENTES_CIQUAL if n != "hc"}, "hc": hc,
                "confianza": _moda(conf[code])}
        filas.append(fila)
    t = pd.DataFrame(filas).set_index("alim_code")
    t[NUTRIENTES_CIQUAL] = t[NUTRIENTES_CIQUAL].astype(float)
    return t


def _moda(letras: list[str]) -> str | None:
    """Código de confianza más frecuente entre los nutrientes importados (empate: el peor)."""
    if not letras:
        return None
    n = {x: letras.count(x) for x in set(letras)}
    return max(n, key=lambda x: (n[x], x))


MACROS_BLOQUE = ["kcal", "proteina", "grasa", "hc"]


def _tokens(texto: str) -> tuple[set[str], str | None, str | None]:
    """(palabras de contenido, primera palabra de contenido, estado «cocido»/«crudo»/None)."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    palabras = []
    for w in re.findall(r"[a-z]+", t):
        if len(w) > 3 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        palabras.append(w)
    estado = "cocido" if set(palabras) & _COCIDO else ("crudo" if set(palabras) & _CRUDO else None)
    contenido = [w for w in palabras if w not in _STOP and w not in _COCIDO and w not in _CRUDO and len(w) > 1]
    return set(contenido), (contenido[0] if contenido else None), estado


def _puntuar(a: tuple, b: tuple) -> float:
    (ta, pa, ea), (tb, pb, eb) = a, b
    if not ta or not tb:
        return 0.0
    s = len(ta & tb) / len(ta | tb)
    if pa and pa == pb:
        s += 0.3
    if ea and eb:
        s += 0.25 if ea == eb else -0.5
    return round(s, 4)


def proponer(tabla: pd.DataFrame, catalogo: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    """Los `n` mejores candidatos CIQUAL de cada alimento del catálogo (columnas id, busqueda_fdc), por puntuación."""
    cands = [(code, _tokens(nom)) for code, nom in tabla["nombre_en"].items()]
    filas = []
    for _, r in catalogo.iterrows():
        tk = _tokens(r["busqueda_fdc"])
        punt = sorted(((_puntuar(tk, t2), code) for code, t2 in cands), key=lambda x: (-x[0], x[1]))[:n]
        for rango, (p, code) in enumerate(punt, start=1):
            filas.append({"id": r["id"], "busqueda_fdc": r["busqueda_fdc"], "rango": rango, "alim_code": code,
                          "nombre_en": tabla.at[code, "nombre_en"], "nombre_fr": tabla.at[code, "nombre_fr"],
                          "puntuacion": p, "confianza": tabla.at[code, "confianza"]})
    return pd.DataFrame(filas)


def con_descripcion_fdc(catalogo: pd.DataFrame, data_dir: Path | None = None) -> pd.DataFrame:
    """Usa como texto de búsqueda la descripción USDA del NDB, que es la referencia del alimento; sin NDB conocido,
    se queda la búsqueda que hubiera."""
    from .base_fdc import cargar_completa

    full = cargar_completa(data_dir)
    if full is None or "ndb" not in catalogo.columns:
        return catalogo
    desc = full.set_index("ndb")["descripcion"]
    out = catalogo.copy()
    con_ndb = out["ndb"].isin(desc.index)
    out.loc[con_ndb, "busqueda_fdc"] = out.loc[con_ndb, "ndb"].map(desc)
    return out


def capa(tabla: pd.DataFrame, emparejamiento: pd.DataFrame) -> pd.DataFrame:
    """Filas de la capa `ciqual` para los emparejamientos revisados (dietista o claude-provisional)."""
    emp = emparejamiento.copy()
    dup = emp.loc[emp["id"].duplicated(), "id"]
    if len(dup):
        raise ValueError(f"emparejamiento: ids duplicados: {sorted(set(dup))}")
    codigos = pd.to_numeric(emp["alim_code"], errors="coerce")
    falta = sorted({int(x) for x in codigos.dropna() if int(x) not in tabla.index})
    if falta:
        raise ValueError(f"emparejamiento: alim_code que no está en CIQUAL: {falta}")
    emp = emp[emp["revision"].isin(REVISADAS) & codigos.notna()]
    sub = tabla.loc[emp["alim_code"].astype(int), ["nombre_en", *NUTRIENTES_CIQUAL, "confianza"]].copy()
    incompletos = sub[MACROS_BLOQUE].isna().any(axis=1)
    sub.loc[incompletos, MACROS] = float("nan")  # macros en bloque: o todos de CIQUAL o ninguno
    out = sub.reset_index().assign(id=emp["id"].to_numpy(), revision=emp["revision"].to_numpy())
    return out[["id", *NUTRIENTES_CIQUAL, "alim_code", "nombre_en", "revision", "confianza"]]


def escribir_capa(filas: pd.DataFrame, destino: Path, origen: Path) -> Path:
    """Escribe `ciqual.csv` y `ciqual.toml` (cita, licencia y SHA-256 de los XML de origen) en `destino`."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / "ciqual.csv"
    filas.to_csv(ruta, index=False, float_format="%.6g")
    huellas = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (_xml(origen, "alim"), _xml(origen, "compo"))}
    lineas = [f'cita = "{CITA}"', f'licencia = "{LICENCIA}"', f'version = "{VERSION}"',
              'nota = "hc por diferencia (disponibles + fibra), como en FDC; energía UE 1169/2011; '
              '«traces» = 0 y «< x» = x/2; sin aminoácidos"', "", "[sha256]"]
    lineas += [f'"{k}" = "{v}"' for k, v in huellas.items()]
    (destino / "ciqual.toml").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m nutricraft.importar_ciqual", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("proponer", help="candidatos CIQUAL por alimento del catálogo")
    p.add_argument("--ciqual", type=Path, required=True, help="carpeta con alim_*.xml y compo_*.xml")
    p.add_argument("--catalogo", type=Path, default=DATA_DIR / "alimentos.csv")
    p.add_argument("--salida", type=Path, default=DATA_DIR / "ciqual_revision.csv")
    p.add_argument("-n", type=int, default=3)
    k = sub.add_parser("capa", help="escribe data/capas/ciqual.csv con los emparejamientos revisados")
    k.add_argument("--ciqual", type=Path, required=True)
    k.add_argument("--emparejamiento", type=Path, default=DATA_DIR / "ciqual_emparejamiento.csv")
    k.add_argument("--salida", type=Path, default=DATA_DIR / "capas")
    a = ap.parse_args(argv)
    tabla = leer(a.ciqual)
    if a.orden == "proponer":
        proponer(tabla, con_descripcion_fdc(pd.read_csv(a.catalogo, dtype=str)), n=a.n).to_csv(a.salida, index=False)
        print(f"candidatos en {a.salida}")
    else:
        filas = capa(tabla, pd.read_csv(a.emparejamiento, dtype={"alim_code": "Int64"}, keep_default_na=False))
        print(f"{len(filas)} alimentos en {escribir_capa(filas, a.salida, a.ciqual)}")


if __name__ == "__main__":
    main()
