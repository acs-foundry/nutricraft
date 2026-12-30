# NutriCraft

**Open-source clinical nutrition engine, BCAA & renal MILP diet optimizer, dietary survey analyzer, food exchange & drug-nutrient interaction platform, and Anything-Craft compatible CLI/MCP server.**

[![License: MIT](https://img.shields.io/badge/License-MIT-0F6B5E.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-164E63.svg)](pyproject.toml)
[![100% Local](https://img.shields.io/badge/Privacy-100%25%20Local%20Offline-0F6B5E.svg)](#privacy--clinical-disclaimer)

NutriCraft runs **100 % locally** with zero cloud telemetry, zero patient data leaving the machine, and open CC0 food composition data (**USDA FoodData Central SR Legacy**, ~7,800 foods with 18 amino acids).

> **Formerly NutriUAX.** Version 1.1 renames the project to NutriCraft. The old names keep working for now (`import nutriuax`, `nutriuax-cli`, `NUTRIUAX_*` environment variables, `~/.config/nutriuax`), with a deprecation warning. MCP tools are now prefixed `nutricraft_`.

## What's new in v1.1

- **Extended food catalog** (`--catalogo ampliado`): 530 foods (v1.0: 69), each with USDA amino acids; the v1.0 catalog stays the default and is unchanged.
- **Layered food composition** with per-nutrient provenance and an optional **European layer (CIQUAL 2025)** for 416 foods. Not active by default: a pre-registered comparison against the UK CoFID 2021 table did not meet the energy criterion for either configuration (see `validacion/t35/`).
- **Extended recipe library** (`data/recetas_ampliadas.json`): 205 Spanish recipes (v1.0: 33) and a **recipe editor** (`nutricraft-cli receta calcular`).
- **Plain-language documents for the participant**: weekly menu with household measures, shopping list in raw weight by store section, equivalent swaps (renal-safe in renal plans) and drug-nutrient advice (`nutricraft-cli participante`).
- **Edit and re-optimize**: fix, remove or swap foods and re-optimize the rest with minimal changes (app, `nutricraft-cli reoptimizar`, MCP `diet.reoptimize`).
- Fixes in the ingredient table that affected v1.0 recipes (avocado counted as zero energy, fresh cheese computed as semi-cured, canned tuna computed as fresh).
- Full list in `CHANGELOG.md`; design decisions in `docs/adr/` (0008–0014).

---

## Why NutriCraft? Comparison vs Commercial & Open-Source Alternatives

| Capability | **NutriCraft v1.0 (MIT)** | EasyDiet (Commercial) | DietoPro (Commercial) | Nutrium (Commercial) | Cronometer (Freemium) | Wger (AGPL) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **License & Privacy** | **MIT · 100% offline local** | Proprietary SaaS | Proprietary SaaS | Proprietary SaaS | Cloud Freemium | AGPL-3.0 |
| **MILP Diet Optimizer (HiGHS)** | **Yes (exact math optimization)** | Manual / templates | Manual / templates | Manual / AI draft | No | No |
| **BCAA Control (Leu/Ile/Val mg/kg & LBM)** | **Yes (hard/soft solver + Leu trigger)** | No | No | No | Tracking only | No |
| **WHO 2007 AAS & Limiting Amino Acid** | **Yes** | No | No | No | Partial | No |
| **CKD / Renal Control (Na, K, P, PRAL, Double-boil)** | **Yes (KDOQI 2020 + PRAL)** | Partial | Partial | Partial | Tracking only | No |
| **Spanish Food Exchange System** | **Yes (automatic + patient guide)** | Yes (flagship) | Yes | Partial | No | No |
| **Drug–Nutrient Vademecum** | **Yes (24 clinical drugs/classes)** | No | Yes | No | No | No |
| **Dietary Surveys (3-day, FFQ, MEDAS-14, Maroni 24h)** | **Yes** | Partial | Partial | Partial | Diary only | No |
| **Anthropometry, 5 TMB/EER & MUST / MNA-SF** | **Yes** | Yes | Yes | Yes | Basic | Basic |
| **Multi-Member Household Shared-Dish Solver** | **Yes (UE-14 allergens + batch)** | No | No | No | No | No |
| **Raw ↔ Cooked Yield & Retention** | **Yes (USDA RF6 + Bognár 2002)** | Yes | Yes | Partial | Partial | No |
| **Headless CLI + JSON Schema + MCP Server** | **Yes (`anything-craft` / `craft_box`)** | No | No | No | No | REST only |
| **Office Dossier Export (XLSX, HTML, MD, DOCX/PDF)** | **Yes (+ optional `wordcraft-cli`)** | PDF | PDF | PDF / App | CSV | No |

---

## Key Features

- **MILP Diet Generator (`PuLP` + `HiGHS`)**: Optimizes 1–7 day menus with soft/hard constraints on energy, protein (g/kg and %), fat, saturated fat, carbohydrates, fiber, **Leucine / Isoleucine / Valine** (mg/kg body weight or DXA/BIA lean body mass), sodium, potassium, phosphorus, meal templates, and weekly food frequencies.
- **9 Auditable TOML Profiles**: Clinical (`uax_mediterranea`, `uax_hiperproteica`, `erc_nd`, `erc_hd`, `bcaa_intervencion`) and household (`mantenimiento`, `control`, `volumen`, `crecimiento_adolescente`) with enforced clinical safety floors (`seguridad.py`).
- **Raw ↔ Cooked Yields & Renal Double-Boiling**: Translates raw shopping weights to cooked plate portions (`data/coccion.csv`, USDA RF6 & Bognár 2002) without double-converting already-cooked USDA entries, including CKD potassium leaching (`doble_coccion_erc`).
- **Spanish Food Exchange System (`intercambios.py`)**: Automatic daily/meal exchange breakdown and printable 1-exchange gram equivalents guide for patient autonomy.
- **24-Drug Clinical Interaction Vademecum (`farmacos.py`)**: Checks anticoagulants (vitamin K), levothyroxine, ACEi/ARB, spironolactone, diuretics, statins, levodopa (LNAA competition), metformin, bisphosphonates, phosphate binders, corticosteroids, lithium, MAOIs, GLP-1, SGLT2, and more directly against the generated menu.
- **Clinical Anthropometry & Screening (`clinica.py`)**: WHO BMI, WHtR/WHR, Devine IBW, Adjusted BW, Boer LBM, **5 TMB/EER equations** (Mifflin-St Jeor, Harris-Benedict 1984, Owen, Cunningham, IOM 2005 EER), **MUST** & **MNA-SF** screening, **PRAL** renal acid load (Remer & Manz 1995), and **WHO 2007 AAS** + per-meal Leucine anabolic trigger (`>= 2.5 g`).
- **Dietary Surveys & Adherence (`encuestas.py`)**: N-day food diary, 9-category PREDIMED-Plus FFQ, **MEDAS-14** score, **Maroni (1985)** 24 h urinary urea nitrogen protein estimation, and combined adherence classification (`config/adherencia.toml`).
- **Multi-Member Household Planner (`hogar.py` + `data/recetas_base.json`)**: 33 built-in MIT Spanish/Mediterranean recipes (109 in the optional extended library `data/recetas_ampliadas.json`), shared main dishes with per-member portion scaling `k`, hard EU-14 allergen exclusion, seasonal weights, and batch cooking.
- **Anything-Craft Compatible CLI & Hardened MCP Server**: Standalone CLI (`nutricraft-cli`) and JSON-RPC 2.0 STDIO MCP server (`nutricraft-cli mcp`) with `--automation-read-root` / `--automation-write-root` symlink-safe sandboxing and 8 MiB line limits — ready for AI agents and `craft_box.py`, with optional ArtCraft Office bridge (`wordcraft-cli`) for `.docx`/`.pdf` dossiers.

---

## Descargar e instalar (instaladores sin Python)

Para usuarios finales (Windows y macOS), el flujo `.github/workflows/instaladores.yml` genera instaladores `.exe` (por usuario, sin permisos de administrador) y `.dmg` (Apple Silicon y x86_64) en una release borrador. Consulta la guía paso a paso en español en [docs/instalar.md](docs/instalar.md).

## Installation

```bash
git clone https://github.com/acs-foundry/nutricraft.git
cd nutricraft
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Verify installation:

```bash
nutricraft-cli doctor
```

---

## Quick Start

### 1. Studio GUI (Local Streamlit App)

```bash
# Clinical / study mode
nutricraft --modo estudio

# Dietitian consultation mode (all profiles, neutral header)
nutricraft --modo consulta

# Family household meal planner mode
nutricraft --modo hogar
```

### 2. Anything-Craft CLI (`nutricraft-cli`)

```bash
# Inspect all 16 symmetrical CLI/MCP commands
nutricraft-cli commands
nutricraft-cli describe diet.generate

# Headless command execution (`id={json}`)
nutricraft-cli run --cmd 'clinical.anthropometry={"sexo":"H","edad":45,"peso":82,"talla":178,"cintura_cm":94}'
nutricraft-cli run --cmd 'drugs.check={"medicamentos":["ieca_ara2","levodopa"],"resumen_diario":{"potasio":3400,"proteina_gkg":1.3}}'

# Ergonomic clinical subcommands
nutricraft-cli buscar "garbanzos cocidos"
nutricraft-cli dieta --perfil erc_nd --peso 72 --dias 3 --farmaco ieca_ara2 --farmaco quelantes_fosforo
nutricraft-cli intercambios --grupo cereales_legumbres
nutricraft-cli exportar --perfil uax_mediterranea --dias 3 --salida-dir ./dossier_out

# Edit a menu (fix, remove or swap foods) and re-optimize the rest with minimal changes
nutricraft-cli reoptimizar --entrada edit.json --salida new_menu.json

# Plain-language documents for the participant (menu, shopping list, swaps, drug advice)
nutricraft-cli participante --perfil erc_nd --codigo P017 --dias 7 --farmaco ieca_ara2 --salida-dir ./plan_out

# Recipe editor: nutrients per serving, ingredient coverage, EU-14 allergens and unmatched ingredients
nutricraft-cli receta calcular my_recipes.json --estricto

# Household JSON v1 menu (uses built-in 33 MIT recipes by default; add --recetas data/recetas_ampliadas.json for 109)
nutricraft-cli menu --entrada docs/ejemplos/entrada_hogar_sintetico.json --salida menu.json

# Batch dietary surveys (N participants in XLSX/CSV/TSV -> oa import bundle: CSV + dictionary + roles.yaml + SHA-256 manifest)
nutricraft-cli lote encuesta --entrada examples/lote_sintetico.xlsx --hoja diario --salida ./out_diario/
nutricraft-cli lote adherencia --entrada examples/lote_sintetico.xlsx --salida ./out_adherencia/
```

Batch mode notes:

- `--prefijo <p>` (`prefijo` in `survey.batch`) prefixes the CSV file name and every measure column
  (`<p>_energia_kcal`, …) but never `unit_id` or `momento`; use one prefix per survey (`diario`, `ffq`, `adherencia`) to
  import several tables into the **same** `oa` project without file-name or column collisions. The per-file constant
  `<p>_tipo_encuesta` is marked `ignore` in `roles.yaml`.
- Exit codes (also `exit_code` in the manifest and in the tool result; `run --cmd survey.batch=…` propagates them):
  `0` all rows processed; `3` package written but some rows rejected (`estado: parcial_con_rechazos`, see
  `filas_rechazadas`); `2` blocked (`--estricto` with rejected rows, no valid rows, or invalid input). Over MCP a
  partial result is `isError: false`, so check `exit_code`/`estado`; a block is `isError: true` with `exit_code: 2` and
  `manifest_path`. MCP never returns the raw rejected `valor`.
- `oa` applies `roles.yaml` by column name across all tables of a project: in the design/omics table the subject and
  time columns must **not** be called `unit_id` or `momento` (use e.g. `paciente`/`visita`).
- A MEDAS-14 with any empty item leaves `medas14` and `medas14_categoria` empty and adds a per-participant warning
  (an empty item is never counted as "does not comply"). CSV input may be UTF-8 with BOM; duplicate headers after
  trimming spaces are rejected with an explicit error.
- End-to-end check against `oa` (synthetic data only): `OA_PYTHON=<oa_venv>/bin/python OA_SRC=<oa_repo>
  R_LIBS=<oa_repo>/.rlib:<fw_r_lib> python scripts/verificar_oa_import_lotes.py`
  (full sequence in `COORDINACION.md`).

### 3. Hardened MCP Server (STDIO JSON-RPC 2.0)

Compatible with Claude Desktop, Cursor, Antigravity, and `craft_box.py`:

```bash
nutricraft-cli mcp \
  --automation-read-root /path/to/workspace \
  --automation-write-root /path/to/output
```

Exposes 16 sandboxed MCP tools: `nutricraft_doctor`, `nutricraft_recipe_calculate`, `nutricraft_participant_documents`, `nutricraft_diet_reoptimize`, `nutricraft_profiles_list`, `nutricraft_foods_search`, `nutricraft_clinical_anthropometry`, `nutricraft_diet_generate`, `nutricraft_household_generate`, `nutricraft_exchanges_guide`, `nutricraft_drugs_check`, `nutricraft_survey_diary`, `nutricraft_survey_ffq`, `nutricraft_survey_adherence`, `nutricraft_survey_batch`, and `nutricraft_report_export`.

---

## Running Tests

```bash
pytest -q
```

Includes unit tests, clinical regression lock (`tests/test_regresion_uax.py`), household safety floors, cooking yield validation, survey & adherence tests, exchange/drug/clinical index tests, and MCP sandbox/security tests.

---

## Privacy & Clinical Disclaimer

- **Privacy**: NutriCraft performs zero external network calls at runtime. Local household profiles saved in `hogar` mode are stored exclusively outside the repository in `~/.config/nutricraft/hogares/` with `0600` permissions. Always use pseudonymized participant codes (`P001`), never real names.
- **Clinical Disclaimer**: NutriCraft is an open-source research and clinical decision-support tool. Generated menus, nutrient estimates, and drug-nutrient alerts must always be reviewed and adapted by a qualified dietitian or physician before clinical prescription.

## Licenses & Data Attribution

- **Source code, recipes (`data/recetas_base.json`), and SVG assets**: [MIT License](LICENSE).
- **Food composition data (`data/composicion_fdc.csv`, `data/fdc_completa.csv.gz`)**: U.S. Department of Agriculture, Agricultural Research Service — FoodData Central SR Legacy (**CC0 1.0 Public Domain**).
- **European composition layer (`data/capas/ciqual.csv`, optional)**: ANSES (2025). Table de composition nutritionnelle des aliments Ciqual 2025, doi:[10.57745/RDMHWY](https://doi.org/10.57745/RDMHWY) — **Etalab 2.0 Open Licence**. Values converted to the catalog definitions (see ADR-0009); matches are provisional until reviewed by a dietitian.
- **Validation reference (`validacion/t35/`)**: contains public sector information from McCance and Widdowson's *The Composition of Foods Integrated Dataset 2021* (Public Health England / Office for Health Improvement and Disparities), licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Only per-record totals derived from it are included.
- **Optimization solver**: HiGHS (MIT) via PuLP (MIT).
