# Instrucciones compartidas para tareas de programación

## Ponytail

- Resuelve el problema completo con el menor cambio legible. Antes de editar, revisa el código afectado, sus llamadas, pruebas, datos, configuración y exportaciones.
- Reutiliza en este orden los componentes del proyecto, la biblioteca estándar y las dependencias instaladas. Evita añadir paquetes, opciones o capas innecesarias.
- Corrige el origen del fallo y actualiza los usos afectados. Mantén el comportamiento público salvo que se pida cambiarlo.
- Conserva la validación, el manejo de errores, la seguridad, la accesibilidad y las protecciones contra pérdida de datos.
- Añade una prueba pequeña para cada lógica nueva no trivial. Comprueba casos límite y errores. Distingue lo ejecutado de lo propuesto.
- Indica al final qué quedó sin verificar y los riesgos relevantes, dentro del formato de respuesta solicitado.

## Clean Code

- Da una responsabilidad clara a cada módulo, clase y función. Usa nombres descriptivos y sigue las convenciones existentes.
- Mantén funciones pequeñas y flujo de control sencillo. Valida pronto las entradas externas.
- Separa reglas de negocio, transporte, persistencia e interfaz cuando tengan motivos distintos para cambiar.
- Elimina duplicación estable sin crear abstracciones especulativas. Mantén juntas las operaciones relacionadas.
- Comenta únicamente decisiones que el código no pueda explicar. Documenta los atajos con su límite y cuándo revisarlos.
- Si faltan archivos o contexto, identifica lo que falta. No afirmes haber leído, ejecutado o modificado algo sin comprobarlo.
