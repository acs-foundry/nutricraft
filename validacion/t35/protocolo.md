# T35 · Protocolo de validación de NutriUAX frente a Odimet

Congelado el 29-11-2026, antes de introducir ningún dato en Odimet. Cambiar el criterio o la regla de decisión después
de ver resultados invalida la comparación: si hiciera falta, se documenta como enmienda fechada y se informa de ambos.

## Pregunta

¿Calcula NutriUAX la energía y los nutrientes de un registro dietético de forma concordante con una herramienta
española de referencia (Odimet)? ¿Mejora la concordancia la capa europea CIQUAL frente a la composición de la v1.0?

## Registros

- 20 menús de un día, sintéticos (sin datos de personas), generados por NutriUAX con el catálogo `base` (alimentos
  comunes en España): 5 perfiles × 4 semillas (`uax_mediterranea`, `uax_hiperproteica`, `erc_nd`, `control`,
  `mantenimiento`). Reproducibles con `python -m nutriuax.validacion generar --dir validacion/t35`.
- `registros.csv`: una línea por alimento con su nombre, estado (crudo, cocinado o tal cual) y gramos tal como se comen.
  343 líneas, 58 alimentos distintos.

## Métodos comparados

- **Referencia**: Odimet. Anotar en el informe la versión y la tabla de composición que muestre la aplicación.
- **A_fdc**: NutriUAX con la composición de la v1.0 (USDA FDC).
- **B_ciqual**: NutriUAX con la capa CIQUAL 2025 para macros y minerales (aminoácidos de FDC).

## Variables

Energía (kcal), proteína, grasa, hidratos **disponibles** (NutriUAX guarda hidratos por diferencia, que incluyen la
fibra; se compara `hc − fibra`), fibra, sodio, potasio, fósforo y calcio, por registro.

## Cómo introducir los registros en Odimet (responsable del estudio)

1. Para cada registro (R01…R20), crear un día en Odimet con sus alimentos y gramos de `registros.csv`.
2. Elegir en Odimet el alimento que mejor corresponda al nombre **y al estado** (cocinado frente a crudo). Si no existe,
   el más parecido, y anotarlo en la columna `nota` de un `odimet_sustituciones.csv` (registro, linea, alimento elegido).
3. Copiar los totales del día en `odimet_resultados.csv` (una fila por registro, todas las columnas).
4. Ejecutar `python -m nutriuax.validacion analizar --dir validacion/t35`, que escribe `informe.md`.

## Análisis prefijado

- Diferencia relativa por registro: (NutriUAX − Odimet) / Odimet.
- Bland-Altman: sesgo medio relativo y límites de acuerdo al 95 % (sesgo ± 1,96 DE), para A y para B.
- **Criterio de concordancia**: |sesgo medio| ≤ 5 % en energía y proteína, y ≤ 10 % en sodio, potasio y fósforo.
  Grasa, hidratos, fibra y calcio se informan sin criterio.
- Solo entran los registros con todas las variables de Odimet.

## Regla de decisión prefijada

- **Activar CIQUAL por defecto** si B cumple el criterio en las 5 variables **y** tiene menos sesgo absoluto que A en al
  menos 3 de ellas.
- Si B no cumple y A sí: se mantiene la composición de la v1.0 y se estudia qué alimentos explican la diferencia.
- Si ninguno cumple: se informa como resultado negativo (no se borra) y se revisan los emparejamientos de los alimentos
  que más contribuyen a la diferencia antes de cualquier cambio.
- La activación del catálogo `ampliado` por defecto se decide aparte, tras la revisión por una dietista (T41).

## Limitaciones conocidas

- Los registros son sintéticos y salen del propio optimizador: validan el cálculo de composición, no la
  representatividad de una dieta real.
- Las diferencias pueden venir de la tabla (alimento distinto o variedad distinta) o del estado (crudo frente a
  cocinado); las sustituciones anotadas permiten separarlas.
- Odimet y CIQUAL pueden compartir fuentes; una buena concordancia de B no demuestra exactitud absoluta.

## Enmienda 1 (29-11-2026), antes de ver ningún dato de referencia

El responsable del estudio no tiene acceso a Odimet. Por su decisión, la referencia pasa a ser **CoFID 2021** (McCance and Widdowson's
The Composition of Foods Integrated Dataset, Reino Unido; Open Government Licence), independiente de USDA FDC y de
CIQUAL. Esta enmienda se registra en git antes de descargar CoFID.

- **Qué mide ahora**: la concordancia entre tablas de composición (NutriUAX A y B frente a una tabla europea analítica
  independiente), no la concordancia con una herramienta española. Se informa así en cualquier comunicación.
- **Emparejamiento**: cada uno de los 58 alimentos de los registros se empareja a mano con el alimento de CoFID que
  coincida en alimento y estado (crudo, cocinado, tal cual), en `cofid_emparejamiento.csv` con una nota cuando el
  equivalente sea aproximado. Un alimento sin equivalente honesto queda `pendiente` y los registros que lo contienen
  salen del análisis de las variables afectadas.
- **Valores de CoFID**: «Tr» (trazas) = 0; «N» (no determinado) = sin dato. Hidratos: los disponibles de CoFID (como
  monosacáridos); fibra: AOAC.
- **Registros incluidos**: por variable, los registros con todos sus alimentos emparejados y con valor de CoFID para esa
  variable (en lugar de exigir todas las variables a la vez, porque CoFID no siempre determina todos los minerales).
  Se informa el número de registros de cada variable.
- **Criterio y regla de decisión**: sin cambios.
- Odimet, u otra herramienta española, queda como segunda referencia si en el futuro hay acceso (`odimet_resultados.csv`).

## Enmienda 2 (29-11-2026), posterior a ver un resultado: se declara como tal

Con la regla de la enmienda 1 (excluir el registro entero si un alimento no tiene equivalente) solo quedó **1 de los
20 registros**: 8 de los 58 alimentos no tienen equivalente honesto en CoFID y aparecen en 19 registros. Ese análisis
(n = 1, en `informe_cofid_enmienda1.md`) no es informativo y se conserva tal cual.

- **Cambio**: la comparación se hace sobre las **líneas emparejadas** de cada registro. Para cada registro y variable,
  NutriUAX (A y B) y CoFID se calculan sobre exactamente los mismos alimentos: los emparejados y con valor de CoFID para
  esa variable. Se informa la cobertura (porcentaje de la energía de NutriUAX A del registro que entra en la
  comparación).
- **Sin cambios**: variables, criterio, regla de decisión y emparejamiento (fijado antes de ver ningún resultado).
- **Riesgo declarado**: la enmienda se decidió tras ver el resultado de un registro (sodio +31 % en A y +40 % en B,
  energía +7 % y +9 %). Cualquier comunicación debe mencionar ambas enmiendas.
