# Coordinación · `nutricraft` (`acs-foundry/nutricraft`)

Registro compartido entre **Antigravity (`agy`)** y **Claude (ResearchFW)** para la integración de NutriCraft como motor de la cadena científica (Bloque C · `H-002` y registro en el broker `I1`).

---

## 2026-12-10 · Antigravity (`agy`) · Bloque C · H-002 (alineación completa C1–C5 con `H-002.md`)

- **Rama lista para revisión:** `h002-nutricraft-lotes` (worktree limpio `../wt-h002-lotes` creado desde `main` en `f5b9b07`; sin fusionar en `main` ni `git push`).
- **Ticket:** `T55` en `tickets.md` (cubre C1, C2, C3, C4 y C5 de `H-002.md`).
- **Regla de regresión v1.0:** no se ha modificado ningún cálculo clínico v1.0 (`encuestas.py`, `generador.py`, `composicion.py`, `objetivos.py` intactos; `tests/test_regresion_uax.py` en verde; T51–T53 intactos). Todas las pruebas y ejemplos usan **únicamente participantes sintéticos inventados** (`syn-U001`..`syn-U020`, cero datos reales).

### **CAMBIO DE CONTRATO**

1. **Suborden CLI estable (`nutricraft-cli lote encuesta|adherencia`):**
   ```bash
   # Encuestas dietéticas (autodetecta diario de N días o FFQ PREDIMED-Plus)
   nutricraft-cli lote encuesta \
     --entrada examples/lote_sintetico.xlsx \
     --hoja diario \
     --salida salida_diario/ \
     [--tipo {auto|diary|ffq}] \
     [--columna-id unit_id] \
     [--columna-momento momento] \
     [--peso 70.0] \
     [--ventana {1_ano|8_semanas}] \
     [--catalogo {base|ampliado}] \
     [--estricto] \
     [--automation-read-root <dir>] \
     [--automation-write-root <dir>]

   # Adherencia (MEDAS-14, Maroni NUU 24 h y clasificación combinada; autoselecciona hoja `adherencia` si se omite --hoja)
   nutricraft-cli lote adherencia \
     --entrada examples/lote_sintetico.xlsx \
     --salida salida_adherencia/ \
     [--hoja adherencia] \
     [--estricto]
   ```
   - Cuando `--salida` es un directorio (no termina en `.csv`), emite el paquete C2 completo de 4 ficheros: `ingesta_por_unidad.csv`, `diccionario.csv`, `manifest.json` y `roles.yaml`.
   - Se mantiene retrocompatibilidad con `nutricraft-cli lote --tipo {diary|ffq|medas14|adherence} --entrada f.csv --salida out.csv --manifiesto man.json`.
   - Reutiliza directamente `encuestas.calcular_registro_diario`, `encuestas.calcular_ffq_predimed`, `encuestas.calcular_medas14`, `encuestas.proteina_maroni` y `encuestas.evaluar_adherencia` (sin duplicar cálculo).

2. **Paquete de salida C2 y contrato de columnas (`ingesta_por_unidad.csv`, `diccionario.csv`, `manifest.json`, `roles.yaml`):**
   - **`ingesta_por_unidad.csv`:**
     - Primera columna fija: **`unit_id`** (cadena literal exacta recibida, p. ej. `"001"` nunca se convierte en `1`). NutriCraft nunca inventa ni transforma identificadores.
     - Segunda columna opcional (solo si existe columna temporal en entrada): **`momento`**.
     - Columnas de `diary` / `ffq` (todas con unidad en el nombre): `tipo_encuesta`, `dias_n` (o `items_activos_n`), **`energia_kcal`**, **`proteina_g`**, **`proteina_g_kg`** *(solo si hay peso)*, **`leu_mg`**, **`ile_mg`**, **`val_mg`**, **`bcaa_total_mg`**, `leu_mg_kg`, `ile_mg_kg`, `val_mg_kg`, `bcaa_total_mg_kg` *(solo si hay peso)*, `grasa_g`, `hc_g`, `fibra_g`, `sodio_mg`, `potasio_mg`, `fosforo_mg`.
     - Columnas de `adherence`: `brazo`, `adherencia_clase`, `proteina_media_g_kg`, `proteina_ok`, `maroni_proteina_g`, `maroni_ok`, **`medas14`**, `medas14_categoria`.
     - Columnas de `medas14`: **`medas14`**, `medas14_categoria`.
   - **`diccionario.csv`:** cabecera exacta `variable,tipo,unidad,descripcion` cubriendo todas las columnas emitidas.
   - **`manifest.json`:** incluye `schema` (`nutricraft.survey_batch.v1`), `nutricraft_version`, `tipo`, `estado` (`ok` | `parcial_con_rechazos` | `sin_filas_validas`), `catalogo`, `capa_composicion`, `citas_composicion`, `entrada` (`file`, `path`, `sha256`, `hoja`, `columna_id`, `columna_momento`, `n_filas`), `salidas` (SHA-256 de `ingesta_por_unidad.csv`, `diccionario.csv` y `roles.yaml`), `oa_import_contract`, `filas_rechazadas` (lista de `{fila, unit_id, momento?, campo, valor, motivo}`), `errores` y `avisos`.
   - **`roles.yaml`:** listo para `oa import ... --roles roles.yaml`:
     - `unit_id: unit_id`
     - `momento: design:time` (cuando existe `momento`)
     - Resto de columnas: `clinical:covariate` *(nota: `omicsanalyst::valid_role()` en `engine/R/roles.R` exige el nombre canónico en inglés `clinical:covariate` y `design:time`, no `clinical:covariable`)*.

