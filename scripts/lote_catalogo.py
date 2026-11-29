"""T37 · añade un lote de alimentos al catálogo ampliado a partir de una especificación revisada.

Uso: python scripts/lote_catalogo.py REPO data/catalogos/lotes/lote2.csv

Especificación (CSV): plantilla, id, nombre, ndb, estado_ref, etiquetas_extra, cambios, nota
  - plantilla: una de PLANTILLAS (las de T14: grupo, rol, origen, patrón de aminoácidos, comidas y raciones)
  - cambios: «clave=valor;clave=valor». Un valor puede llevar «;» (comidas=MM;M, etiquetas=a;b): los trozos sin «=»
    se pegan al valor anterior. Una clave de nutriente (agsat=0.9) rellena un hueco de FDC: la nota debe explicarlo.
Macros y minerales salen de la base USDA FDC completa por su NDB; después hay que correr scripts/ampliar_catalogo.py.
Cada fila entra con revision=claude-provisional hasta que la vea una dietista.
"""
import sys
from pathlib import Path

import pandas as pd

PLANTILLAS = {  # grupo, rol, origen, patron_aa, comidas, min_g, max_g, porcion_g, max_semana, etiquetas (como en T14)
    "lac": ("lacteos", "lacteo", "animal", "lacteo", "D;MM;M;X", 100, 250, 125, 14, "lacteo"),
    "queso": ("lacteos", "lacteo", "animal", "lacteo", "D;M;X", 20, 80, 40, 5, "lacteo"),
    "huevo": ("huevos", "proteina", "animal", "huevo", "D;C;X", 50, 150, 60, 7, "huevo"),
    "carne_b": ("carnes", "proteina", "animal", "carne", "C;X", 80, 220, 120, 3, "carne_blanca"),
    "carne_r": ("carnes", "proteina", "animal", "carne", "C;X", 80, 200, 120, 2, "carne_roja"),
    "embutido": ("carnes", "proteina", "animal", "carne", "D;MM;M", 15, 50, 30, 2, "carne_roja;procesada;alto_sodio"),
    "pesc": ("pescados", "proteina", "animal", "pescado", "C;X", 100, 250, 150, 2, "pescado"),
    "azul": ("pescados", "proteina", "animal", "pescado", "C;X", 100, 220, 130, 2, "pescado;pescado_azul"),
    "marisco": ("pescados", "proteina", "animal", "pescado", "C;X", 80, 200, 120, 2, "pescado;marisco"),
    "leg": ("legumbres", "legumbre", "vegetal", "legumbre", "C;X", 120, 300, 200, 3, "legumbre"),
    "soja": ("legumbres", "proteina", "vegetal", "soja", "C;X", 80, 200, 120, 3, "legumbre;soja"),
    "cer": ("cereales", "cereal", "vegetal", "trigo", "C;X", 100, 300, 180, 4, "cereal"),
    "cer_d": ("cereales", "cereal", "vegetal", "trigo", "D;MM;M", 20, 80, 40, 7, "cereal"),
    "pan": ("cereales", "cereal", "vegetal", "trigo", "D;MM;C;M;X", 30, 120, 60, 14, "cereal;pan"),
    "tub": ("tuberculos", "cereal", "vegetal", "patata", "C;X", 100, 300, 200, 4, "tuberculo"),
    "verd": ("verduras", "verdura", "vegetal", "verdura", "C;X", 100, 250, 150, 3, "verdura"),
    "ensal": ("verduras", "verdura", "vegetal", "verdura", "C;X", 30, 150, 80, 14, "verdura"),
    "fruta": ("frutas", "fruta", "vegetal", "fruta", "D;MM;C;M;X", 100, 250, 150, 5, "fruta"),
    "f_seca": ("frutas", "fruta", "vegetal", "fruta", "D;MM;M", 15, 50, 30, 3, "fruta;azucar"),
    "fsecos": ("frutos_secos", "frutos_secos", "vegetal", "frutos_secos", "D;MM;M", 15, 40, 30, 7, "frutos_secos"),
    "grasa": ("grasas", "grasa", "vegetal", "ninguno", "D;C;X", 5, 30, 10, 7, ""),
    "dulce": ("azucares", "dulce", "vegetal", "trigo", "D;MM;M", 20, 80, 40, 2, "azucar"),
    "dulce_l": ("azucares", "dulce", "animal", "lacteo", "MM;M;C;X", 80, 150, 125, 2, "azucar;lacteo"),
    "supl": ("suplementos", "suplemento", "vegetal", "soja", "D;MM;M", 20, 40, 30, 14, "suplemento"),
}
CAMPOS = ["grupo", "rol", "origen", "patron_aa", "comidas", "min_g", "max_g", "porcion_g", "max_semana", "etiquetas"]
NUTR = ["kcal", "proteina", "grasa", "agsat", "hc", "fibra", "sodio", "potasio", "fosforo", "calcio"]
ENTEROS = ("min_g", "max_g", "porcion_g", "max_semana")


