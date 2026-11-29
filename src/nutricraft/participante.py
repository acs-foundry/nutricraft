"""Documentos para el participante o paciente (T46): menú semanal, lista de la compra, cambios equivalentes, pautas
por fármaco y consejos del plan, en lenguaje llano.

Distinto del dossier clínico (`office.py`), que es para el profesional. Solo lleva el código seudonimizado de la persona,
nunca su nombre. Formatos: Markdown, HTML autocontenido e imprimible en A4 y, si está `wordcraft-cli`, DOCX y PDF.
"""
from __future__ import annotations

import html as _html
import math
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path
from typing import Any

from . import coccion, farmacos
from . import intercambios as ic
from .composicion import Composicion
from .generador import Menu
from .objetivos import Persona

SECCIONES = {
    "lacteos": "Lácteos y huevos", "huevos": "Lácteos y huevos", "carnes": "Carnicería", "pescados": "Pescadería",
    "verduras": "Frutería y verdulería", "frutas": "Frutería y verdulería", "tuberculos": "Frutería y verdulería",
    "cereales": "Panadería y cereales", "legumbres": "Despensa", "azucares": "Despensa", "frutos_secos": "Despensa",
    "grasas": "Despensa", "suplementos": "Otros", "fdc": "Otros",
}
ORDEN_SECCIONES = ["Frutería y verdulería", "Carnicería", "Pescadería", "Lácteos y huevos", "Panadería y cereales",
                   "Despensa", "Otros"]
NOMBRE_PLAN = {
    "uax_mediterranea": "Plan mediterráneo", "uax_hiperproteica": "Plan rico en proteína",
    "erc_nd": "Plan para el cuidado del riñón", "erc_hd": "Plan para hemodiálisis",
    "bcaa_intervencion": "Plan del estudio de proteína", "mantenimiento": "Plan de mantenimiento",
    "control": "Plan de control de peso", "volumen": "Plan para quien entrena", "crecimiento_adolescente":
    "Plan para adolescentes",
}
CONSEJOS_COMUNES = [
    "Usa aceite de oliva virgen extra para cocinar y aliñar, en las cantidades del menú.",
    "Bebe agua a lo largo del día, salvo que tu equipo te haya indicado otra cosa.",
    "Si no te apetece un alimento, cámbialo por otro de la tabla de cambios equivalentes.",
]
CONSEJOS_RENALES = [
    "Legumbres, verduras y patatas: pélalas y córtalas en trozos, ponlas en remojo unas horas y cuécelas dos veces "
    "cambiando el agua (doble cocción). Así pierden buena parte del potasio.",
    "Cocina sin sal añadida y evita embutidos, conservas, quesos curados y platos preparados, que llevan mucha sal.",
    "Bebe la cantidad de líquido que te haya indicado tu equipo; puede ser distinta de la habitual.",
]
AVISO = ("Este plan es orientativo y lo ha preparado tu equipo con la herramienta NutriCraft. No sustituye el consejo de "
         "tu dietista, médico o enfermera: consulta con ellos cualquier cambio, sobre todo si tomas medicación o tienes "
         "una enfermedad.")
