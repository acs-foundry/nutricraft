# 0008 · Composición por capas con procedencia por nutriente

- Fecha: 2026-11-29 · Estado: aceptada
- Contexto: para acercarse a los programas comerciales hacen falta valores de tablas europeas o españolas
  (CIQUAL, BEDCA) sin perder los aminoácidos de USDA FDC, que esas tablas no traen. BEDCA no se puede
  redistribuir en un repositorio público sin autorización de AESAN, y CIQUAL sí (Licence Ouverte, citando la fuente).
- Decisión:
  1. Cada nutriente de cada alimento sale de la **primera capa de su lista de prioridad** que tenga valor. Capas
     fijas: `fdc` y `semilla`. Capas extra: `data/capas/<nombre>.csv` (redistribuibles) y
     `$NUTRIUAX_TABLAS/<nombre>.csv` (por defecto `~/.local/share/nutriuax/tablas/`, nunca en el repositorio).
     CSV con `id` del catálogo y columnas de nutrientes por 100 g; un `<nombre>.toml` opcional con `cita` y `licencia`.
  2. Prioridad `{"*" | grupo (macros, minerales, aminoacidos) | nutriente: [capas]}`. Manda el nutriente, luego su
     grupo y luego `*`. La semilla queda siempre como último recurso, y los aminoácidos que falten se estiman por
     patrón (procedencia `estimado`). Origen de la prioridad: el parámetro de `composicion.cargar`, si no
     `$NUTRIUAX_TABLAS/fuentes.toml` y si no `data/fuentes.toml`. Por defecto, `fdc` sobre `semilla` (v1.0).
  3. **Una capa extra solo actúa si la prioridad la nombra**: añadir un fichero no cambia ningún resultado.
  4. La procedencia viaja con el resultado: `fuente_<nutriente>` en la tabla, `Menu.procedencia`, `Menu.cuota`
     (fracción de cada nutriente del menú por capa) y `Menu.citas`, y el Excel añade las hojas «Procedencia» y
     «Fuentes».
  5. Errores en lugar de silencios: capa desconocida en la prioridad, ids duplicados, valores negativos, grupo o
     nutriente desconocido y nombre reservado (`fdc`, `semilla`, `estimado`). Los ids que no están en el catálogo
     se ignoran con un aviso en `Composicion.avisos`.
- Alternativas descartadas: sustituir FDC por una tabla española (se perderían los aminoácidos); fusionar las
  tablas en un único CSV del repositorio (mezclaría licencias y no se podría incluir BEDCA).
- Consecuencias: la regresión clínica T19 no cambia con la prioridad por defecto. El emparejamiento de alimentos
  CIQUAL o BEDCA con el catálogo (T38 y T39) produce estos CSV de capa; el criterio de la fase 1 (≥ 80 % de los
  alimentos de un menú con valores de una tabla europea) se mide con `composicion.cuota_fuentes`.
