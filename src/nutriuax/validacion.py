"""T35 · Validación de NutriUAX frente a Odimet (protocolo prefijado en validacion/odimet/protocolo.md).

    python -m nutriuax.validacion generar --dir validacion/odimet   # registros sintéticos + cálculo de NutriUAX
    python -m nutriuax.validacion analizar --dir validacion/odimet  # cuando SM haya rellenado odimet_resultados.csv

Los menús se generan con el catálogo `base` (69 alimentos comunes en España, fáciles de encontrar en Odimet) y se
calculan con el `ampliado`, que lo contiene sin cambios. Configuraciones comparadas:
  A_fdc     composición de la v1.0 (USDA FDC sobre la semilla);
  B_ciqual  capa CIQUAL para macros y minerales y FDC para aminoácidos (ADR-0008 y ADR-0009).
Odimet es la referencia. Diferencia relativa = (NutriUAX − Odimet) / Odimet; Bland-Altman con límites ±1,96 DE.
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
    """Genera los registros (menús de un día), el cálculo de NutriUAX en A y B y la plantilla para Odimet."""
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
    pd.DataFrame(resultados).round(3).to_csv(d / "nutriuax_resultados.csv", index=False)
    plantilla = d / "odimet_resultados.csv"
    if plantilla.exists() and pd.read_csv(plantilla)[VARIABLES].notna().any().any():
        print(f"{plantilla.name} ya tiene valores de Odimet: no se toca")
        return
    pd.DataFrame({"registro": sorted(reg["registro"].unique()), **{v: pd.NA for v in VARIABLES}}).to_csv(
        plantilla, index=False)


def analizar(d: Path) -> dict:
    """Bland-Altman de A y B frente a Odimet, criterio prefijado y regla de decisión; escribe informe.md."""
    d = Path(d)
    od = pd.read_csv(d / "odimet_resultados.csv").set_index("registro")[VARIABLES].apply(pd.to_numeric)
    od = od.dropna(how="any")
    if od.empty:
        raise ValueError("sin valores de Odimet: rellena odimet_resultados.csv (todas las columnas de cada registro)")
    res = pd.read_csv(d / "nutriuax_resultados.csv")
    filas = []
    for conf, grupo in res.groupby("configuracion"):
        x = grupo.set_index("registro").loc[od.index, VARIABLES]
        for var in VARIABLES:
            rel = (x[var] - od[var]) / od[var]
            m, sd = float(rel.mean()), float(rel.std(ddof=1)) if len(rel) > 1 else 0.0
            filas.append({"configuracion": conf, "variable": var, "n": len(rel), "sesgo_rel": m,
                          "lda_inf_rel": m - 1.96 * sd, "lda_sup_rel": m + 1.96 * sd,
                          "limite": CRITERIOS.get(var), "cumple": abs(m) <= CRITERIOS[var] if var in CRITERIOS else None})
    tabla = pd.DataFrame(filas)
    crit = tabla[tabla["variable"].isin(list(CRITERIOS))].set_index(["configuracion", "variable"])
    cumple = {conf: bool(crit.loc[conf, "cumple"].all()) for conf in ("A_fdc", "B_ciqual")}
    mejor_b = sum(abs(crit.loc[("B_ciqual", v), "sesgo_rel"]) < abs(crit.loc[("A_fdc", v), "sesgo_rel"])
                  for v in CRITERIOS)
    activar = cumple["B_ciqual"] and mejor_b >= 3
    _informe(d, tabla, len(od), cumple, mejor_b, activar)
    return {"tabla": tabla, "n": len(od), "cumple_A": cumple["A_fdc"], "cumple_B": cumple["B_ciqual"],
            "mejor_B": mejor_b, "activar_ciqual": activar}


def _informe(d: Path, tabla: pd.DataFrame, n: int, cumple: dict, mejor_b: int, activar: bool) -> None:
    pct = lambda x: f"{100 * x:+.1f} %"  # noqa: E731
    lineas = ["# T35 · NutriUAX frente a Odimet", "", f"Registros analizados: {n}.", "",
              "| Configuración | Variable | Sesgo | LdA 95 % | Límite | Cumple |", "|---|---|---|---|---|---|"]
    for r in tabla.itertuples():
        lim = f"±{100 * r.limite:.0f} %" if r.limite else "—"
        ok = "—" if r.cumple is None else ("sí" if r.cumple else "no")
        lineas.append(f"| {r.configuracion} | {r.variable} | {pct(r.sesgo_rel)} | "
                      f"{pct(r.lda_inf_rel)} a {pct(r.lda_sup_rel)} | {lim} | {ok} |")
    lineas += ["", f"- A (FDC, v1.0) cumple el criterio: {'sí' if cumple['A_fdc'] else 'no'}.",
               f"- B (CIQUAL) cumple el criterio: {'sí' if cumple['B_ciqual'] else 'no'}.",
               f"- B tiene menos sesgo que A en {mejor_b} de {len(CRITERIOS)} variables del criterio.",
               f"- **Decisión prefijada: {'activar' if activar else 'no activar'} CIQUAL por defecto.**", ""]
    (d / "informe.md").write_text("\n".join(lineas), encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m nutriuax.validacion", description=__doc__.split("\n")[0])
    ap.add_argument("orden", choices=("generar", "analizar"))
    ap.add_argument("--dir", type=Path, default=Path("validacion/odimet"))
    a = ap.parse_args(argv)
    if a.orden == "generar":
        generar(a.dir)
        print(f"registros y resultados de NutriUAX en {a.dir}")
    else:
        r = analizar(a.dir)
        print(f"{r['n']} registros · A cumple {r['cumple_A']} · B cumple {r['cumple_B']} · "
              f"activar CIQUAL: {r['activar_ciqual']} · informe en {a.dir / 'informe.md'}")


if __name__ == "__main__":
    main()
