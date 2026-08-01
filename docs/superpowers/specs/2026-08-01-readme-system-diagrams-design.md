# Diseño de diagramas del sistema para el README

## Objetivo

Explicar visualmente cómo funciona Arquiplanet Costos usando únicamente elementos que existen en el código actual. La documentación debe servir tanto a un arquitecto que quiere comprender el flujo de trabajo como a un desarrollador que necesita ubicar entidades, relaciones y responsabilidades.

## Enfoque elegido

Se usará Mermaid embebido en `README.md`, porque GitHub lo renderiza sin archivos binarios adicionales y el diagrama permanece versionado junto al modelo. El nivel será completo pero legible: el núcleo de costos se mostrará con sus claves y relaciones; auditoría, referencias, clasificación y mediciones aparecerán como soporte de trazabilidad sin saturar las entidades principales con todas sus columnas administrativas.

## Diagramas

### 1. Esquema de base de datos

Un `erDiagram` incluirá las tablas reales:

- `projects`, `units`;
- `resources`, `resource_prices`;
- `apus`, `apu_versions`, `apu_components`;
- `budgets`, `budget_sections`, `budget_items`, `budget_adjustments`;
- `audit_events`, `external_references`, `classification_references`, `quantity_measurements`, `code_counters`.

Las relaciones mostrarán cardinalidad y claves foráneas reales. Los campos monetarios se identificarán como `BIGINT` en centavos USD y los técnicos como `NUMERIC(18,6)`. También se mostrarán las autorrelaciones `apus.source_apu_id`, `budgets.previous_budget_id` y `budget_sections.parent_id`.

### 2. Diagrama de clases

Un `classDiagram` agrupará las clases por responsabilidad:

- proyecto y unidades;
- banco de recursos y precios históricos;
- APU, versión y componentes;
- presupuesto, capítulos, partidas y ajustes;
- cálculo, auditoría, importación y exportación.

Las clases de dominio mostrarán sus propiedades esenciales y las clases de servicio sus operaciones públicas más importantes. El diagrama distinguirá composición de datos y dependencias de servicios.

### 3. Casos de uso

Mermaid no ofrece sintaxis UML de casos de uso nativa, así que se usará un `flowchart LR` con el actor `Usuario local / Arquitecto` y límites visuales del sistema. Incluirá:

- crear proyecto;
- registrar unidades, recursos y precios;
- crear, versionar, copiar y publicar APUs;
- clasificar rubros y generar presupuesto;
- revisar resumen de costos;
- importar el Excel de referencia;
- exportar APUs y presupuesto a Excel;
- consultar historial y trazabilidad.

### 4. Secuencias

Se incluirán dos `sequenceDiagram`:

1. Flujo operativo: recurso y precio → APU borrador → componentes y cálculo → publicación → capítulo/partida → publicación del presupuesto → exportación.
2. Importación Excel: usuario → importador → libro en modo fórmulas/valores → conciliación → normalización a centavos → PostgreSQL → presupuesto idempotente y trazabilidad de diferencias.

## Reglas de exactitud

- No se documentarán tablas, columnas o servicios inexistentes.
- Los nombres del catálogo de clasificaciones coincidirán con `WORK_CLASSIFICATIONS`.
- La fórmula de APU será coherente con el calculador: equipo/mano de obra usan cantidad, tarifa y rendimiento; materiales/transporte usan cantidad y precio; el desperdicio se aplica al coeficiente efectivo.
- El total de partida será `ROUND_HALF_UP(precio_unitario_centavos × cantidad)`.
- Se explicará que los publicados son inmutables y que las copias/revisiones conservan trazabilidad.
- La importación mostrará la diferencia entre los importes subcentavo del libro fuente y los importes normalizados a centavos enteros.

## Verificación

- Comparar entidades y relaciones del README con los modelos SQLAlchemy.
- Revisar que todos los bloques Mermaid tengan sintaxis válida.
- Renderizar el README o validar los bloques con Mermaid CLI si está disponible.
- Ejecutar `git diff --check` y comprobar que no se introduzcan marcadores o texto provisional.