3. **Reglas de integridad C3 (duplicados y campos inválidos):**
   - Falta `unit_id` o valores nulos/vacíos → error inmediato citando las filas exactas (1-based).
   - `unit_id` repetido en el mismo `momento` (en tablas anchas `adherence`/`medas14`, o mismo alimento repetido para el mismo `(unit_id, momento)` en `ffq`) → **bloquea el lote** (exit code `2`) citando las filas exactas (`filas [2, 3]`).
   - Participante con campo inválido (p. ej. frecuencia FFQ desconocida, gramos/ración ≤ 0 o no numéricos, peso fuera de `[10, 300]` kg, brazo desconocido, booleano MEDAS-14 inválido, ningún alimento resoluble) → emite error claro por `stderr` y en `errores`, y registra la fila rechazada con motivo en `manifest.json["filas_rechazadas"]`. Con `--estricto` (o si no queda ninguna fila válida), escribe `manifest.json` y sale con código `2`.

4. **Orden exacta verificada para `oa import ... --roles` (Criterio 3 de `H-002.md`):**
   ```bash
   # Sobre un proyecto oa con bloque ómico/diseño que contenga unit_id (design:pairing) y momento (design:time):
   oa import <proyecto> examples/salida_esperada/diario/ingesta_por_unidad.csv \
     --capa clinica \
     --formato mixed \
     --roles examples/salida_esperada/diario/roles.yaml
   oa validate <proyecto>
   ```
   (Idéntico para `examples/salida_esperada/ffq/` y `examples/salida_esperada/adherencia/`.)

5. **Herramienta MCP estable (`survey.batch` / `nutricraft_survey_batch`) para alta en el broker (`I1`):**
   - El servidor MCP (`nutricraft-cli mcp --automation-read-root ... --automation-write-root ...`) expone **16 herramientas** por JSON-RPC 2.0 STDIO (`2025-03-26` / `2024-11-05`), confinadas por `PathSandbox` (límite de línea 8 MiB, cero llamadas de red).
   - **Nombre MCP:** `nutricraft_survey_batch` (comando `survey.batch` en `nutricraft-cli describe survey.batch` / `run --cmd`).
   - **Esquema de entrada (`inputSchema`):**
     ```json
     {
       "type": "object",
       "required": ["input_path"],
       "additionalProperties": false,
       "properties": {
         "input_path": { "type": "string" },
         "tipo": {
           "type": "string",
           "enum": ["auto", "encuesta", "adherencia_auto", "diary", "ffq", "medas14", "adherence"],
           "default": "auto"
         },
         "output_dir": { "type": "string" },
         "output_csv": { "type": "string" },
         "manifest_json": { "type": "string" },
         "sheet": { "type": ["string", "integer"] },
         "id_col": { "type": "string", "default": "unit_id" },
         "momento_col": { "type": "string" },
         "visit_col": { "type": "string" },
         "peso_kg_defecto": { "type": "number", "minimum": 10, "maximum": 300 },
         "ventana": { "type": "string", "enum": ["1_ano", "8_semanas"], "default": "1_ano" },
         "catalogo": { "type": "string", "enum": ["base", "ampliado"], "default": "base" },
         "estricto": { "type": "boolean", "default": false }
       }
     }
     ```
   - **Registro sugerido en `bio_broker.extra_servers` (I1):**
     - Binario: `<repo_nutricraft>/.venv/bin/python -m nutricraft mcp --automation-read-root <raiz_lectura> --automation-write-root <raiz_escritura>` (o `nutricraft-cli mcp ...`).
     - Herramientas clave de encuestas: `nutricraft_survey_batch`, `nutricraft_survey_diary`, `nutricraft_survey_ffq`, `nutricraft_survey_adherence`.

