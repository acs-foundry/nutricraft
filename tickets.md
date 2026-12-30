# Roadmap & Tickets · NutriUAX

- [x] T01 Motor de composición con semilla y estimación de aminoácidos por patrón
- [x] T02 Importador USDA FDC SR Legacy con informe de revisión
- [x] T03 Generador MILP semanal con plantillas, raciones y objetivos blandos
- [x] T04 App Streamlit: persona, perfil, ajustes, menú, edición, nutrientes/BCAA, compra, Excel
- [x] T05 Importación completa USDA FDC SR Legacy y revisión de emparejamientos
- [x] T07 Umbrales de adherencia parametrizados en `config/adherencia.toml`
- [x] T08 Calculador de registro dietético de N días (3 días) con conversión crudo/cocinado y AA
- [x] T09 Calculador FFQ PREDIMED-Plus (9 categorías de frecuencia; ventana anual u 8 semanas)
- [x] T10 MEDAS-14, Maroni 24 h (NUU) y clasificación combinada de adherencia
- [x] T13 Base completa USDA FDC (7.793 alimentos, `base_fdc.py`, glosario ES→EN)
- [x] T14 Catálogo ampliado propuesto (`data/catalogo_propuesto.csv`)
- [x] T16 Cocinados: `data/coccion.csv`, `coccion.py` (rendimiento, retención, doble cocción ERC)
- [x] T17 Biblioteca abierta MIT de 33 recetas mediterráneas (`data/recetas_base.json`)
- [x] T18 Migración a PuLP `prob.add_variable` (0 DeprecationWarnings) y eliminación del tope `pulp<4`
- [x] T19 Red de seguridad de regresión clínica (`tests/test_regresion_uax.py`)
- [x] T20–T29 Perfiles TOML, suelos de seguridad, equivalencias, recetas, modo hogar, contrato JSON v1 y criterio final
- [x] T30–T32 Lanzador web local endurecido, hogares locales (0600) e intercambio JSON
- [x] T33 Sistema español de intercambios (`intercambios.py`), vademécum de 24 fármacos (`farmacos.py`), antropometría/5 ecuaciones/MUST/MNA-SF/PRAL/AAS (`clinica.py`)
- [x] T34 Compatibilidad completa Anything-Craft: `nutriuax-cli`, servidor MCP STDIO aislado (`mcp.py`, `sandbox.py`), puente ArtCraft Office (`office.py`) y publicación abierta v1.0.0
- [x] T35 Validación externa (ver más abajo: hecha frente a CoFID 2021; revisión dietética en T41)

## v1.1–v1.3 · Cerrar distancia con los comerciales (orientación: investigación y docencia)

Plan: `../20_work/plan_cierre_comerciales.md`. Tabla europea: CIQUAL (no se pide BEDCA por ahora); sin dietista revisora todavía.

- [x] T36 Composición por capas con procedencia por nutriente (ADR-0008): capas en `data/capas/` y `$NUTRIUAX_TABLAS`, prioridad por grupo o nutriente, hojas «Procedencia» y «Fuentes» en el Excel; regresión T19 intacta
- [x] T38 Importador CIQUAL 2025 → capa `ciqual` (ADR-0009): 64/69 alimentos emparejados (`claude-provisional`), macros en bloque, hidratos por diferencia; capa fuera de la prioridad por defecto hasta T35
- [x] T37 Catálogo activo de 69 a 530 alimentos (por lotes; revisión provisional de Claude marcada como tal hasta que haya dietista)
  - [x] Lote 1: catálogos con nombre (ADR-0010), `ampliado` con 225 alimentos (T14 revisada), elegible en CLI y MCP
  - [x] Lote 1b: emparejamiento CIQUAL de los nuevos → 200/225 alimentos con capa CIQUAL (`claude-provisional`), 25 pendientes con motivo; con el ampliado + CIQUAL, 91-94 % de los alimentos de cada menú salen de CIQUAL
  - [x] Lote 2: 132 alimentos sueltos más → **357** (`data/catalogos/lotes/lote2.csv`, `scripts/lote_catalogo.py`); 304/357 con CIQUAL; huecos de FDC rellenados solo de forma explícita y documentada
  - [x] Lote 3: 173 alimentos más → **530** (`data/catalogos/lotes/lote3.csv`); 416/530 con CIQUAL. Descartados los que no tienen dato honrado (sin código USDA completo ni hermano del que deducirlo)
  - Fuera del catálogo a propósito: bebidas, condimentos e ingredientes de receta (van a encuestas y recetario); los platos (cocido, gazpacho, tortilla de patata…) van a T45
- [x] T35 Validación en 20 registros con criterio prefijado (±5 % energía y proteína; ±10 % Na, K, P; Bland-Altman)
  - [x] Protocolo congelado (`validacion/t35/protocolo.md`), 20 registros sintéticos, cálculo de NutriUAX A (FDC) y B (CIQUAL), plantilla y análisis automático (`python -m nutriuax.validacion`)
  - [x] Enmienda 1 (sin acceso a Odimet): referencia CoFID 2021; enmienda 2 (declarada posterior): comparación sobre líneas emparejadas, cobertura media 90 % de la energía
  - [x] Resultado (resultado negativo, se conserva): ni A ni B cumplen por la energía (+6,4 % y +8,0 %); B además falla en sodio. **Decisión prefijada: no activar CIQUAL por defecto.** Exploratorio: con factores de energía comunes la diferencia de A baja a +0,7 % → T52
  - [ ] Segunda referencia española (Odimet u otra) si hay acceso
