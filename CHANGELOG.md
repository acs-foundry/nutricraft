# Changelog

## Unreleased

### Añadido
- Lanzador congelable de escritorio en proceso (`src/nutricraft/lanzador_app.py`) y resolución única de rutas compatible con PyInstaller (`src/nutricraft/rutas.py`).
- Empaquetado PyInstaller onedir (`packaging/nutricraft.spec`), instalador Windows Inno Setup por usuario (`packaging/nutricraft.iss`), empaquetador macOS `.dmg` (`packaging/crear_dmg.sh`) y flujo de CI con release borrador (`.github/workflows/instaladores.yml`).
- Guía de instalación y primer arranque sin firma digital en español (`docs/instalar.md`).

## 1.1.0 · 2026-11-29

Nuevo nombre: **NutriCraft** (antes NutriUAX). Los nombres de la v1.0 siguen funcionando con aviso de obsolescencia.

### Añadido
- Composición por capas con procedencia por nutriente; capas extra en `data/capas/` y en `$NUTRICRAFT_TABLAS` (ADR-0008).
- Importador de CIQUAL 2025 (Etalab 2.0) y capa europea para 416 alimentos, fuera de la prioridad por defecto (ADR-0009).
- Catálogos con nombre: `base` (v1.0, sin cambios) y `ampliado` con 530 alimentos; `--catalogo` en la CLI y `catalogo` en el MCP (ADR-0010).
- Recetario ampliado de 205 recetas españolas y editor de recetas `receta calcular` / `recipe.calculate` (ADR-0011).
- Documentos para el participante: `participante` / `participant.documents` (ADR-0012).
- Edición manual con reoptimización del resto: `reoptimizar` / `diet.reoptimize` y sección en la app (ADR-0013).
- Paquete de validación T35 con protocolo prefijado y enmiendas fechadas; resultado frente a CoFID 2021 (negativo para el criterio de energía; la capa CIQUAL no se activa).
- Hojas «Procedencia» y «Fuentes» en el Excel del menú.

### Cambiado
- Paquete `nutricraft`, CLI `nutricraft-cli`, herramientas MCP `nutricraft_*`, variables `NUTRICRAFT_*`, carpeta de hogares `~/.config/nutricraft` (se sigue leyendo la antigua si es la única) (ADR-0014).
- Herramientas MCP: 12 → 15.

### Corregido
- Tabla de equivalencias de ingredientes: «agua» cazaba «aguacate» (0 kcal); «queso fresco» se calculaba como semicurado; «atún en lata» se calculaba como fresco; equivalentes más precisos para habas, hígado de ternera, cardo y arándanos. Cambia una receta de la v1.0 (tortilla de calabacín con queso fresco).

### Pendiente de decisión
- T51 (aminoácidos esenciales como mínimo duro en dietas renales), T52 (convenio único de energía) y T53 (sal añadida en recetas): cambian resultados de la v1.0 y esperan revisión profesional.

## 1.0.0 · 2026-11-25

Primera versión pública (NutriUAX).