6. **Ejemplo sintético C5:**
   - `examples/lote_sintetico.xlsx`: 20 participantes inventados (`syn-U001`..`syn-U020`) × 2 momentos (`T0`, `T1`), hojas `diario` (1.400 filas), `ffq` (480 filas, 9 categorías PREDIMED-Plus) y `adherencia` (40 filas con MEDAS-14, proteínas 3 d y NUU 24 h). Generado de forma determinista por `scripts/generar_ejemplo_lote.py`.
   - `examples/salida_esperada/{diario,ffq,adherencia}/`: cada carpeta contiene `ingesta_por_unidad.csv`, `diccionario.csv`, `manifest.json` (con rutas relativas portables) y `roles.yaml`.

### Verificación

- **Lint (`ruff check --select E,F,W --ignore E501`):**
  ```text
  src/nutricraft/{lotes,cli,commands}.py tests/test_lotes.py scripts/generar_ejemplo_lote.py -> All checks passed!
  ```
- **Tests dirigidos H-002 + regresión clínica v1.0 (`pytest -q tests/test_lotes.py tests/test_cli_mcp_sandbox.py tests/test_encuestas.py tests/test_regresion_uax.py`):**
  ```text
  .................                                                        [100%]
  17 passed in 33.71s
  ```
  Incluye paridad numérica exacta (`1e-6`) entre `nutricraft-cli lote encuesta|adherencia` y las llamadas individuales a `nutricraft-cli encuesta` / `nutricraft-cli adherencia` en las **40 filas (20 participantes × 2 momentos)** de `diario`, `ffq` y `adherencia`, coincidencia byte a byte contra `examples/salida_esperada/`, bloqueo de duplicados con filas exactas, registro de filas inválidas en `manifest.json["filas_rechazadas"]`, modo `--estricto`, y MCP STDIO con `PathSandbox`.
- **Importación real con `oa import ... --roles` + `oa validate` (sobre `omics-analyst`):**
  ```text
  === Testing oa import --roles for: diario ===
  Roles y estado previo confirmados con .../examples/salida_esperada/diario/roles.yaml.
  Proyecto válido.
  JOINED: 40 samples x 20 cols; NAs: 0
  === Testing oa import --roles for: ffq ===
  Roles y estado previo confirmados con .../examples/salida_esperada/ffq/roles.yaml.
  Proyecto válido.
  JOINED: 40 samples x 20 cols; NAs: 0
  === Testing oa import --roles for: adherencia ===
  Roles y estado previo confirmados con .../examples/salida_esperada/adherencia/roles.yaml.
  Proyecto válido.
  JOINED: 40 samples x 9 cols; NAs: 0
  ```
- **Batería completa (`python -m pytest -q`):**
  ```text
  220 passed, 7 warnings in 369.41s (0:06:09)
  ```
  (0 fallos, 0 regresiones; las 7 advertencias son `Pandas4Warning` internas de Streamlit en `tests/test_app.py`, ya presentes en `main`.)

### Dudas

- En `H-002.md` se mencionó `clinical:covariable`, pero `omicsanalyst::valid_role()` en `engine/R/roles.R` acepta únicamente el vocabulario canónico en inglés (`clinical:covariate` y `design:time`). Por compatibilidad real verificada con `oa import ... --roles`, `roles.yaml` emite `clinical:covariate` y `design:time`. Si en `oa` se añadiese un alias en español en el futuro, el contrato actual seguirá siendo 100 % válido.
- Si el esquema definitivo de las plantillas de los cores (`F0/F1`) introduce nombres de columna de entrada distintos a los usados aquí (`unit_id`, `momento`, `alimento`, `gramos`, `racion_g`, `frecuencia`, `peso_kg`, `brazo`, `nuu_g_dia`), bastará añadir alias en `_col_alias` sin alterar el contrato de salida.

### Limitaciones

- Cuando un Excel contiene varias encuestas en hojas distintas (`diario`, `ffq`, `adherencia`), cada hoja se procesa en su propia llamada (`--hoja`) para no mezclar ventanas temporales incompatibles (p. ej. FFQ anual frente a registro de 3 días). Si se omite `--hoja` en `lote adherencia`, se autoselecciona una hoja llamada `adherencia`/`medas14` si existe (si no, la hoja 0).
- En la CLI directa `nutricraft-cli lote`, si no se pasan `--automation-read-root`/`--automation-write-root`, el sandbox se acota automáticamente a las rutas de `--entrada`, `--salida` y `--manifiesto`; en el servidor MCP (`nutricraft-cli mcp`), el sandbox exige raíces explícitas y rechaza cualquier ruta fuera de ellas.
