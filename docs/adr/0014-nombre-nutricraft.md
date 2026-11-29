# 0014 · NutriUAX pasa a llamarse NutriCraft

- Fecha: 2026-11-29 · Estado: aceptada
- Contexto: el proyecto se integra en la familia de herramientas Craft (pasarela `craft`, CLI y MCP compatibles con
  Anything-Craft) y el repositorio público no lleva marca institucional.
- Decisión:
  1. Nombre NutriCraft desde la v1.1: paquete `nutricraft`, CLI `nutricraft-cli` y `nutricraft` (interfaz), herramientas
     MCP `nutricraft_*`, variables `NUTRICRAFT_*`, carpeta de usuario `~/.config/nutricraft`, repositorio
     `acs-foundry/nutricraft` (GitHub redirige el nombre anterior).
  2. Compatibilidad con la v1.0, con aviso de obsolescencia: `import nutriuax` y `nutriuax.<módulo>` devuelven los
     mismos módulos de `nutricraft`; `nutriuax-cli` y `nutriuax` siguen instalándose; `NUTRIUAX_*` se lee si no hay
     `NUTRICRAFT_*`; los hogares de `~/.config/nutriuax` se siguen usando si es la única carpeta.
  3. No se renombran los perfiles de estudio (`uax_mediterranea`, `uax_hiperproteica`): son datos que identifican
     protocolos y su clave se usa en ficheros de entrada.
  4. Los documentos históricos (ADR anteriores, protocolo e informes congelados de T35) conservan el nombre NutriUAX.
- Consecuencias: los clientes MCP deben actualizar el prefijo de las herramientas; el resto de usos de la v1.0 sigue
  funcionando hasta que se retire la compatibilidad en una versión mayor.