- [x] T44 Edición manual del menú con reoptimización del resto (ADR-0013): fijar, quitar, cambiar; estable (premia mantener alimentos y gramos); app, `diet.reoptimize` y `nutriuax-cli reoptimizar`
- [ ] T41 Revisión clínica de perfiles y vademécum (cuando haya dietista)
- [x] T45 Recetario de 205 recetas con editor
  - [x] Lote 1: `data/recetas_ampliadas.json` con **109** recetas (33 base + 76 españolas, cobertura 100 %) y editor `receta calcular` / `recipe.calculate` (ADR-0011)
  - [x] Lote 2: **205** recetas (96 más, cobertura 100 %) y fallos de equivalencias de la v1.0 corregidos con tests (aguacate, queso fresco, atún en lata, habas, hígado, cardo, arándanos)
- [x] T46 Documentos para el participante (ADR-0012): menú con medidas caseras, compra en crudo por secciones, cambios equivalentes (seguros en planes renales), pautas por fármaco en lenguaje llano; MD, HTML A4, DOCX/PDF
- [ ] T54 Llevar a la app (Streamlit) lo nuevo de la v1.1: elegir catálogo (base/ampliado), recetario ampliado en el modo hogar y descarga de los documentos para el participante
- [ ] T47–T48 Interfaz e instalación (solo si el uso lo pide)
- [ ] T51 Decidir si los aminoácidos esenciales (sobre todo lisina en ERC) pasan a mínimo duro o con más peso: con el catálogo ampliado el menú ERC puede quedar un día ~9 % por debajo de lisina (objetivo blando). Cambiarlo altera los menús de la v1.0 y obliga a recongelar la regresión T19 → decisión del responsable del estudio
- [ ] T52 Energía con un mismo convenio para todas las capas (p. ej. factores UE 1169/2011 desde los macros), a la vista del exploratorio de T35; cambia la v1.0 → decisión del responsable del estudio
- [ ] T53 Sal añadida en las recetas: hoy «sin aporte» (ADR-0006), así que el sodio de recetas no incluye la sal de cocinado; decidir si se cuenta (afecta a ERC y a la v1.0 del modo hogar)
- [x] T49 Cambio de nombre a **NutriCraft** en la v1.1 (paquete, CLI, MCP, servicio, menú, icono y repositorio; compatibilidad con los nombres de la v1.0, ADR-0014)
- [x] T50 Registro en la pasarela `craft` con el prefijo `nutri` (craft_gateway.py y craft_box.py de plataforma-creativa; lanzadores de ~/.local/bin con la ruta ~/Projects, visible dentro de la caja)
- [x] T55 (H-002 · Bloque C: C1–C5) Modo por lotes de encuestas (`src/nutricraft/lotes.py`, CLI `nutricraft-cli lote encuesta|adherencia --entrada f.xlsx|csv --salida dir/`, comando/MCP `survey.batch` / `nutricraft_survey_batch`): procesa Excel (.xlsx) o CSV/TSV de N participantes (`diary`, `ffq`, `medas14`, `adherence`) reutilizando `encuestas.py`, preservando `unit_id` literal sin inventar IDs y emitiendo paquete reproducible (`ingesta_por_unidad.csv`, `diccionario.csv`, `manifest.json` con SHA-256 y `filas_rechazadas`, y `roles.yaml` para `oa import --formato mixed --roles`). Incluye ejemplo sintético `examples/lote_sintetico.xlsx` (20 participantes × 2 momentos) y salidas esperadas en `examples/salida_esperada/`. Criterio de aceptación: paridad numérica exacta contra la CLI individual (`encuesta` / `adherencia`) en los 20 participantes × 2 momentos, bloqueo de duplicados con número de fila, registro de filas inválidas en `manifest.json`, importación verificada en `oa import ... --roles` + `oa validate`, y regresión v1.0 + batería completa en verde.
- [x] T56 (H-001) Instaladores de escritorio para Windows (`.exe`, Inno Setup por usuario) y macOS (`.dmg` arm64/x86_64): lanzador congelable en proceso (`src/nutricraft/lanzador_app.py` + `src/nutricraft/rutas.py`, sin tocar `lanzador.py` de systemd), especificación PyInstaller onedir (`packaging/nutricraft.spec`), instaladores (`packaging/nutricraft.iss`, `packaging/crear_dmg.sh`), CI con pruebas del paquete y release borrador (`.github/workflows/instaladores.yml`), y guía en español (`docs/instalar.md`). Criterio de aceptación: tests unitarios de `lanzador_app` y regresión clínica v1.0 en verde; CI lista para `workflow_dispatch` y etiquetas `v*` (prueba final en Windows/Mac por el responsable tras revisión).

