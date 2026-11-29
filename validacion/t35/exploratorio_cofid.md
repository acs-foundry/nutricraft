# T35 · Análisis exploratorio (no prefijado; no cambia la decisión)

Hecho el 29-11-2026 tras el análisis prefijado (`informe_cofid.md`), como pide el protocolo cuando ningún método cumple.

## Energía

- Energía declarada de los alimentos emparejados, sumada en los 20 registros: NutriUAX A / CoFID = **1,063**.
- Recalculada con los mismos factores en ambos lados (proteína 4, grasa 9, hidratos disponibles 4 —CoFID: 3,75 por
  expresarlos como monosacáridos— y fibra 2): A / CoFID = **1,007**.
- Interpretación: el desvío de energía viene sobre todo del **convenio de cálculo de la energía** (factores de Atwater
  específicos de USDA por alimento frente a los de CoFID), no de la composición en macronutrientes, que concuerda
  (proteína −0,2 %, grasa −1,4 %, hidratos −4,3 % en A).
- Alimentos que más aportan a la diferencia de energía:
  - A: garbanzos cocidos (164 frente a 129 kcal/100 g), pan integral (252 frente a 217), berenjena cocida, pera,
    alubias, naranja, conejo.
  - B: arroz integral y blanco cocidos de CIQUAL (187 y 155 frente a 132 y 131: menos agua absorbida), garbanzos, pasta
    integral. Por eso B queda peor que A en energía.

## Sodio (B)

- Lo que más aporta: pan integral (470 frente a 400 mg), calabacín y cebolla cocinados o crudos de CIQUAL (39 frente a
  0 y 3 mg; probable sal de cocción en las muestras francesas), garbanzos, requesón.

## Posibles acciones (requieren decisión; ninguna se aplica ahora)

1. **T52**: calcular la energía de todas las capas con un mismo convenio (por ejemplo, factores del Reglamento UE
   1169/2011 a partir de los macros) en lugar de la energía declarada por cada tabla. Cambiaría los resultados de la
   v1.0 → recongelar la regresión T19.
2. Revisar los cocinados de CIQUAL con mucha diferencia de agua (cereales y legumbres) antes de volver a plantear la
   activación de la capa.
