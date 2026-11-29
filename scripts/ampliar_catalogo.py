"""T37 · añade a data/composicion_fdc.csv las filas USDA FDC de los alimentos de data/catalogos/*.csv que aún no estén,
sacadas de la base completa (data/fdc_completa.csv.gz) por su NDB. Las filas existentes no se tocan.

Uso: python scripts/ampliar_catalogo.py REPO
"""
import sys
from pathlib import Path

import pandas as pd

REPO = Path(sys.argv[1])
DATA = REPO / "data"
ruta = DATA / "composicion_fdc.csv"
actual = pd.read_csv(ruta)
cols = list(actual.columns)
full = pd.read_csv(DATA / "fdc_completa.csv.gz", dtype={"ndb": str}).set_index("ndb")
nuevos = []
for cat in sorted((DATA / "catalogos").glob("*.csv")):
    t = pd.read_csv(cat, dtype={"ndb": str})
    for _, r in t[~t["id"].isin(set(actual["id"]) | {n["id"] for n in nuevos})].iterrows():
        if pd.isna(r["ndb"]) or r["ndb"] not in full.index:
            raise SystemExit(f"{cat.name}: {r['id']} sin NDB válido ({r['ndb']})")
        fila = full.loc[r["ndb"]]
        nuevos.append({"id": r["id"], **{c: fila[c] for c in cols if c != "id"}})
if nuevos:
    pd.DataFrame(nuevos)[cols].to_csv(ruta, mode="a", header=False, index=False)
print(f"{len(nuevos)} filas nuevas en {ruta.name} (total {len(actual) + len(nuevos)})")
