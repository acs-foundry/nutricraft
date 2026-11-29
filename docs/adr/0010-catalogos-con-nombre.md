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
- Lote 2 (29-11-2026): 132 alimentos sueltos habituales en España → **357**. Especificación revisada en
  `data/catalogos/lotes/lote2.csv` y `scripts/lote_catalogo.py`, que aplica las plantillas de T14, toma macros y minerales
  de FDC y **se niega a añadir un alimento con huecos** salvo que la especificación dé el valor y lo explique (rodaballo,
  espelta y pasta fresca). Fuera a propósito: bebidas, condimentos e ingredientes de receta (sal, cerveza o harina no son
  alimentos de menú para el optimizador; están en las encuestas, que buscan en toda la base FDC, y en el recetario) y los
  platos compuestos, que van al recetario (T45). Con los 9 perfiles: todos con solución; menú ERC con 76 alimentos
  distintos. CIQUAL: 304/357 (menú ERC con la capa: 81 % de alimentos con CIQUAL).
- Lote 3 (29-11-2026): 173 alimentos más → **530** (variedades, cortes, especies, preparaciones, congelados,
  aceites y repostería). Huecos de FDC: fibra 0 en un producto animal (es un hecho), grasa saturada o fibra deducidas de
  la versión cruda o asada del mismo alimento (amaranto, teff, castañas), códigos alternativos completos (yogur griego
  desnatado, pan de maíz, tortitas) y fuera los que no tienen dato honrado (yogur de soja, lentejas germinadas, soba,
  falafel). Excepciones Atwater documentadas: alga nori, espirulina y salvado de trigo (factores específicos de USDA).
  Con los 9 perfiles: todos con solución, 80-98 alimentos distintos por menú. Hallazgo: la lisina del menú ERC puede
  quedar un día ~9 % por debajo del mínimo (objetivo blando, también ocurre a veces con el catálogo base); se abre T51.
  CIQUAL: 416/530; con la capa, 79-84 % de los alimentos de los menús ERC, mediterráneo y BCAA.
