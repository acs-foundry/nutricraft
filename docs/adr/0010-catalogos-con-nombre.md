# 0010 · Catálogos con nombre: base (v1.0) y ampliado

- Fecha: 2026-11-29 · Estado: aceptada
- Contexto: el optimizador trabajaba con 69 alimentos. Ampliar el catálogo cambia los menús, y la regresión clínica
  T19 fija los de la v1.0 bit a bit.
- Decisión:
  1. `data/alimentos.csv` es el catálogo **base** (v1.0) y no cambia. Cada catálogo más va en
     `data/catalogos/<nombre>.csv`; `composicion.cargar(catalogo=...)`, `nutriuax-cli dieta --catalogo` y el
     parámetro `catalogo` de `diet.generate` y `report.export` lo eligen. Por defecto, `base`.
  2. El catálogo **ampliado** contiene al base sin cambios (lo comprueba un test) y añade alimentos con su NDB.
  3. La composición USDA de los alimentos nuevos se **añade** a `data/composicion_fdc.csv` desde la base completa
     (`scripts/ampliar_catalogo.py`), que reproduce exactamente los valores de los 69 originales; las filas
     existentes no se tocan.
  4. Cada fila nueva lleva `revision` (`claude-provisional` hasta que la vea una dietista) y `nota_revision` cuando el
     equivalente USDA es aproximado o el nombre se ha ajustado a lo que de verdad es el dato.
  5. Los datos oficiales que no cuadran con Atwater se documentan como excepción en el test, no se corrigen.
- Lote 1 (29-11-2026): la propuesta de T14 revisada, **225 alimentos** (156 nuevos). Correcciones de la revisión:
  fuera el «bacalao desalado» (el código era bacalao seco y salado, 7.027 mg de Na), soja texturizada pasada a harina
  de soja desgrasada (el concentrado tenía 900 mg de Na), lenteja roja nombrada «peso en crudo» y nombres ajustados
  a la preparación real. Con los 9 perfiles y 7 días: todos con solución; la variedad sube un 60-90 %
  (menú ERC: de 28 a 54 alimentos distintos); 1-2 desviaciones de ≤ 0,7 puntos en el % de hidratos de algún día,
  por el redondeo de raciones a 5 g (objetivo blando).
- Consecuencias: el ampliado no es el catálogo por defecto hasta T35. Los alimentos nuevos aún no tienen
  emparejamiento CIQUAL revisado (propuestas en `data/ciqual_revision.csv`).
