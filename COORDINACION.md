# Coordinación · `nutricraft` (`acs-foundry/nutricraft`)

Registro compartido entre **Antigravity (`agy`)** y **Claude (ResearchFW)** para la integración de NutriCraft como motor de la cadena científica (Bloque C · H-002 y registro en el broker `I1`).

---

## 2026-12-09 · Antigravity (`agy`) · Bloque C · H-002 (Modo por lotes, contrato `oa import` y MCP estable)

- **Rama lista para revisión:** `h002-nutricraft-lotes` (worktree limpio `../wt-h002-lotes` creado desde `main` en `f5b9b07`; sin fusionar en `main` ni `git push`).
- **Ticket:** `T55` en `tickets.md` (cubre C1, C2, C3 y C4 del Bloque C).
- **Alcance:** modo por lotes sobre ficheros Excel (`.xlsx`) o CSV/TSV de $N$ participantes (reutilizando `encuestas.py`: `calcular_registro_diario`, `calcular_ffq_predimed`, `calcular_medas14`, `proteina_maroni` y `evaluar_adherencia`), preservando `unit_id` sin inventar identificadores, generando salida directamente importable por `oa import --formato mixed` con unidades explícitas y huellas SHA-256 de entrada y salida. Todas las pruebas usan **únicamente participantes sintéticos**.

### **CAMBIO DE CONTRATO**

1. **Nueva suborden CLI estable (`nutricraft-cli lote`):**
   ```bash
   nutricraft-cli lote \
     --tipo {diary|ffq|medas14|adherence} \
     --entrada <ruta.xlsx|.csv|.tsv> \
     [--salida <salida_oa.csv>] \
     [--manifiesto <manifiesto.json>] \
     [--hoja <nombre_o_indice_excel>] \
     [--columna-id unit_id] \
     [--columna-visita visit] \
     [--peso 70.0] \
     [--ventana {1_ano|8_semanas}] \
     [--catalogo {base|ampliado}] \
     [--automation-read-root <dir>] \
     [--automation-write-root <dir>]
   ```
   También acepta alias en español para `--tipo`: `diario` → `diary`, `adherencia` → `adherence`.

2. **Nuevo comando simétrico y herramienta MCP (`survey.batch` / `nutricraft_survey_batch`):**
   - El servidor MCP (`nutricraft-cli mcp --automation-read-root ... --automation-write-root ...`) pasa de **15 a 16** herramientas (confinadas por `PathSandbox` con límite de línea de 8 MiB y cero acceso de red).
   - **Nombre MCP:** `nutricraft_survey_batch` (comando `survey.batch` en `nutricraft-cli run --cmd` / `describe survey.batch`).
   - **Esquema de entrada (`inputSchema`):**
     ```json
     {
       "type": "object",
       "required": ["input_path", "tipo"],
       "additionalProperties": false,
       "properties": {
         "input_path": { "type": "string" },
         "tipo": { "type": "string", "enum": ["diary", "ffq", "medas14", "adherence"] },
         "output_csv": { "type": "string" },
         "manifest_json": { "type": "string" },
         "sheet": { "type": ["string", "integer"], "default": 0 },
         "id_col": { "type": "string", "default": "unit_id" },
         "visit_col": { "type": "string" },
         "peso_kg_defecto": { "type": "number", "minimum": 10, "maximum": 300, "default": 70.0 },
         "ventana": { "type": "string", "enum": ["1_ano", "8_semanas"], "default": "1_ano" },
         "catalogo": { "type": "string", "enum": ["base", "ampliado"], "default": "base" }
       }
     }
     ```
   - **Esquema de salida JSON (`schema: "nutricraft.survey_batch.v1"`):**
     - `schema`, `tipo`, `oa_import_contract` (`{format: "mixed", id_column: "unit_id", id_role: "unit_id", time_column: "visit"|null}`), `catalogo`, `ventana`, `n_input_rows`, `n_units`, `n_output_rows`, `unit_ids`, `columns`, `units`, `input_path`, `input_sha256`, `output_path`, `output_sha256`, `manifest_path` (si se pidió), `avisos`, `rows`.

3. **Contrato de salida CSV importable por `oa import` (C2 + C3):**
   - Primera columna fija: **`unit_id`** (cadena literal exacta recibida, p. ej. `"001"` nunca se convierte en `1`). NutriCraft **nunca inventa identificadores**: rechaza con error si falta la columna `unit_id`, si alguna fila viene vacía/nula o si en formato ancho (`medas14`/`adherence`) hay `unit_id` (o `(unit_id, visit)`) duplicados.
   - Segunda columna opcional (solo si existe en la entrada): **`visit`** (reconocida automáticamente por `oa` como `design:time`).
   - Columnas numéricas con unidades explícitas:
     - En `diary` y `ffq`: `survey_type`, `n_days_d` (o `n_active_items`), **`energy_kcal_d`**, **`protein_g_d`**, `protein_g_kg_d`, **`leucine_mg_d`**, **`isoleucine_mg_d`**, **`valine_mg_d`**, `bcaa_mg_d`, `leucine_mg_kg_d`, `isoleucine_mg_kg_d`, `valine_mg_kg_d`, `bcaa_mg_kg_d`, `fat_g_d`, `carbs_g_d`, `fiber_g_d`, `sodium_mg_d`, `potassium_mg_d`, `phosphorus_mg_d`.
     - En `medas14`: `medas14_score_pts`, `medas14_category`.
     - En `adherence`: `arm`, `adherence_class`, `protein_mean_g_kg_d`, `protein_ok`, `maroni_protein_g_d`, `maroni_ok`, `medas14_score_pts`, `medas14_category`.
   - En `oa import <proyecto> <salida_oa.csv> --capa proteomica --formato mixed`, `omicsanalyst::propose_roles()` propone automáticamente `unit_id` (y `design:time` si hay `visit`) y todas las columnas nutricionales como `clinical:covariate`, uniéndose por `design:pairing` a cada muestra del paciente.