# pautas por fármaco en lenguaje llano (la versión clínica está en farmacos.VADEMECUM)
PAUTAS_LLANAS = {
    "acenocumarol_warfarina": "Come verdura de hoja verde (espinacas, brócoli, lechuga) en cantidad parecida todos los "
                              "días. No la quites ni la dobles de golpe sin hablar con tu equipo.",
    "levotiroxina": "Tómala en ayunas, solo con agua, media hora o una hora antes del desayuno. Deja unas 4 horas antes "
                    "de tomar calcio, hierro o mucha soja.",
    "ieca_ara2": "Cuida la sal y el potasio: cocina sin sal, no uses «sal baja en sodio» (lleva potasio) y, en "
                 "legumbres, verduras y patatas, usa la doble cocción.",
    "espironolactona": "Evita la «sal baja en sodio» (lleva potasio) y no tomes mucha fruta y verdura rica en potasio "
                       "sin consultarlo; tu equipo te dirá cuánta.",
    "furosemida": "Toma poca sal y come fruta y verdura cada día, salvo que tu equipo te diga otra cosa.",
    "tiazidas": "Come fruta y verdura cada día, toma poca sal y no tomes suplementos de calcio por tu cuenta.",
    "estatinas": "No tomes pomelo ni su zumo. Come avena y legumbres a menudo y pocas grasas de origen animal.",
    "levodopa": "Tómala media hora o una hora antes de comer. Puede ayudar dejar la mayor parte de la carne, el "
                "pescado y los huevos para la cena; coméntalo con tu equipo.",
    "metformina": "Tómala con las comidas para sentarla mejor. Incluye a menudo huevos, lácteos, pescado o carne "
                  "(vitamina B12).",
    "bifosfonatos": "Tómalo en ayunas, solo con agua, y espera al menos media hora antes de comer o beber leche.",
    "quelantes_fosforo": "Tómalo siempre con las comidas principales, como te indicaron. Evita quesos curados, "
                         "embutidos, refrescos de cola y productos con fosfatos añadidos.",
    "ibp": "Si lo tomas mucho tiempo, incluye lácteos cada día y fruta con vitamina C junto a legumbres o verduras.",
    "corticoides": "Toma poca sal y pocos dulces, incluye lácteos cada día y proteína en cada comida.",
    "litio": "Toma la sal de forma parecida todos los días (ni la quites ni la aumentes de golpe) y bebe agua con "
             "regularidad.",
    "imao": "Evita quesos curados, embutidos curados, salsa de soja y otros fermentados, pescado ahumado o en "
            "escabeche y fruta pasada.",
    "tetraciclinas_quinolonas": "Sepáralo al menos 2 horas de la leche, los yogures, las bebidas vegetales con calcio "
                                "y los suplementos de minerales.",
    "digoxina": "Tómala separada de comidas con mucho salvado o avena.",
    "ciclosporina_tacrolimus": "No tomes pomelo ni su zumo y modera la granada. Tómalo siempre de la misma forma "
                               "respecto a las comidas y cuida la higiene de los alimentos.",
    "metotrexato": "Come verdura de hoja verde a menudo, toma el ácido fólico los días que te indicaron y no bebas "
                   "alcohol.",
    "insulina_sulfonilureas": "Reparte el pan, el arroz, la pasta, las patatas y las legumbres en todas las comidas, "
                              "sin saltarte ninguna.",
    "sglt2": "No hagas dietas sin hidratos ni ayunos largos y bebe agua a lo largo del día.",
    "glp1": "Haz raciones pequeñas con proteína en cada comida (huevo, pescado, carne, lácteos o legumbres) y bebe agua.",
    "alopurinol": "Modera el marisco, las sardinas y la carne roja; los lácteos, los huevos y las legumbres son buenas "
                  "opciones. Bebe agua.",
    "hierro_oral": "Tómalo con fruta rica en vitamina C (naranja, kiwi, fresas) y separado al menos 2 horas de la "
                   "leche, el café y el té.",
}
ORDEN_COMIDAS = {"D": 0, "MM": 1, "C": 2, "M": 3, "X": 4}
_PREPARACION = (r"\s*\b(cocid[oa]s?|asad[oa]s?|a la plancha|al horno|al vapor|hervid[oa]s?|frit[oa]s?|"
                r"en conserva|al natural)\b")  # «(lata)» y «(barra)» se conservan: orientan la compra
