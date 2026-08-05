# Experiencia guiada para el arquitecto

**Fecha:** 2026-08-04

## Propósito

Permitir que una persona de arquitectura complete el ciclo de costos sin conocer códigos internos, centavos enteros, tasas decimales ni detalles de la base de datos, y sin correr el riesgo de trabajar silenciosamente en el proyecto equivocado.

## Flujo principal

La aplicación mostrará seis etapas en Inicio:

1. Proyecto
2. Recursos
3. Precios
4. APUs
5. Presupuesto
6. Exportar

Cada etapa calcula su estado a partir de datos reales y enlaza la siguiente acción. El estado no bloquea accesos expertos, pero siempre explica qué falta.

## Proyecto activo

`ActiveProjectProvider` carga proyectos mediante TanStack Query y guarda solo el ID seleccionado en `localStorage`. La cabecera muestra un cajetín con proyecto, cantón y fecha base. Si el ID desaparece, se limpia la preferencia y se pide otra selección; no hay sustitución automática.

APUs y presupuestos usan este contexto. Recursos y precios generales siguen compartidos, con una etiqueta que explica “Banco general”; las sugerencias de precio sí usan proyecto y fecha base.

Los filtros, contexto APU y registros seleccionados se reflejan en query parameters. Cambiar banco o proyecto limpia la selección múltiple y la interfaz anuncia el cambio.

## Formularios

- Importes se editan en USD y se convierten a centavos con `BigInt`.
- Tasas se editan como porcentaje y se convierten a decimal de seis posiciones.
- Cantidad, unidad, desperdicio y rendimiento muestran ejemplos reales.
- Campos condicionales: un ajuste porcentual no muestra el valor fijo y viceversa.
- Validación al perder foco y validación final al guardar.
- Error junto al campo, resumen enfocable y `aria-live`.
- Botón en estado ocupado y confirmación con el mismo verbo de la acción.

Los textos “Cómo se calcula” abren una explicación accesible con fórmula LaTeX, definición de variables y ejemplo numérico; lo esencial sigue siendo texto HTML.

## Corrección de borradores

Componentes, partidas y ajustes tienen Editar y Eliminar solo en borrador. Editar usa el mismo formulario precargado. Eliminar pide confirmación con el nombre del registro. Reordenar usa un campo de orden o botones accesibles; no depende de drag-and-drop.

Todas las mutaciones envían `row_version`. En conflicto, la aplicación recarga el registro y explica que hubo una modificación posterior. Publicados no muestran controles de edición.

## Publicación

Un diálogo de revisión resume proyecto, fecha, componentes/partidas, alertas de precios y totales. Requiere un motivo entre 3 y 500 caracteres y una confirmación explícita de inmutabilidad.

Los formatos oficiales permanecen deshabilitados en borrador. La ayuda indica exactamente que se debe publicar una revisión para exportar.

## Sistema visual

La dirección es “mesa técnica”, no una plantilla SaaS:

- Verde plano `#0D3B32`.
- Verde de trabajo `#1F5A4A`.
- Azul papel `#E8F0ED`.
- Blanco técnico `#FCFCF8`.
- Grafito `#17211D`.
- Cobre señal `#C8693C`.
- Rojo error `#B42318`.

Sans del sistema para lectura; monoespaciada solo en números y fórmulas. Cuerpo ≥16 px, ayuda ≥13 px, contraste AA y controles ≥44×44 px. La firma visual es el cajetín funcional de proyecto y fecha base. El movimiento se limita a 150–220 ms y respeta `prefers-reduced-motion`.

En móvil, navegación vertical o menú accesible; al seleccionar un registro se enfoca su detalle. Las tablas conservan encabezado/primera columna y ofrecen una lectura compacta sin scroll horizontal global.

## Componentes previstos

- `ActiveProjectProvider` y `ProjectContextBar`.
- `WorkflowHome` y `WorkflowStep`.
- `FieldHelp`, `FieldError` y `FormSummary`.
- `CalculationHelp`.
- `PublishReviewDialog`.
- `SelectedApuTray`.
- Formularios reutilizables de componentes, partidas y ajustes.

## Pruebas de aceptación

- El proyecto activo sobrevive recarga y nunca cambia silenciosamente.
- Un recorrido completo puede hacerse sin ingresar centavos ni decimales internos de tasas.
- Los errores se asocian al campo y se anuncian.
- Borradores se corrigen; publicados son inmutables.
- Publicar requiere revisión y motivo.
- Cambiar contexto elimina selecciones ocultas.
- Teclado, foco, contraste, movimiento reducido y viewports 375/768/1024/1440 cumplen los criterios.