def cambios(texto) -> dict:
    out, clave = {}, None
    for trozo in str(texto or "").split(";"):
        if not trozo:
            continue
        if "=" in trozo:
            clave, valor = trozo.split("=", 1)
            out[clave] = valor
        elif clave:
            out[clave] += ";" + trozo
    return out


def main(repo: Path, lote: Path) -> None:
    ruta = repo / "data" / "catalogos" / "ampliado.csv"
    cat = pd.read_csv(ruta, dtype={"ndb": str})
    spec = pd.read_csv(lote, dtype={"ndb": str}, keep_default_na=False)
    full = pd.read_csv(repo / "data" / "fdc_completa.csv.gz", dtype={"ndb": str}).set_index("ndb")
    dup = set(spec["id"]) & set(cat["id"])
    if dup:
        raise SystemExit(f"ids ya en el catálogo: {sorted(dup)}")
    filas = []
    for r in spec.itertuples():
        if r.ndb not in full.index:
            raise SystemExit(f"{r.id}: NDB {r.ndb} no está en la base FDC")
        f = dict(zip(CAMPOS, PLANTILLAS[r.plantilla]))
        extra = [e for e in str(r.etiquetas_extra).split(";") if e]
        f["etiquetas"] = ";".join(dict.fromkeys([e for e in f["etiquetas"].split(";") if e] + extra))
        rellenos = {}
        for k, v in cambios(r.cambios).items():
            if k in NUTR:
                rellenos[k] = float(v)
            else:
                f[k] = int(v) if k in ENTEROS else v
        if not f["min_g"] <= f["porcion_g"] <= f["max_g"]:
            raise SystemExit(f"{r.id}: raciones incoherentes {f['min_g']} ≤ {f['porcion_g']} ≤ {f['max_g']}")
        fdc = full.loc[r.ndb]
        valores = {n: float(fdc[n]) for n in NUTR}
        for n, v in rellenos.items():
            if not pd.isna(valores[n]):
                raise SystemExit(f"{r.id}: {n} ya tiene valor en FDC ({valores[n]}); no se sustituye")
            valores[n] = v
        huecos = [n for n, v in valores.items() if pd.isna(v)]
        if huecos:
            raise SystemExit(f"{r.id}: FDC sin {huecos}; da el valor en «cambios» y explícalo en la nota")
        filas.append({"id": r.id, "nombre": r.nombre, **f, "ndb": r.ndb, "busqueda_fdc": fdc["descripcion"],
                      **valores, "estado_ref": r.estado_ref,
                      "fuente_catalogo": lote.stem, "revision": "claude-provisional", "nota_revision": r.nota})
    pd.concat([cat, pd.DataFrame(filas)[cat.columns]], ignore_index=True).to_csv(ruta, index=False)
    print(f"{len(filas)} alimentos añadidos desde {lote.name} (catálogo: {len(cat) + len(filas)})")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