# medidas caseras: id del catálogo (o prefijo) -> (gramos de 1 unidad, singular, plural)
MEDIDAS = {
    "aove": (10, "cucharada", "cucharadas"), "aceite": (10, "cucharada", "cucharadas"),
    "leche": (200, "vaso", "vasos"), "yogur": (125, "yogur", "yogures"), "huevo": (55, "huevo", "huevos"),
    "pan": (30, "rebanada", "rebanadas"), "manzana": (180, "pieza", "piezas"), "pera": (180, "pieza", "piezas"),
    "naranja": (200, "pieza", "piezas"), "platano": (120, "pieza", "piezas"), "kiwi": (75, "pieza", "piezas"),
    "melocoton": (150, "pieza", "piezas"), "mandarina": (80, "pieza", "piezas"),
    "almendras": (30, "puñado", "puñados"), "nueces": (30, "puñado", "puñados"), "cacahuetes": (30, "puñado", "puñados"),
    "miel": (15, "cucharada", "cucharadas"), "mermelada": (15, "cucharada", "cucharadas"),
}


def medida_casera(id_alimento: str, gramos: float) -> str:
    """«1 cucharada», «2 piezas»… cuando la cantidad se acerca a medias unidades; si no, cadena vacía."""
    clave = next((k for k in sorted(MEDIDAS, key=len, reverse=True) if id_alimento.startswith(k)), None)
    if clave is None:
        return ""
    g_ud, sing, plur = MEDIDAS[clave]
    n = round(gramos / g_ud * 2) / 2
    if n <= 0 or abs(n * g_ud - gramos) > 0.25 * g_ud:
        return ""
    texto = f"{n:g}".replace(".", ",")
    return f"{texto} {sing if n <= 1 else plur}"