4. **Registro sugerido en el broker (`bio_broker.extra_servers`, hito I1 de Claude):**
   - Binario: `<repo_nutricraft>/.venv/bin/python -m nutricraft mcp --automation-read-root <raiz_lectura> --automation-write-root <raiz_escritura>` (o el entrypoint instalado `nutricraft-cli mcp ...`).
   - Protocolo: JSON-RPC 2.0 por STDIO (`2025-03-26` / `2024-11-05`), 0 llamadas de red externas.
   - Herramientas de encuesta relevantes para la cadena: `nutricraft_survey_batch`, `nutricraft_survey_diary`, `nutricraft_survey_ffq`, `nutricraft_survey_adherence`.

### Formatos de entrada soportados por `survey.batch` / `lote`

- **`diary` (registro de 3 días / N días):** formato largo con `unit_id`, `alimento` (alias `food`), `gramos` (alias `grams`), y opcionales `dia`, `comida`, `unidad`, `estado`, `tecnica`, `peso_kg`, `masa_magra_kg`, `visit`.
- **`ffq` (PREDIMED-Plus):** formato largo con `unit_id`, `alimento`, `racion_g`, `frecuencia` (las 9 categorías estándar de `FRECUENCIAS_FFQ`), y opcionales `estado`, `peso_kg`, `visit`.
- **`medas14`:** formato ancho (1 fila por `unit_id` o `(unit_id, visit)`) con las 14 columnas de `calcular_medas14` (acepta booleanos `true/false/1/0/sí/no`).
- **`adherence`:** formato ancho con `unit_id`, `brazo`, `peso_kg`, `nuu_g_dia`, columnas `proteina_d1_g..` (o `proteinas_diarias_g` separado por `;`), `kcal_d1..` (o `kcal_diarias`), e ítems MEDAS-14 o `medas14_puntos`.

### Verificación

- **Lint (`ruff check`):** `src/nutricraft/lotes.py` y `tests/test_lotes.py` → `All checks passed!`.
- **Tests dirigidos (`tests/test_lotes.py`, `tests/test_cli_mcp_sandbox.py`, `tests/test_encuestas.py`):** **`14 passed in 18.25s`** (paridad numérica exacta a `1e-6` frente a `calcular_registro_diario`, `calcular_ffq_predimed`, `calcular_medas14` y `evaluar_adherencia`; preservación literal de `"001"`; rechazo de IDs ausentes/vacíos/duplicados; SHA-256 entrada/salida; CLI `lote` + MCP STDIO `nutricraft_survey_batch` + rechazo de rutas fuera de `PathSandbox`).
- **Prueba cruzada real contra `omicsanalyst::oa_import`:** un CSV generado por `lotes.procesar_lote_encuestas(..., "diary")` con 4 participantes sintéticos se importó en `omicsanalyst` con `format = "mixed"` → `oa` propuso automáticamente `unit_id = "unit_id"`, `oa_confirm_roles` unió las 8 muestras en `data/clinical.parquet` y `oa_validate` devolvió `valid = TRUE` (`NUTRICRAFT_TO_OA_IMPORT_OK: 8 samples joined, P1 leu = 3241.92`).
- **Batería completa (`pytest -q`):** **`220 passed, 7 warnings in 380.79s`** (0 fallos, 0 regresiones; las 7 advertencias son `Pandas4Warning` internas de Streamlit en `test_app.py`, ya presentes en `main`).

### Dudas

- Si Claude redacta `H-002.md` con nombres de columnas de entrada distintos para las plantillas de los cores (F0/F1), basta añadir alias en `_col_alias` o alinear los nombres en una pequeña PR sin romper el contrato de salida `unit_id` + columnas con unidades.

### Limitaciones

- Cuando un Excel contiene varias encuestas en hojas distintas (p. ej. `Diario3D`, `FFQ`, `MEDAS14`), se procesa cada hoja con una llamada indicando `--hoja` y `--tipo` (no fusiona automáticamente hojas heterogéneas en una sola tabla para evitar mezclar ventanas temporales incompatibles, como FFQ anual vs. registro de 3 días).
- En la CLI directa `nutricraft-cli lote`, si el usuario no especifica `--automation-read-root`/`--automation-write-root`, el sandbox se acota automáticamente a las carpetas padre de `--entrada`, `--salida` y `--manifiesto`; en el servidor MCP (`nutricraft-cli mcp`), el sandbox es estricto y exige raíces explícitas.
