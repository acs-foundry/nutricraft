# 0013 · Edición manual con reoptimización del resto

- Fecha: 2026-11-29 · Estado: aceptada
- Contexto: tras generar un menú, el profesional o la persona quiere cambiar algo concreto (quitar los garbanzos del
  miércoles, poner salmón el lunes) sin perder el resto del menú ni romper los objetivos. `evaluar()` solo recalculaba.
- Decisión:
  1. `generar()` admite `fijados` [(día, comida, id, gramos|None)], `quitados` [(día, comida, id)] y `previo`
     {(día, comida, id): gramos}. Sin ellos, el modelo es exactamente el de la v1.0 (la regresión T19 no cambia).
  2. Estabilidad: cada alimento del menú anterior que se mantiene en su sitio resta coste (`ESTABILIDAD`) y alejarse de
     sus gramos suma coste relativo a esos gramos (`ESTABILIDAD_G`). Medido en un menú de 7 días: cambiar un alimento
     mueve unas 17 líneas, la mitad en el día editado y el resto con ajustes de 5–15 g; sin la parte de gramos eran 32.
  3. Lo fijado entra aunque no sea habitual en esa comida, pero solo ese día; un fijado con gramos ignora las raciones
     del catálogo. Las líneas puestas a mano que el catálogo no prevé en esa comida (por ejemplo, de la base USDA
     completa) se mantienen fijadas al reoptimizar salvo que se quiten.
  4. `reoptimizar(menu, comp, cambios)` con acciones fijar, quitar y cambiar; devuelve el menú nuevo y `diferencias`
     (líneas que entran, salen o cambian ≥ 5 g, variación diaria de kcal, proteína, grasa, hidratos, sodio, potasio,
     fósforo, leucina y lisina, y criterios fuera de rango antes y después).
  5. Accesos: sección «Reoptimizar el resto» en la pantalla de edición de la app, comando `diet.reoptimize` y
     `nutriuax-cli reoptimizar --entrada archivo.json`.
- Consecuencias: con plantillas muy restrictivas, fijar varios alimentos en la misma comida puede no tener solución; el
  error lo dice. Los pequeños ajustes en otros días vienen de la tolerancia del optimizador (2 %).