def nombre_compra(nombre: str) -> str:
    """Nombre para la lista de la compra, sin la preparación («Arroz blanco cocido» → «Arroz blanco»)."""
    limpio = re.sub(_PREPARACION, "", nombre, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", limpio).strip(" ,") or nombre


def unidades_compra(id_alimento: str, gramos: float) -> str:
    """«unas 8 piezas» para fruta, huevos o yogures; cadena vacía si no aplica."""
    clave = next((k for k in sorted(MEDIDAS, key=len, reverse=True) if id_alimento.startswith(k)), None)
    if clave is None or MEDIDAS[clave][1] in ("cucharada", "puñado", "vaso", "rebanada"):
        return ""
    g_ud, sing, plur = MEDIDAS[clave]
    n = max(1, round(gramos / g_ud))
    if n == 1:
        return f"1 {sing}"
    return f"{'unas' if plur.endswith('as') else 'unos'} {n} {plur}"


def redondear_compra(gramos: float, paso: int = 50) -> int:
    """Cantidad de compra: hacia arriba, a múltiplos de `paso` gramos (nunca menos de un paso)."""
    return max(paso, int(math.ceil(gramos / paso) * paso))


def _cambios(menu: Menu, comp: Composicion, n: int = 5, renal: bool = False) -> list[dict[str, Any]]:
    """Para cada alimento del menú, hasta `n` alternativas del mismo grupo de intercambio, en cantidad equivalente.
    En planes renales solo se ofrecen cambios que no aportan más sodio, potasio ni fósforo (con un 10 % de margen) y
    nunca alimentos marcados como altos en sodio."""
    t = comp.tabla
    usados = menu.items.groupby("id", sort=False)["gramos"].median()
    salida = []
    for fid, gramos in usados.items():
        if fid not in t.index:
            continue
        grupo, g_eq = ic.gramos_por_intercambio(fid, comp)
        if t.at[fid, "rol"] == "grasa":
            continue  # el aceite no se cambia: va en todas las comidas
        n_int = gramos / g_eq
        candidatos = []
        for otro in t.index:
            if otro == fid or t.at[otro, "rol"] != t.at[fid, "rol"]:
                continue
            g2, eq2 = ic.gramos_por_intercambio(otro, comp)
            if g2 != grupo:
                continue
            if renal:
                if "alto_sodio" in t.at[otro, "etiquetas_set"]:
                    continue
                cant_o, cant_f = n_int * eq2 / 100, gramos / 100
                if any(float(t.at[otro, m]) * cant_o > 1.10 * float(t.at[fid, m]) * cant_f + 1
                       for m in ("sodio", "potasio", "fosforo")):
                    continue
            dif = abs(float(t.at[otro, "proteina"]) / 100 * eq2 - float(t.at[fid, "proteina"]) / 100 * g_eq)
            candidatos.append((dif, otro, eq2))
        candidatos.sort(key=lambda x: (x[0], x[1]))
        opciones = [{"id": o, "nombre": str(t.at[o, "nombre"]), "gramos": int(5 * round(n_int * eq2 / 5))}
                    for _, o, eq2 in candidatos[:n] if n_int * eq2 >= 2.5]
        if opciones:
            salida.append({"id": fid, "nombre": str(t.at[fid, "nombre"]), "gramos": int(round(gramos)),
                           "grupo": grupo, "grupo_nombre": ic.GRUPOS_INTERCAMBIO[grupo].nombre, "opciones": opciones})
    return salida


def documento(menu: Menu, persona: Persona, comp: Composicion, medicamentos: list[str] | None = None,
              erc_doble_coccion: bool = False) -> dict[str, Any]:
    """Contenido del documento del participante (independiente del formato)."""
    clave = menu.objetivos.perfil.clave
    e = coccion.enriquecer_menu_coccion(menu.items, comp, erc_doble_coccion=erc_doble_coccion)
    dias = []
    for (n_dia, dia), g_dia in e.groupby(["n_dia", "dia"], sort=True):
        comidas = []
        g_dia = g_dia.assign(_o=g_dia["cod_comida"].map(ORDEN_COMIDAS).fillna(9)).sort_values("_o", kind="stable")
        for comida, g_c in g_dia.groupby("comida", sort=False):
            comidas.append({"comida": comida, "alimentos": [
                {"id": r.id, "nombre": r.nombre, "gramos_plato": int(round(r.gramos_cocinado)),
                 "medida": medida_casera(str(r.id), float(r.gramos_cocinado))} for r in g_c.itertuples()]})
        dias.append({"n_dia": int(n_dia), "dia": dia, "comidas": comidas})
    t = comp.tabla
    compra: dict[str, list] = {}
    for (fid, nombre), g in e.groupby(["id", "nombre"], sort=False)["gramos_crudo"]:
        seccion = SECCIONES.get(str(t.at[fid, "grupo"]) if fid in t.index else "", "Otros")
        total = float(g.sum())
        compra.setdefault(seccion, []).append({"nombre": nombre_compra(nombre), "nombre_menu": nombre,
                                               "gramos_compra": redondear_compra(total),
                                               "unidades": unidades_compra(str(fid), total)})
    compra_lista = [{"seccion": s, "alimentos": sorted(compra[s], key=lambda x: x["nombre"])}
                    for s in ORDEN_SECCIONES if s in compra]
    alertas = farmacos.evaluar_interacciones(medicamentos or [], menu=menu)["alertas"] if medicamentos else []
    pautas = [{"farmaco": a["farmaco"], "que_hacer": PAUTAS_LLANAS.get(a["clave"], a["recomendacion"]),
               "alimentos_del_menu": a["alimentos_detectados"]} for a in alertas]
    consejos = list(CONSEJOS_COMUNES)
    if erc_doble_coccion or clave in ("erc_nd", "erc_hd"):
        consejos = CONSEJOS_RENALES + consejos
    return {"codigo": persona.codigo, "plan": NOMBRE_PLAN.get(clave, menu.objetivos.perfil.nombre),
            "fecha": date.today().isoformat(), "dias": len(dias), "menu": dias, "compra": compra_lista,
            "cambios": _cambios(menu, comp, renal=clave in ("erc_nd", "erc_hd") or erc_doble_coccion),
            "farmacos": pautas, "consejos": consejos, "aviso": AVISO}


def _cant(a: dict) -> str:
    return f"{a['gramos_plato']} g" + (f" ({a['medida']})" if a["medida"] else "")


def a_markdown(doc: dict[str, Any], cabecera: str | None = None) -> str:
    L = [f"# Tu plan de alimentación · {doc['plan']}", ""]
    if cabecera:
        L += [f"*{cabecera}*", ""]
    L += [f"Código: **{doc['codigo']}** · Fecha: {doc['fecha']} · {doc['dias']} días", "",
          "Las cantidades son las del plato, ya cocinado cuando el alimento se cocina.", "", "## Menú", ""]
    for d in doc["menu"]:
        L.append(f"### {d['dia']}")
        for c in d["comidas"]:
            L.append(f"- **{c['comida']}:** " + "; ".join(f"{a['nombre']} {_cant(a)}" for a in c["alimentos"]))
        L.append("")
    L += ["## Lista de la compra", "", f"Para los {doc['dias']} días, en crudo y redondeado hacia arriba.", ""]
    for s in doc["compra"]:
        L.append(f"**{s['seccion']}:** " + "; ".join(
            f"{a['nombre']} {a['gramos_compra']} g" + (f" ({a['unidades']})" if a["unidades"] else "")
            for a in s["alimentos"]))
        L.append("")
    if doc["cambios"]:
        L += ["## Cambios equivalentes", "", "Puedes cambiar un alimento por otro de su línea, en la cantidad indicada.", ""]
        for c in doc["cambios"]:
            ops = "; ".join(f"{o['nombre']} {o['gramos']} g" for o in c["opciones"])
            L.append(f"- **{c['nombre']} {c['gramos']} g** → {ops}")
        L.append("")
    if doc["farmacos"]:
        L += ["## Tu medicación y la comida", ""]
        for f in doc["farmacos"]:
            extra = f" En tu menú: {', '.join(f['alimentos_del_menu'])}." if f["alimentos_del_menu"] else ""
            L.append(f"- **{f['farmaco']}:** {f['que_hacer']}{extra}")
        L.append("")
    L += ["## Consejos", ""] + [f"- {c}" for c in doc["consejos"]] + ["", "---", "", f"*{doc['aviso']}*", ""]
    return "\n".join(L)


_CSS = """
:root{--p:#0F6B5E;--p2:#164E63;--claro:#E6F4F1;--tinta:#1E293B;--gris:#5B6573;--borde:#E2E8F0}
body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--tinta);max-width:900px;margin:0 auto;
padding:24px;line-height:1.45;background:#fff}
h1{color:var(--p2);margin:0 0 4px}h2{color:var(--p);border-bottom:2px solid var(--claro);padding-bottom:4px;margin-top:28px}
.meta{color:var(--gris)}.cab{background:var(--claro);border-left:4px solid var(--p);padding:6px 10px;margin:8px 0}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid var(--borde);padding:6px;vertical-align:top;
text-align:left}th{background:var(--claro)}.dia{page-break-inside:avoid;margin-bottom:12px}.aviso{color:var(--gris);
font-size:13px;border-top:1px solid var(--borde);padding-top:8px;margin-top:24px}
@media print{body{padding:0;max-width:none}h2{page-break-after:avoid}.dia,.seccion{page-break-inside:avoid}
@page{size:A4;margin:16mm}}
"""


def a_html(doc: dict[str, Any], cabecera: str | None = None) -> str:
    e = _html.escape
    P = ['<!doctype html><html lang="es"><head><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">',
         f"<title>{e(doc['plan'])} · {e(doc['codigo'])}</title><style>{_CSS}</style></head><body>",
         f"<h1>Tu plan de alimentación · {e(doc['plan'])}</h1>"]
    if cabecera:
        P.append(f'<div class="cab">{e(cabecera)}</div>')
    P.append(f'<p class="meta">Código: <b>{e(doc["codigo"])}</b> · Fecha: {e(doc["fecha"])} · {doc["dias"]} días. '
             "Las cantidades son las del plato, ya cocinado cuando el alimento se cocina.</p><h2>Menú</h2>")
    for d in doc["menu"]:
        P.append(f'<div class="dia"><table><tr><th colspan="2">{e(d["dia"])}</th></tr>')
        for c in d["comidas"]:
            txt = "<br>".join(f"{e(a['nombre'])} — {e(_cant(a))}" for a in c["alimentos"])
            P.append(f'<tr><td style="width:22%"><b>{e(c["comida"])}</b></td><td>{txt}</td></tr>')
        P.append("</table></div>")
    P.append(f"<h2>Lista de la compra</h2><p class=\"meta\">Para los {doc['dias']} días, en crudo y redondeado hacia "
             "arriba.</p>")
    for s in doc["compra"]:
        filas = "".join(f"<tr><td>{e(a['nombre'])}</td><td>{a['gramos_compra']} g"
                        + (f" ({e(a['unidades'])})" if a["unidades"] else "") + "</td></tr>" for a in s["alimentos"])
        P.append(f'<div class="seccion"><table><tr><th colspan="2">{e(s["seccion"])}</th></tr>{filas}</table></div><br>')
    if doc["cambios"]:
        P.append("<h2>Cambios equivalentes</h2><p>Puedes cambiar un alimento por otro de su fila, en la cantidad "
                 "indicada.</p><table><tr><th>En tu menú</th><th>Lo puedes cambiar por</th></tr>")
        for c in doc["cambios"]:
            ops = "; ".join(f"{e(o['nombre'])} {o['gramos']} g" for o in c["opciones"])
            P.append(f"<tr><td>{e(c['nombre'])} {c['gramos']} g</td><td>{ops}</td></tr>")
        P.append("</table>")
    if doc["farmacos"]:
        P.append("<h2>Tu medicación y la comida</h2><ul>")
        for f in doc["farmacos"]:
            extra = f" En tu menú: {e(', '.join(f['alimentos_del_menu']))}." if f["alimentos_del_menu"] else ""
            P.append(f"<li><b>{e(f['farmaco'])}:</b> {e(f['que_hacer'])}{extra}</li>")
        P.append("</ul>")
    P.append("<h2>Consejos</h2><ul>" + "".join(f"<li>{e(c)}</li>" for c in doc["consejos"]) + "</ul>")
    P.append(f'<p class="aviso">{e(doc["aviso"])}</p></body></html>')
    return "\n".join(P)


def exportar(menu: Menu, persona: Persona, comp: Composicion, directorio: Path, medicamentos: list[str] | None = None,
             erc_doble_coccion: bool = False, cabecera: str | None = None, prefijo: str | None = None,
             formatos: tuple[str, ...] = ("md", "html", "docx", "pdf")) -> dict[str, Any]:
    """Escribe el documento del participante en los formatos pedidos; DOCX y PDF solo si está `wordcraft-cli`."""
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    doc = documento(menu, persona, comp, medicamentos, erc_doble_coccion)
    stem = prefijo or f"plan_{persona.codigo}_{menu.objetivos.perfil.clave}"
    stem = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in stem)
    archivos, avisos = {}, []
    md = directorio / f"{stem}.md"
    if {"md", "docx", "pdf"} & set(formatos):
        md.write_text(a_markdown(doc, cabecera), encoding="utf-8")
        if "md" in formatos:
            archivos["md"] = str(md)
    if "html" in formatos:
        h = directorio / f"{stem}.html"
        h.write_text(a_html(doc, cabecera), encoding="utf-8")
        archivos["html"] = str(h)
    wc = shutil.which("wordcraft-cli")
    for fmt in ("docx", "pdf"):
        if fmt not in formatos:
            continue
        if not wc:
            avisos.append(f"Omitido .{fmt}: `wordcraft-cli` no está en PATH (opcional).")
            continue
        out = directorio / f"{stem}.{fmt}"
        proc = subprocess.run([wc, "convert", str(md), str(out)], check=False, capture_output=True, text=True,
                              timeout=60)
        if proc.returncode == 0 and out.exists():
            archivos[fmt] = str(out)
        else:
            avisos.append(f"wordcraft-cli no pudo generar .{fmt}: {(proc.stderr or proc.stdout).strip()[:200]}")
    return {"directorio": str(directorio), "archivos": archivos, "avisos": avisos}
