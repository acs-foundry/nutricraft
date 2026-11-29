# 0009 · CIQUAL 2025 como capa europea de composición

- Fecha: 2026-11-29 · Estado: aceptada (la capa existe; activarla por defecto espera a T35)
- Contexto: el objetivo es investigación y docencia, y hace falta una tabla europea que se pueda redistribuir.
  BEDCA exige autorización de AESAN. CIQUAL 2025 (ANSES, 3.484 alimentos, doi:10.57745/RDMHWY) se publica con
  licencia Etalab 2.0 (Licence Ouverte), que permite redistribuirla citando la fuente. No trae aminoácidos.
- Decisión:
  1. `nutriuax.importar_ciqual` lee los XML oficiales (`alim_*.xml`, `compo_*.xml`), que no se guardan en el
     repositorio: van en la carpeta de fuentes del proyecto, con su SHA-256 anotado en `data/capas/ciqual.toml`.
  2. Conversión al catálogo: energía del Reglamento UE 1169/2011; **hidratos por diferencia** (disponibles + fibra)
     para coincidir con la definición de FDC (código 205); «traces» = 0; «< x» = x/2; «-» = sin dato.
  3. **Macros en bloque**: si a un alimento le falta energía, proteína, grasa o hidratos, la capa no aporta ningún
     macro de ese alimento, para no mezclar kcal de una tabla con macros de otra. Los minerales van uno a uno.
  4. **Nada entra sin revisión**: `proponer` sugiere candidatos con una puntuación; el emparejamiento se fija a mano en
     `data/ciqual_emparejamiento.csv` (id, alim_code, revision, nota), y solo las filas `dietista` o
     `claude-provisional` llegan a la capa. Sin equivalente honesto, la fila queda `pendiente` y el alimento usa FDC.
  5. La capa se publica en `data/capas/ciqual.csv` pero **no está en la prioridad por defecto**: los resultados de la
     v1.0 no cambian hasta que T35 (validación frente a Odimet) diga si conviene activarla.
- Estado del emparejamiento (29-11-2026): 64 de 69 alimentos, todos `claude-provisional` (no hay dietista todavía).
  Pendientes: queso fresco, queso curado, requesón, yogur griego colado y proteína de suero.
- Diferencias observadas con FDC: las legumbres y verduras cocidas de CIQUAL dan bastante menos potasio, y los
  cereales cocidos, más energía y sodio (otra cantidad de agua de cocción y sal). En un menú ERC de 7 días con la
  capa activa: 100 % de alimentos con valores CIQUAL, energía y potasio casi iguales y sodio un 30 % mayor.
- Consecuencias: el criterio de la fase 1 se cumple. Antes de activar la capa por defecto: T35 y la revisión por una
  dietista de las filas `claude-provisional`.
- Actualización (29-11-2026, T37 lote 1b): emparejamiento ampliado al catálogo `ampliado`: **200 de 225** alimentos,
  25 pendientes con su motivo (preparación distinta, solo en crudo, valor dudoso o sin equivalente). `proponer` usa
  ahora la descripción USDA del NDB como texto de búsqueda. Con el ampliado y la capa activa, el 91-94 % de los
  alimentos de los menús ERC, mediterráneo y BCAA de 7 días toma valores de CIQUAL.
- Actualización (29-11-2026, T35): frente a CoFID 2021 (enmiendas 1 y 2 del protocolo), ni la composición de la v1.0
  (A) ni la capa CIQUAL (B) cumplen el criterio de energía (+6,4 % y +8,0 %), y B además falla en sodio (+10,8 %).
  **Decisión prefijada: la capa CIQUAL sigue fuera de la prioridad por defecto.** El exploratorio atribuye el desvío de
  energía al convenio de cálculo (con factores comunes: +0,7 % en A) y el peor resultado de B a los cereales cocidos de
  CIQUAL, que absorben menos agua (T52).
