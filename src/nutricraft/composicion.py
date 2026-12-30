"""Tabla de composición de alimentos (por 100 g de porción comestible).

Fuente de verdad (ADR-0001): USDA FoodData Central SR Legacy (CC0), importada con
`python -m nutricraft.importar_fdc`. Mientras no exista `data/composicion_fdc.csv`, se usa la
tabla semilla de `data/alimentos.csv`, cuyos aminoácidos se ESTIMAN como proteína × patrón
aminoacídico del grupo (PATRONES_AA). La semilla sirve para desarrollar y probar, nunca para
resultados de un estudio: `Composicion.fuente` lo deja dicho y la app lo muestra.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from . import entorno
from .rutas import raiz_paquete

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

DATA_DIR = raiz_paquete() / "data"

MACROS = ["kcal", "proteina", "grasa", "agsat", "hc", "fibra"]
MINERALES = ["sodio", "potasio", "fosforo", "calcio"]  # mg/100 g
AMINOACIDOS = ["leu", "ile", "val", "lys", "met", "phe", "thr", "trp", "his"]  # mg/100 g
NUTRIENTES = MACROS + MINERALES + AMINOACIDOS

UNIDADES = {
    "kcal": "kcal", "proteina": "g", "grasa": "g", "agsat": "g", "hc": "g", "fibra": "g",
    **{m: "mg" for m in MINERALES}, **{a: "mg" for a in AMINOACIDOS},
}

# g de aminoácido por 100 g de proteína. Valores redondeados de orden de magnitud típico por
# grupo; SOLO para la semilla (se sustituyen por los analíticos de FDC al importar).
PATRONES_AA: dict[str, dict[str, float]] = {
    "lacteo":       dict(leu=9.8, ile=5.4, val=6.6, lys=8.0, met=2.6, phe=4.9, thr=4.5, trp=1.4, his=2.8),
    "suero":        dict(leu=11.0, ile=6.2, val=5.8, lys=9.5, met=2.1, phe=3.2, thr=6.8, trp=1.7, his=1.8),
    "huevo":        dict(leu=8.6, ile=5.3, val=6.8, lys=7.3, met=3.0, phe=5.4, thr=4.4, trp=1.3, his=2.5),
    "carne":        dict(leu=8.0, ile=4.6, val=5.0, lys=8.6, met=2.6, phe=4.0, thr=4.2, trp=1.2, his=3.5),
    "pescado":      dict(leu=8.1, ile=4.6, val=5.2, lys=9.2, met=3.0, phe=3.9, thr=4.4, trp=1.1, his=2.9),
    "legumbre":     dict(leu=7.8, ile=4.4, val=5.1, lys=6.6, met=1.2, phe=5.3, thr=3.8, trp=1.1, his=2.7),
    "soja":         dict(leu=7.8, ile=4.6, val=4.8, lys=6.3, met=1.3, phe=5.0, thr=4.0, trp=1.3, his=2.6),
    "trigo":        dict(leu=6.8, ile=3.6, val=4.3, lys=2.6, met=1.7, phe=4.8, thr=2.8, trp=1.2, his=2.3),
    "arroz":        dict(leu=8.2, ile=4.3, val=6.0, lys=3.6, met=2.4, phe=5.3, thr=3.6, trp=1.2, his=2.4),
    "avena":        dict(leu=7.5, ile=4.0, val=5.4, lys=4.2, met=1.9, phe=5.3, thr=3.4, trp=1.4, his=2.4),
    "patata":       dict(leu=5.6, ile=3.9, val=5.2, lys=5.5, met=1.6, phe=4.3, thr=3.6, trp=1.2, his=2.1),
    "frutos_secos": dict(leu=6.9, ile=3.6, val=4.5, lys=3.0, met=1.0, phe=5.2, thr=3.0, trp=1.0, his=2.6),
    "verdura":      dict(leu=5.5, ile=3.8, val=4.8, lys=5.0, met=1.4, phe=3.8, thr=3.6, trp=1.1, his=2.0),
    "fruta":        dict(leu=4.5, ile=3.0, val=3.8, lys=4.2, met=1.0, phe=2.8, thr=2.8, trp=1.0, his=1.8),
    "ninguno":      {a: 0.0 for a in AMINOACIDOS},
}

# Composición por capas (T36, ADR-0008): cada nutriente se toma de la primera capa de su lista de prioridad que
# tenga valor para ese alimento. Capas fijas: `fdc` (USDA, CC0) y `semilla`; extra: `data/capas/*.csv` (tablas
# redistribuibles, p. ej. CIQUAL) y `$NUTRICRAFT_TABLAS/*.csv` (tablas locales que no pueden ir al repositorio, p. ej.
# BEDCA). Una capa extra solo actúa si la prioridad la nombra; así, añadir ficheros no cambia resultados.
GRUPOS = {"macros": MACROS, "minerales": MINERALES, "aminoacidos": AMINOACIDOS}
PRIORIDAD_DEFECTO: dict[str, list[str]] = {"*": ["fdc", "semilla"]}
CAPAS_FIJAS = ("fdc", "semilla")
CITAS_FIJAS = {
    "fdc": "USDA FoodData Central SR Legacy (CC0 1.0)",
    "semilla": "Tabla semilla de NutriCraft (desarrollo; no usar para resultados)",
    "estimado": "Aminoácido estimado como proteína × patrón aminoacídico del grupo",
}


def catalogos(data_dir: Path | None = None) -> list[str]:
    """Catálogos disponibles: `base` (data/alimentos.csv, el de la v1.0) y cada `data/catalogos/<nombre>.csv` (T37)."""
    d = Path(data_dir) if data_dir else DATA_DIR
    return ["base", *sorted(p.stem for p in (d / "catalogos").glob("*.csv"))]


def _ruta_catalogo(d: Path, catalogo: str | Path) -> Path:
    if isinstance(catalogo, Path):
        return catalogo
    if catalogo == "base":
        return d / "alimentos.csv"
    ruta = d / "catalogos" / f"{catalogo}.csv"
    if not ruta.exists():
        raise ValueError(f"catálogo desconocido {catalogo!r}; disponibles: {catalogos(d)}")
    return ruta


def dir_tablas_usuario() -> Path:
    """Carpeta de tablas locales del usuario (fuera del repositorio)."""
    env = entorno("TABLAS")
    return Path(env).expanduser() if env else Path.home() / ".local" / "share" / "nutricraft" / "tablas"


ROLES = ["lacteo", "cereal", "proteina", "legumbre", "verdura", "fruta", "grasa",
         "frutos_secos", "suplemento", "dulce"]


@dataclass
class Composicion:
    tabla: pd.DataFrame  # índice = id; metadatos + NUTRIENTES por 100 g + `fuente_<nutriente>`
    fuente: str          # "semilla" | "fdc" | "mixta", más "+<capa>" por cada capa extra usada
    citas: dict[str, str] = field(default_factory=dict)  # capa -> cita/licencia
    avisos: list[str] = field(default_factory=list)

    def procedencia(self, ids) -> pd.DataFrame:
        """Capa de la que sale cada nutriente de cada alimento (índice = id, columnas = NUTRIENTES)."""
        cols = [f"fuente_{n}" for n in NUTRIENTES]
        out = self.tabla.loc[list(ids), cols].copy()
        out.columns = NUTRIENTES
        return out

    def nutr(self, id_: str, n: str) -> float:
        return float(self.tabla.at[id_, n])

    def etiquetas(self, id_: str) -> set[str]:
        return self.tabla.at[id_, "etiquetas_set"]

    def anadir(self, filas: list[pd.Series]) -> "Composicion":
        """Nueva Composicion con filas extra (p. ej. alimentos de la base FDC completa, id `fdc_<ndb>`).
        Las filas ya presentes se ignoran; el catálogo del generador no cambia de contenido."""
        nuevas = [_con_procedencia_fdc(f) for f in filas if f.name not in self.tabla.index]
        if not nuevas:
            return self
        return Composicion(pd.concat([self.tabla, pd.DataFrame(nuevas)]), self.fuente, self.citas, self.avisos)

    def calcular(self, items: pd.DataFrame) -> pd.DataFrame:
        """items: columnas `id` y `gramos` (+ las que sean). Devuelve items con nutrientes aportados."""
        out = items.copy()
        fac = out["gramos"].astype(float).to_numpy() / 100.0
        sub = self.tabla.loc[out["id"], NUTRIENTES].to_numpy()
        for j, n in enumerate(NUTRIENTES):
            out[n] = sub[:, j] * fac
        out["proteina_animal"] = out["proteina"].where(
            self.tabla.loc[out["id"], "origen"].to_numpy() == "animal", 0.0)
        out["proteina_vegetal"] = out["proteina"] - out["proteina_animal"]
        return out


def _con_procedencia_fdc(f: pd.Series) -> pd.Series:
    """Filas de la base FDC completa (base_fdc.fila): sus valores son de FDC salvo los aminoácidos estimados."""
    f = f.copy()
    for n in NUTRIENTES:
        if f"fuente_{n}" not in f.index:
            f[f"fuente_{n}"] = "estimado" if bool(f.get(f"{n}_estimado", False)) else "fdc"
    return f


def cuota_fuentes(comp: Composicion, items: pd.DataFrame) -> pd.DataFrame:
    """Fracción de cada nutriente aportado por los `items` (con columnas id + nutrientes ya calculados) que sale de
    cada capa. Columnas: nutriente, fuente, cantidad, fraccion."""
    filas = []
    for n in NUTRIENTES:
        src = comp.tabla.loc[items["id"], f"fuente_{n}"].to_numpy()
        tot = pd.Series(items[n].to_numpy(dtype=float)).groupby(src).sum()
        total = float(tot.sum())
        if total <= 0:
            continue
        for fuente, cant in tot.items():
            filas.append({"nutriente": n, "fuente": fuente, "cantidad": float(cant), "fraccion": float(cant) / total})
    return pd.DataFrame(filas, columns=["nutriente", "fuente", "cantidad", "fraccion"])


def _leer_capa(ruta: Path) -> tuple[pd.DataFrame, str]:
    df = pd.read_csv(ruta)
    if "id" not in df.columns:
        raise ValueError(f"capa {ruta.name}: falta la columna id")
    if df["id"].duplicated().any():
        raise ValueError(f"capa {ruta.name}: ids duplicados: {sorted(set(df.loc[df['id'].duplicated(), 'id']))}")
    df = df.set_index("id")
    cols = [n for n in NUTRIENTES if n in df.columns]
    df = df[cols].apply(pd.to_numeric, errors="raise").astype(float)
    if (df < 0).any().any():
        raise ValueError(f"capa {ruta.name}: valores negativos")
    meta = ruta.with_suffix(".toml")
    cita = ruta.stem
    if meta.exists():
        with open(meta, "rb") as fh:
            m = tomllib.load(fh)
        cita = " · ".join(str(m[k]) for k in ("cita", "licencia") if m.get(k)) or cita
    return df, cita


def _capas_extra(d: Path) -> dict[str, tuple[pd.DataFrame, str]]:
    capas: dict[str, tuple[pd.DataFrame, str]] = {}
    rutas = sorted((d / "capas").glob("*.csv")) + sorted(dir_tablas_usuario().glob("*.csv"))
    for r in rutas:
        if r.stem in CAPAS_FIJAS or r.stem == "estimado":
            raise ValueError(f"capa {r}: el nombre {r.stem!r} está reservado")
        if r.stem in capas:
            raise ValueError(f"capa {r.stem!r} duplicada (repositorio y tablas de usuario)")
        capas[r.stem] = _leer_capa(r)
    return capas


def _leer_prioridad(d: Path) -> dict[str, list[str]] | None:
    for ruta in (dir_tablas_usuario() / "fuentes.toml", d / "fuentes.toml"):
        if ruta.exists():
            with open(ruta, "rb") as fh:
                return dict(tomllib.load(fh).get("prioridad", {}))
    return None


def _resolver_prioridad(prioridad: dict[str, list[str]]) -> dict[str, list[str]]:
    """Lista de capas por nutriente: el nutriente manda sobre su grupo y el grupo sobre «*». La semilla siempre queda
    como último recurso."""
    for k in prioridad:
        if k != "*" and k not in GRUPOS and k not in NUTRIENTES:
            raise ValueError(f"prioridad: grupo o nutriente desconocido {k!r}")
    out = {}
    for n in NUTRIENTES:
        grupo = next(gk for gk, ns in GRUPOS.items() if n in ns)
        orden = list(prioridad.get(n) or prioridad.get(grupo) or prioridad.get("*") or PRIORIDAD_DEFECTO["*"])
        if "semilla" not in orden:
            orden.append("semilla")
        out[n] = orden
    return out


def _estimar_aa(df: pd.DataFrame) -> pd.DataFrame:
    for a in AMINOACIDOS:
        if a not in df.columns:
            df[a] = float("nan")
        est = df.apply(lambda r: r["proteina"] * PATRONES_AA[r["patron_aa"]][a] * 10.0, axis=1)  # mg/100 g
        df[a + "_estimado"] = df[a].isna()
        df[a] = df[a].fillna(est)
    return df


def alergenos_derivados(id_: str, r) -> set[str]:
    """Alérgenos UE-14 de un alimento del catálogo deducidos de su grupo, patrón y etiquetas (T23). Si el CSV trae
    la columna `alergenos`, manda esa. Conservador: ante la duda, se marca."""
    a: set[str] = set()
    grupo, patron = str(r.get("grupo", "")), str(r.get("patron_aa", ""))
    et = set(str(r.get("etiquetas", "") or "").split(";"))
    if (grupo == "lacteos" or patron == "lacteo" or "lacteo" in et) and patron != "soja":
        a.add("leche")
    if grupo == "huevos" or patron == "huevo":
        a.add("huevo")
    if grupo == "pescados":
        if any(k in id_ for k in ("gamba", "langostino", "cangrejo", "surimi")):
            a.add("crustaceos")
        if any(k in id_ for k in ("mejillon", "almeja", "calamar", "pulpo", "sepia")):
            a.add("moluscos")
        if not a or "surimi" in id_:
            a.add("pescado")
    if patron in ("trigo", "avena") and grupo in ("cereales", "azucares", "tuberculos"):
        a.add("gluten")
    if grupo == "frutos_secos":
        if "cacahuete" in id_:
            a.add("cacahuete")
        elif "sesamo" in id_:
            a.add("sesamo")
        elif not any(k in id_ for k in ("pipas", "chia", "lino")):
            a.add("frutos_cascara")
    if "soja" in et or patron == "soja":
        a.add("soja")
    return a


def cargar(data_dir: Path | None = None, prioridad: dict[str, list[str]] | None = None,
           catalogo: str | Path = "base") -> Composicion:
    """Catálogo con su composición por capas. `prioridad` ({grupo|nutriente|"*": [capas]}) manda sobre
    `$NUTRICRAFT_TABLAS/fuentes.toml`, que manda sobre `data/fuentes.toml`; sin ninguno, FDC sobre la semilla (v1.0)."""
    d = Path(data_dir) if data_dir else DATA_DIR
    base = pd.read_csv(_ruta_catalogo(d, catalogo), dtype={"ndb": str}).set_index("id")
    fuente = "semilla"
    capas: dict[str, tuple[pd.DataFrame, str]] = {}
    semilla = base[[n for n in NUTRIENTES if n in base.columns]].astype(float)
    capas["semilla"] = (semilla, CITAS_FIJAS["semilla"])
    fdc_path = d / "composicion_fdc.csv"
    if fdc_path.exists():
        fdc = pd.read_csv(fdc_path).set_index("id")
        fdc = fdc[[n for n in NUTRIENTES if n in fdc.columns]].astype(float)
        capas["fdc"] = (fdc, CITAS_FIJAS["fdc"])
        fuente = "fdc" if len(base.index.intersection(fdc.index)) == len(base) else "mixta"
    capas.update(_capas_extra(d))
    orden = _resolver_prioridad(prioridad if prioridad is not None else (_leer_prioridad(d) or PRIORIDAD_DEFECTO))
    usadas = {c for o in orden.values() for c in o}
    desconocidas = usadas - set(capas) - {"fdc"}  # sin composicion_fdc.csv, «fdc» simplemente no aporta
    if desconocidas:
        raise ValueError(f"prioridad: capa desconocida {sorted(desconocidas)}; disponibles: {sorted(capas)}")
    avisos = []
    for nombre in sorted(usadas - set(CAPAS_FIJAS)):
        conocidos = set(base.index).union(*(pd.read_csv(_ruta_catalogo(d, k), usecols=["id"])["id"]
                                            for k in catalogos(d)))
        fuera = sorted(set(capas[nombre][0].index) - conocidos)
        if fuera:
            avisos.append(f"capa {nombre}: {len(fuera)} ids fuera del catálogo (ignorados): {', '.join(fuera[:10])}")
    for n in NUTRIENTES:
        valor = pd.Series(float("nan"), index=base.index)
        src = pd.Series(None, index=base.index, dtype=object)
        for nombre in orden[n]:
            if nombre not in capas or n not in capas[nombre][0].columns:
                continue
            v = capas[nombre][0][n].reindex(base.index)
            nuevo = valor.isna() & v.notna()
            valor[nuevo] = v[nuevo]
            src[nuevo] = nombre
        base[n] = valor
        base[f"fuente_{n}"] = src
    base = _estimar_aa(base)
    for a in AMINOACIDOS:
        base.loc[base[f"{a}_estimado"], f"fuente_{a}"] = "estimado"
    extra = sorted({v for n in NUTRIENTES for v in base[f"fuente_{n}"].dropna()} - set(CAPAS_FIJAS) - {"estimado"})
    fuente = "+".join([fuente, *extra])
    citas = {k: CITAS_FIJAS.get(k) or capas[k][1] for k in [*CAPAS_FIJAS, "estimado", *extra]
             if k in capas or k == "estimado"}
    base["comidas_set"] = base["comidas"].fillna("").map(lambda s: set(s.split(";")) - {""})
    base["etiquetas_set"] = base["etiquetas"].fillna("").map(lambda s: set(s.split(";")) - {""})
    # etiqueta derivada «carne» = roja ∪ blanca (AESAN 2022 cuenta la carne total; ADR-0004)
    base["etiquetas_set"] = base["etiquetas_set"].map(lambda e: e | {"carne"} if e & {"carne_roja", "carne_blanca"} else e)
    if "alergenos" in base.columns:
        base["alergenos_set"] = base["alergenos"].fillna("").map(lambda s: set(s.split(";")) - {""})
    else:
        base["alergenos_set"] = [alergenos_derivados(i, r) for i, r in base.iterrows()]
    unknown = set(base["patron_aa"]) - set(PATRONES_AA)
    if unknown:
        raise ValueError(f"patron_aa desconocido: {unknown}")
    bad_roles = set(base["rol"]) - set(ROLES)
    if bad_roles:
        raise ValueError(f"rol desconocido: {bad_roles}")
    return Composicion(base, fuente, citas, avisos)
