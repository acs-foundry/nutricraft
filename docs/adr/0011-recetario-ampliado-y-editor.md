# 0011 · Recetario ampliado y editor de recetas

- Fecha: 2026-11-29 · Estado: aceptada
- Contexto: 33 recetas son pocas para planificar semanas variadas, y en investigación y docencia hace falta poder
  calcular recetas propias sin tocar el código.
- Decisión:
  1. `data/recetas_base.json` (33 recetas de la v1.0) no cambia. `data/recetas_ampliadas.json` lo contiene sin cambios
     (lo comprueba un test) y añade recetas españolas propias (MIT), por ración de adulto y en crudo, generadas desde
     `scripts/recetas_lote1.py` con `revision = claude-provisional` hasta que las vea una dietista. Se elige con el
     `--recetas` que ya existía.
  2. Ingredientes nuevos: filas nuevas en `data/alimentos_canonicos.csv` (con NDB en crudo) y
     `data/equivalencias_ingredientes.csv`, siguiendo ADR-0006; nunca búsqueda libre al calcular.
  3. **Editor**: comando `recipe.calculate` (MCP) y `nutriuax-cli receta calcular archivo.json [--estricto]`: nutrientes
     por ración, cobertura, alérgenos UE-14 y la lista de ingredientes sin equivalencia o sin gramos por unidad, para
     corregir la receta o pedir una equivalencia nueva.
  4. Controles: cobertura ≥ 95 %, campos válidos, energía por ración dentro de un rango por rol y alérgenos deducidos.
- Lote 1 (29-11-2026): 76 recetas → **109** (legumbres, arroces y pastas, pescados y mariscos, carnes y aves, huevos,
  verduras, sopas y cremas, desayunos y postres). Cobertura del 100 %. Un menú de hogar con el recetario ampliado
  usa recetas nuevas y respeta las alergias.
- Limitación heredada: la sal añadida se trata como «sin aporte» (ADR-0006), así que el sodio de las recetas no
  incluye la sal de cocinado. Importa en ERC; se deja anotado (T53).
- Lote 2 (29-11-2026): 96 recetas más → **205** (`scripts/recetas_lote2.py` reconstruye base + lote 1 + lote 2).
  Cobertura del 100 %. La revisión manual de los pares ingrediente → alimento destapó **fallos de la tabla de
  equivalencias de la v1.0**, corregidos con tests: `agua.*` cazaba «aguacate» (0 kcal); el normalizador quitaba
  «fresco» de «queso fresco» (se calculaba como semicurado); «atún en lata» caía en atún fresco; habas secas, hígado de
  ternera, cardo y arándanos tenían equivalentes demasiado gruesos. Efecto en la v1.0: cambia una receta base, la
  tortilla de calabacín con queso fresco (510 → 447 kcal); la regresión clínica T19 no usa recetas y no cambia.
