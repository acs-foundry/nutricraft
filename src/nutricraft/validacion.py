"""T35 · Validación de NutriCraft frente a Odimet (protocolo prefijado en validacion/t35/protocolo.md).

    python -m nutricraft.validacion generar --dir validacion/t35   # registros sintéticos + cálculo de NutriCraft
    python -m nutricraft.validacion cofid --dir validacion/t35 --cofid CoFID_2021.xlsx   # referencia CoFID (enmienda 1)
    python -m nutricraft.validacion analizar --dir validacion/t35 --referencia cofid

Los menús se generan con el catálogo `base` (69 alimentos comunes en España, fáciles de encontrar en Odimet) y se
calculan con el `ampliado`, que lo contiene sin cambios. Configuraciones comparadas:
  A_fdc     composición de la v1.0 (USDA FDC sobre la semilla);
  B_ciqual  capa CIQUAL para macros y minerales y FDC para aminoácidos (ADR-0008 y ADR-0009).
Odimet es la referencia. Diferencia relativa = (NutriCraft − Odimet) / Odimet; Bland-Altman con límites ±1,96 DE.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from . import composicion as c
from . import generador as g
from . import objetivos as o

VARIABLES = ["kcal", "proteina", "grasa", "hc_disp", "fibra", "sodio", "potasio", "fosforo", "calcio"]
# criterio prefijado: |sesgo relativo medio| máximo
CRITERIOS = {"kcal": 0.05, "proteina": 0.05, "sodio": 0.10, "potasio": 0.10, "fosforo": 0.10}
PRIORIDAD_CIQUAL = {"macros": ["ciqual", "fdc", "semilla"], "minerales": ["ciqual", "fdc", "semilla"],
                    "aminoacidos": ["fdc", "semilla"]}
PERFILES_VALIDACION = ("uax_mediterranea", "uax_hiperproteica", "erc_nd", "control", "mantenimiento")
PERSONAS = {  # una persona sintética fija por perfil (sin datos reales)
    "uax_mediterranea": o.Persona(codigo="V01", sexo="M", edad=21, peso=60, talla=165),
    "uax_hiperproteica": o.Persona(codigo="V02", sexo="H", edad=23, peso=78, talla=180),
    "erc_nd": o.Persona(codigo="V03", sexo="H", edad=64, peso=74, talla=171),
    "control": o.Persona(codigo="V04", sexo="M", edad=45, peso=82, talla=163),
    "mantenimiento": o.Persona(codigo="V05", sexo="H", edad=38, peso=72, talla=176),
}
ESTADO = {"tal_cual": "tal cual", "cocinado": "cocinado", "crudo": "crudo"}


def _totales(comp: c.Composicion, items: pd.DataFrame) -> dict[str, float]:
    t = comp.calcular(items[["id", "gramos"]])
    s = t[[n for n in c.NUTRIENTES]].sum()
    out = {n: float(s[n]) for n in ("kcal", "proteina", "grasa", "fibra", "sodio", "potasio", "fosforo", "calcio")}
    out["hc_dif"] = float(s["hc"])
    out["hc_disp"] = float(s["hc"] - s["fibra"])
    return out


def generar(d: Path, n_por_perfil: int = 4, perfiles=PERFILES_VALIDACION, tiempo_max: int = 25,
            catalogo_menu: str = "base") -> None:
    """Genera los registros (menús de un día), el cálculo de NutriCraft en A y B y la plantilla para Odimet."""
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    comp_a = c.cargar(catalogo="ampliado", prioridad={"*": ["fdc", "semilla"]})
    comp_b = c.cargar(catalogo="ampliado", prioridad=PRIORIDAD_CIQUAL)
    comp_menu = c.cargar(catalogo=catalogo_menu, prioridad={"*": ["fdc", "semilla"]})
    registros, resultados, k = [], [], 0
    for perfil in perfiles:
        persona = PERSONAS[perfil]
        obj = o.calcular_objetivos(persona, o.PERFILES[perfil])
        for semilla in range(n_por_perfil):
            k += 1
            rid = f"R{k:02d}"
            menu = g.generar(comp_menu, obj, dias=1, semilla=semilla, tiempo_max=tiempo_max)
            it = menu.items.groupby(["comida", "id"], sort=False, as_index=False)["gramos"].sum()
            for i, r in enumerate(it.itertuples(), start=1):
                registros.append({"registro": rid, "perfil": perfil, "linea": i, "comida": r.comida,
                                  "alimento_id": r.id, "nombre": comp_a.tabla.at[r.id, "nombre"],
                                  "estado": ESTADO.get(str(comp_a.tabla.at[r.id, "estado_ref"]), "tal cual"),
                                  "gramos": float(r.gramos), "ndb_fdc": comp_a.tabla.at[r.id, "ndb"]})
            for nombre, comp in (("A_fdc", comp_a), ("B_ciqual", comp_b)):
                resultados.append({"registro": rid, "configuracion": nombre, **_totales(comp, it)})
    reg = pd.DataFrame(registros)
    reg.to_csv(d / "registros.csv", index=False)
    pd.DataFrame(resultados).round(3).to_csv(d / "nutricraft_resultados.csv", index=False)
    plantilla = d / "odimet_resultados.csv"
    if plantilla.exists() and pd.read_csv(plantilla)[VARIABLES].notna().any().any():
        print(f"{plantilla.name} ya tiene valores de Odimet: no se toca")
        return
    pd.DataFrame({"registro": sorted(reg["registro"].unique()), **{v: pd.NA for v in VARIABLES}}).to_csv(
        plantilla, index=False)


NOMBRES_REFERENCIA = {"odimet": "Odimet", "cofid": "CoFID 2021 (Reino Unido)"}
# columnas de CoFID 2021 -> variables (hojas «1.3 Proximates» y «1.4 Inorganics»)
COFID_PROX = {"Energy (kcal) (kcal)": "kcal", "Protein (g)": "proteina", "Fat (g)": "grasa",
              "Carbohydrate (g)": "hc_disp", "AOAC fibre (g)": "fibra"}
COFID_INOR = {"Sodium (mg)": "sodio", "Potassium (mg)": "potasio", "Phosphorus (mg)": "fosforo", "Calcium (mg)": "calcio"}


def _valor_cofid(x) -> float:
    t = str(x).strip()
    if t in ("Tr", "tr"):
        return 0.0
    try:
        return float(t)
    except ValueError:  # «N» (no determinado), vacío
        return float("nan")


def leer_cofid(ruta: Path) -> pd.DataFrame:
    """CoFID 2021 (índice = Food Code) con nombre y las variables de la validación. «Tr» = 0, «N» = sin dato."""
    prox = pd.read_excel(ruta, sheet_name="1.3 Proximates", dtype=str)
    inor = pd.read_excel(ruta, sheet_name="1.4 Inorganics", dtype=str)
    inor = inor.rename(columns={inor.columns[0]: "Food Code"})
    prox, inor = (t[t["Food Code"].fillna("").str.match(r"^\d")].set_index("Food Code") for t in (prox, inor))
    out = pd.DataFrame({"nombre": prox["Food Name"]})
    for col, var in COFID_PROX.items():
        out[var] = prox[col].map(_valor_cofid)
    for col, var in COFID_INOR.items():
        out[var] = inor[col].reindex(out.index).map(_valor_cofid)
    return out


def referencia_desde_tabla(d: Path, tabla: pd.DataFrame, emparejamiento: pd.DataFrame, nombre: str) -> pd.DataFrame:
    """Totales de cada registro con una tabla de referencia. Una variable de un registro queda sin dato si algún
    alimento está `pendiente` o la tabla no tiene ese valor (enmienda 1). Escribe `<nombre>_resultados.csv`."""
    d = Path(d)
    reg = pd.read_csv(d / "registros.csv")
    emp = emparejamiento.fillna("").set_index("alimento_id")
    filas = []
    for rid, grupo in reg.groupby("registro", sort=True):
        fila = {"registro": rid}
        for var in VARIABLES:
            total = 0.0
            for r in grupo.itertuples():
                cod = emp.at[r.alimento_id, "codigo"] if r.alimento_id in emp.index else ""
                ok = cod and emp.at[r.alimento_id, "revision"] != "pendiente" and cod in tabla.index
                v = tabla.at[cod, var] if ok else float("nan")
                total += float(v) * r.gramos / 100.0
            fila[var] = total
        filas.append(fila)
    out = pd.DataFrame(filas)
    out.round(3).to_csv(d / f"{nombre}_resultados.csv", index=False)
    return out


def comparar_lineas(d: Path, tabla: pd.DataFrame, emparejamiento: pd.DataFrame, nombre: str):
    """Enmienda 2: para cada registro y variable, suma la referencia y NutriCraft (A y B) sobre las mismas líneas (alimento
    emparejado y con valor en la referencia). Escribe `<nombre>_resultados.csv`, `nutricraft_<nombre>_resultados.csv` y
    `<nombre>_cobertura.csv` (fracción de la energía de A que entra en la comparación)."""
    d = Path(d)
    reg = pd.read_csv(d / "registros.csv")
    emp = emparejamiento.fillna("").set_index("alimento_id")
    comps = {"A_fdc": c.cargar(catalogo="ampliado", prioridad={"*": ["fdc", "semilla"]}),
             "B_ciqual": c.cargar(catalogo="ampliado", prioridad=PRIORIDAD_CIQUAL)}
    calc = {k: comp.calcular(reg.rename(columns={"alimento_id": "id"})[["id", "gramos"]]) for k, comp in comps.items()}
    for k in calc:
        calc[k]["hc_disp"] = calc[k]["hc"] - calc[k]["fibra"]
    filas_ref, filas_nux, filas_cob = [], [], []
    for rid, grupo in reg.groupby("registro", sort=True):
        fila_ref, fila_nux = {"registro": rid}, {k: {"registro": rid, "configuracion": k} for k in comps}
        for var in VARIABLES:
            idx, total = [], 0.0
            for i, r in grupo.iterrows():
                cod = emp.at[r.alimento_id, "codigo"] if r.alimento_id in emp.index else ""
                if not cod or emp.at[r.alimento_id, "revision"] == "pendiente" or cod not in tabla.index:
                    continue
                val = tabla.at[cod, var]
                if pd.isna(val):
                    continue
                idx.append(i)
                total += float(val) * r.gramos / 100.0
            fila_ref[var] = total if idx else float("nan")
            for k in comps:
                fila_nux[k][var] = float(calc[k].loc[idx, var].sum()) if idx else float("nan")
            if var == "kcal":
                filas_cob.append({"registro": rid, "cobertura_kcal":
                                  float(calc["A_fdc"].loc[idx, "kcal"].sum() / calc["A_fdc"].loc[grupo.index, "kcal"].sum())})
        filas_ref.append(fila_ref)
        filas_nux += list(fila_nux.values())
    ref, nux, cob = pd.DataFrame(filas_ref), pd.DataFrame(filas_nux), pd.DataFrame(filas_cob)
    ref.round(3).to_csv(d / f"{nombre}_resultados.csv", index=False)
    nux.round(3).to_csv(d / f"nutricraft_{nombre}_resultados.csv", index=False)
    cob.round(4).to_csv(d / f"{nombre}_cobertura.csv", index=False)
    return ref, nux, cob


def analizar(d: Path, referencia: str = "odimet") -> dict:
    """Bland-Altman de A y B frente a la referencia, por variable (registros con dato para esa variable), criterio
    prefijado y regla de decisión; escribe informe_<referencia>.md."""
    d = Path(d)
    ref = pd.read_csv(d / f"{referencia}_resultados.csv").set_index("registro")[VARIABLES].apply(pd.to_numeric)
    if ref.isna().all().all():
        raise ValueError(f"sin valores de {NOMBRES_REFERENCIA.get(referencia, referencia)}: rellena "
                         f"{referencia}_resultados.csv")
    propio = d / f"nutricraft_{referencia}_resultados.csv"  # enmienda 2: NutriCraft sobre las mismas líneas
    res = pd.read_csv(propio if propio.exists() else d / "nutricraft_resultados.csv")
    filas = []
    for conf, grupo in res.groupby("configuracion"):
        x = grupo.set_index("registro")
        for var in VARIABLES:
            y = ref[var].dropna()
            rel = (x.loc[y.index, var] - y) / y
            n = len(rel)
            m = float(rel.mean()) if n else float("nan")
            sd = float(rel.std(ddof=1)) if n > 1 else 0.0
            filas.append({"configuracion": conf, "variable": var, "n": n, "sesgo_rel": m,
                          "lda_inf_rel": m - 1.96 * sd, "lda_sup_rel": m + 1.96 * sd, "limite": CRITERIOS.get(var),
                          "cumple": (n > 0 and abs(m) <= CRITERIOS[var]) if var in CRITERIOS else None})
    tabla = pd.DataFrame(filas)
    crit = tabla[tabla["variable"].isin(list(CRITERIOS))].set_index(["configuracion", "variable"])
    cumple = {conf: bool(crit.loc[conf, "cumple"].all()) for conf in ("A_fdc", "B_ciqual")}
    mejor_b = sum(abs(crit.loc[("B_ciqual", v), "sesgo_rel"]) < abs(crit.loc[("A_fdc", v), "sesgo_rel"])
                  for v in CRITERIOS)
    activar = cumple["B_ciqual"] and mejor_b >= 3
    n = int(ref.notna().any(axis=1).sum())
    _informe(d, referencia, tabla, n, cumple, mejor_b, activar)
    return {"tabla": tabla, "n": n, "cumple_A": cumple["A_fdc"], "cumple_B": cumple["B_ciqual"],
            "mejor_B": mejor_b, "activar_ciqual": activar}


def _informe(d: Path, referencia: str, tabla: pd.DataFrame, n: int, cumple: dict, mejor_b: int, activar: bool) -> None:
    pct = lambda x: f"{100 * x:+.1f} %"  # noqa: E731
    nombre = NOMBRES_REFERENCIA.get(referencia, referencia)
    lineas = [f"# T35 · NutriCraft frente a {nombre}", "", f"Registros con algún dato de referencia: {n}.", "",
              "| Configuración | Variable | n | Sesgo | LdA 95 % | Límite | Cumple |", "|---|---|---|---|---|---|---|"]
    for r in tabla.itertuples():
        lim = f"±{100 * r.limite:.0f} %" if pd.notna(r.limite) else "—"
        ok = "—" if r.cumple is None else ("sí" if r.cumple else "no")
        lineas.append(f"| {r.configuracion} | {r.variable} | {r.n} | {pct(r.sesgo_rel)} | "
                      f"{pct(r.lda_inf_rel)} a {pct(r.lda_sup_rel)} | {lim} | {ok} |")
    lineas += ["", f"- A (FDC, v1.0) cumple el criterio: {'sí' if cumple['A_fdc'] else 'no'}.",
               f"- B (CIQUAL) cumple el criterio: {'sí' if cumple['B_ciqual'] else 'no'}.",
               f"- B tiene menos sesgo que A en {mejor_b} de {len(CRITERIOS)} variables del criterio.",
               f"- **Decisión prefijada: {'activar' if activar else 'no activar'} CIQUAL por defecto.**", ""]
    (d / f"informe_{referencia}.md").write_text("\n".join(lineas), encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m nutricraft.validacion", description=__doc__.split("\n")[0])
    ap.add_argument("orden", choices=("generar", "cofid", "analizar"))
    ap.add_argument("--dir", type=Path, default=Path("validacion/t35"))
    ap.add_argument("--cofid", type=Path, help="CoFID 2021 (.xlsx) para la orden cofid")
    ap.add_argument("--referencia", default="cofid", choices=sorted(NOMBRES_REFERENCIA))
    a = ap.parse_args(argv)
    if a.orden == "generar":
        generar(a.dir)
        print(f"registros y resultados de NutriCraft en {a.dir}")
    elif a.orden == "cofid":
        emp = pd.read_csv(a.dir / "cofid_emparejamiento.csv", dtype=str, keep_default_na=False)
        _, _, cob = comparar_lineas(a.dir, leer_cofid(a.cofid), emp, "cofid")
        print(f"cofid_resultados.csv en {a.dir}; cobertura media de energía {cob['cobertura_kcal'].mean():.0%}")
    else:
        r = analizar(a.dir, a.referencia)
        print(f"{r['n']} registros · A cumple {r['cumple_A']} · B cumple {r['cumple_B']} · "
              f"activar CIQUAL: {r['activar_ciqual']} · informe en {a.dir / f'informe_{a.referencia}.md'}")


if __name__ == "__main__":
    main()
