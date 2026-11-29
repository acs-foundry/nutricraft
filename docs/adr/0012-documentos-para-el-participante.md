# 0012 · Documentos para el participante

- Fecha: 2026-11-29 · Estado: aceptada
- Contexto: el dossier de `office.py` es para el profesional (objetivos, tablas de nutrientes, alertas clínicas). La
  persona necesita otra cosa: qué comer, cuánto, qué comprar, qué puede cambiar y qué cuidar con su medicación.
- Decisión (`nutriuax.participante`, comando `participant.documents`, `nutriuax-cli participante`):
  1. Contenido: menú por días y comidas (en el orden real del día) con gramos en el plato y medidas caseras cuando
     se acercan a medias unidades; lista de la compra de todo el periodo **en crudo**, por secciones, redondeada hacia
     arriba a 50 g y con unidades orientativas (piezas, huevos, yogures); cambios equivalentes del mismo grupo de
     intercambio y rol; pautas por fármaco en lenguaje llano (las 24 del vademécum, con test que veta jerga); consejos
     del plan; aviso de que no sustituye al profesional.
  2. **Planes renales**: los cambios equivalentes nunca aportan más sodio, potasio ni fósforo (margen del 10 %) ni son
     alimentos marcados como altos en sodio.
  3. **Privacidad**: solo el código seudonimizado; nunca el nombre.
  4. Formatos: Markdown, HTML autocontenido e imprimible en A4 y, si está `wordcraft-cli`, DOCX y PDF. Sin logos
     institucionales en el repositorio público: una cabecera de texto libre (por ejemplo, el nombre del estudio).
- Consecuencias: los documentos dependen de la calidad del menú; la revisión de una dietista (T41) también aplica a
  los textos llanos.
