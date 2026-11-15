# Arquiplanet Costos: fundación de proyectos, ubicación y plantillas

## 1. Objetivo

Convertir la creación de una obra en un flujo corto y profesional, conectado con la base modular existente, sin reconstruir APUs, presupuestos, cronogramas, ejecución, inventario ni analítica.

Este incremento debe permitir:

1. registrar y reutilizar clientes;
2. crear un proyecto con la información mínima profesional;
3. buscar cualquier ubicación cargada del Ecuador por nombre o jerarquía;
4. ofrecer `Paccha — Cuenca — Azuay — Ecuador` como ubicación inicial, sin bloquear al usuario allí;
5. elegir una plantilla inicial de proyecto;
6. crear de forma atómica el proyecto, su calendario predeterminado y, si se selecciona una plantilla, un presupuesto borrador con capítulos iniciales;
7. abrir un dashboard útil del proyecto.

La automatización propone valores y estructuras, pero todas las decisiones visibles quedan editables.

## 2. Contexto y código reutilizable

La aplicación actual es un monolito modular desplegado como FastAPI + React/Vite + PostgreSQL. Se conservan:

- `projects`: alta, actualización, archivo, eliminación segura, numeración y auditoría;
- `locations`: tablas normalizadas `countries`, `provinces`, `cantons` y `parishes`;
- `budgets`: presupuesto, revisión, capítulos, partidas, ajustes y totales exactos;
- `apus`: biblioteca general, copias por proyecto y versiones publicadas;
- `schedules`: calendario laboral, actividades, dependencias, línea base y avance;
- `analytics`: indicadores y alertas derivados por fecha de corte;
- `core`: base de datos, errores, auditoría, códigos y catálogos compartidos;
- el contrato monetario de enteros `BIGINT` en centavos y los decimales técnicos `NUMERIC(18,6)`.

No se moverán módulos correctos ni se cambiarán las tecnologías.

Problemas actuales que sí se corrigen en este incremento:

- `Project` carece de cliente, responsable, tipo, área, plantas y fecha tentativa de inicio;
- la UI solo consulta cantones de Azuay y no ofrece búsqueda territorial;
- el catálogo solo contiene Azuay y una parroquia de Cuenca;
- Paccha no es el valor inicial real;
- no existen plantillas ni flujo atómico de inicio de proyecto;
- no existe una vista de detalle/dashboard del proyecto.

## 3. Alcance y límites

### Incluye

- módulo `clients` independiente;
- ampliación del módulo `locations` con catálogo DPA versionado e importador;
- ampliación compatible de `projects`;
- módulo `templates` para estructuras iniciales;
- flujo guiado de cuatro pasos;
- calendario laboral predeterminado por proyecto;
- presupuesto borrador inicial opcional;
- dashboard de proyecto derivado de los módulos existentes;
- migración `0009` aditiva;
- auditoría y pruebas de integración, frontend y navegador.

### No incluye todavía

- editor de presupuesto tipo hoja de cálculo;
- comparación visual completa entre revisiones de presupuesto;
- PDF profesional;
- calendario mes/semana/día/lista;
- drag and drop, recurrencias o reprogramación masiva;
- autenticación, roles o permisos;
- portal de cliente;
- importación automática en segundo plano de nuevas versiones territoriales.

Estos elementos permanecen en el objetivo global y se abordarán en incrementos posteriores. El presente incremento prepara sus claves y límites de dominio.

## 4. Arquitectura seleccionada

Se mantiene el monolito modular. Cada dominio expone modelos, esquemas, repositorio, servicio y router cuando corresponda.

```text
backend/app/
    core/                 # infraestructura y contratos transversales
    clients/              # clientes reutilizables
    locations/            # catálogo DPA e importación versionada
    projects/             # proyecto y dashboard
    templates/            # plantillas iniciales
    budgets/              # reutilizado
    schedules/            # reutilizado
    analytics/            # reutilizado

frontend/src/modules/
    clients/              # selector y alta breve
    locations/            # búsqueda territorial
    projects/             # asistente, listado y dashboard
    templates/            # selector y vista previa
```

`core` no contendrá lógica de presupuestos, plantillas ni cronogramas. `clients` es parte de la fundación funcional, pero conserva carpeta y contratos propios.

La POO se usa para entidades persistentes y objetos de cálculo con invariantes. La orquestación permanece en servicios explícitos; no se crearán jerarquías de clases artificiales.

## 5. Modelo de datos

### 5.1 `clients`

| Campo | Tipo | Regla |
| --- | --- | --- |
| `id` | UUID | PK |
| `display_number` | INTEGER | numeración amigable |
| `name` | VARCHAR(255) | requerido, no vacío |
| `client_type` | VARCHAR(20) | `person` o `company` |
| `identification` | VARCHAR(30) nullable | único cuando existe |
| `email` | VARCHAR(254) nullable | normalizado, validación de formato |
| `phone` | VARCHAR(40) nullable | texto, no se convierte a número |
| `address` | TEXT nullable | editable |
| `notes` | TEXT nullable | uso interno |
| `created_at`, `updated_at` | timestamptz | auditoría temporal |
| `archived_at` | timestamptz nullable | archivo lógico |

Un cliente archivado permanece visible en proyectos históricos, pero no aparece como opción predeterminada para proyectos nuevos.

### 5.2 Catálogo territorial

Se reutilizan las cuatro tablas existentes y se añaden metadatos:

- `official_code`: código DPA estable de la jurisdicción;
- `source_release_id`: versión del catálogo que creó o actualizó la fila;
- `is_active`: conserva referencias históricas cuando una jurisdicción cambia;
- `search_name`: nombre normalizado para búsqueda sin depender de mayúsculas o tildes;
- `parish_type`: `urban`, `rural` o `unspecified` cuando la fuente no lo distinga.

Nueva tabla `location_catalog_releases`:

| Campo | Tipo | Regla |
| --- | --- | --- |
| `id` | UUID | PK |
| `source_name` | VARCHAR(160) | entidad oficial |
| `version` | VARCHAR(40) | por ejemplo `DPA-2026` |
| `effective_date` | DATE | fecha de vigencia de la fuente |
| `source_url` | TEXT | trazabilidad |
| `checksum` | VARCHAR(64) | SHA-256 del archivo importado |
| `imported_at` | timestamptz | auditoría |

Los IDs se generan de forma determinista a partir del nivel y código DPA. Las FK existentes continúan funcionando. La importación es idempotente y nunca elimina una ubicación referenciada; la marca inactiva.

Fuente inicial:

- INEC, Clasificador Geográfico Estadístico 2026, actualizado al 31 de diciembre de 2025: `https://aplicaciones2.ecuadorencifras.gob.ec/SIN/descargas/cge2026.pdf`;
- portal oficial Datos Abiertos Ecuador, organización territorial del Ministerio de Gobierno: `https://www.datosabiertos.gob.ec/dataset/organizacion-territorial-parroquial`.

La aplicación no consulta estas páginas durante el uso normal. Un archivo de datos verificable se incluye en backend y un comando de importación permite reemplazarlo por una publicación posterior.

### 5.3 `project_types`

Catálogo normalizado con:

- `id` UUID;
- `key` único;
- `name`;
- `sort_order`;
- `is_active`;
- timestamps.

Datos iniciales: `Vivienda`, `Edificio`, `Remodelación`, `Ampliación` y `Otro`. No se usa un `CHECK` rígido, para permitir nuevos tipos sin migración de código.

### 5.4 Ampliación de `projects`

Se añaden:

| Campo | Tipo | Regla |
| --- | --- | --- |
| `client_id` | UUID nullable en DB | FK `clients`, requerido para nuevas altas |
| `responsible_name` | VARCHAR(255) | requerido para nuevas altas |
| `project_type_id` | UUID nullable en DB | FK `project_types`, requerido para nuevas altas |
| `approx_area` | NUMERIC(18,6) nullable | mayor que cero cuando existe |
| `floor_count` | INTEGER nullable | mayor que cero cuando existe |
| `tentative_start_date` | DATE nullable | independiente de `base_date` |

`client_id` y `project_type_id` permanecen temporalmente nullable en base para migrar proyectos antiguos sin inventar datos. El contrato de creación nuevo los exige. La edición muestra un aviso para completar registros heredados.

Estados aceptados:

```text
draft
budgeting
approved
planned
in_progress
paused
completed
cancelled
```

El sistema puede sugerir un estado, pero el usuario puede cambiarlo manualmente. No se impone una máquina de estados rígida en este incremento.

### 5.5 Plantillas

`project_templates`:

- `id`, `key`, `name`, `description`;
- `project_type_id`;
- `is_system`, `is_active`;
- timestamps.

`project_template_sections`:

- `id`, `template_id`;
- `work_classification_id`;
- `name_override` nullable;
- `sort_order`.

Plantillas iniciales:

1. Vivienda básica.
2. Vivienda de dos plantas.
3. Remodelación.
4. Edificio pequeño.

Una plantilla crea capítulos de presupuesto. No crea cantidades, precios ni totales ficticios y no publica nada. El usuario puede eliminar, reordenar y completar la estructura posteriormente.

## 6. Compatibilidad y migración `0009`

La migración será aditiva:

1. crea `clients`, `project_types`, `location_catalog_releases`, `project_templates` y `project_template_sections`;
2. añade los metadatos territoriales;
3. añade los nuevos campos de proyecto;
4. carga tipos, plantillas y catálogo DPA inicial de forma idempotente;
5. conserva los UUID territoriales ya usados cuando representan la misma jurisdicción;
6. corrige el catálogo actual de Cuenca e incorpora Paccha sin romper Sayausí;
7. no asigna clientes ficticios a datos del usuario;
8. conserva el proyecto y los presupuestos existentes;
9. mantiene una única cabeza Alembic.

Los datos de demostración se crean mediante el seed de demo, no mediante la migración estructural.

## 7. API

### Clientes

```text
GET    /api/v1/clients?q=&include_archived=
POST   /api/v1/clients
GET    /api/v1/clients/{client_id}
PATCH  /api/v1/clients/{client_id}
POST   /api/v1/clients/{client_id}/archive
```

### Ubicaciones

```text
GET /api/v1/locations/search?q=pac&limit=20
GET /api/v1/locations/countries
GET /api/v1/locations/countries/{id}/provinces
GET /api/v1/locations/provinces/{id}/cantons
GET /api/v1/locations/cantons/{id}/parishes
GET /api/v1/locations/default
GET /api/v1/locations/catalog-release
```

La búsqueda devuelve IDs, códigos oficiales, nombres, tipo de parroquia y etiqueta completa. `pac` debe devolver `Paccha — Cuenca — Azuay — Ecuador` entre los resultados.

### Tipos y plantillas

```text
GET /api/v1/project-types
GET /api/v1/project-templates?project_type_id=
GET /api/v1/project-templates/{template_id}
```

### Proyectos

Se amplían `POST/PATCH/GET /api/v1/projects` y se añade:

```text
POST /api/v1/projects/onboard
GET  /api/v1/projects/{project_id}/dashboard?as_of=YYYY-MM-DD
```

`POST /projects/onboard` recibe todos los pasos del asistente y ejecuta una sola transacción. Respuesta:

```json
{
  "project": {},
  "default_calendar_id": "uuid",
  "initial_budget_id": "uuid-or-null",
  "applied_template_id": "uuid-or-null"
}
```

No se crea un endpoint que reciba un JSON arbitrario de módulos. El comando tiene un esquema explícito y versionable.

## 8. Flujo transaccional

El onboarding ejecuta, en orden:

1. valida o crea el cliente solicitado;
2. valida ubicación, tipo y plantilla;
3. reserva el número amigable del proyecto;
4. crea el proyecto;
5. crea el calendario predeterminado `Lunes a sábado`, editable;
6. si existe plantilla, crea un presupuesto borrador y sus capítulos;
7. escribe eventos de auditoría con un solo `correlation_id`;
8. confirma una sola transacción.

Si cualquier paso falla, no queda cliente inline, proyecto, calendario ni presupuesto parcial.

Para evitar duplicar lógica, se extraen constructores internos que hacen `flush` sin `commit`; los endpoints existentes conservan sus contratos y realizan el commit en el borde de servicio.

## 9. Experiencia de usuario

### 9.1 Asistente de cuatro pasos

#### Paso 1 — Proyecto

- nombre;
- cliente existente o `Crear cliente` en un diálogo corto;
- arquitecto/responsable;
- descripción opcional.

#### Paso 2 — Ubicación

- campo de búsqueda única;
- valor inicial `Paccha — Cuenca — Azuay — Ecuador`;
- resultados mientras se escribe;
- dirección opcional;
- enlace secundario para navegar por País → Provincia → Cantón → Parroquia.

#### Paso 3 — Tipo y tamaño

- tipo de proyecto;
- área aproximada en m²;
- número de plantas;
- fecha tentativa de inicio;
- fecha base de precios en sección avanzada, predeterminada a hoy.

#### Paso 4 — Plantilla y revisión

- tarjetas para las cuatro plantillas;
- opción `Sin plantilla`;
- vista previa de capítulos;
- resumen de proyecto, ubicación, cliente y estructura que se creará;
- acción única `Crear proyecto`.

El formulario conserva los datos al volver de paso. No hace escrituras remotas parciales antes de la confirmación final.

### 9.2 Listado y detalle

Las tarjetas de proyecto muestran:

- número amigable;
- nombre;
- cliente;
- tipo;
- ubicación completa;
- área y plantas cuando existan;
- estado.

Al seleccionar una tarjeta se abre `/projects/{id}`.

### 9.3 Dashboard

El dashboard muestra solo indicadores accionables:

- presupuesto vigente;
- avance físico;
- avance económico;
- inicio tentativo o planificado;
- fin previsto;
- retraso en días;
- próximas 3–5 actividades;
- alertas existentes.

No se persisten copias de estos valores. El backend compone un read model desde presupuesto, cronograma, forecast, ejecución y analítica. Cuando falta evidencia, devuelve `null` con una razón visible; la UI muestra `N/D` y una acción sugerida.

## 10. Errores y validaciones

Se mantiene el contrato `DomainError` y se añaden códigos estables:

- `CLIENT_NOT_FOUND`;
- `CLIENT_IDENTIFICATION_EXISTS`;
- `PROJECT_TYPE_NOT_FOUND`;
- `LOCATION_NOT_FOUND`;
- `LOCATION_INACTIVE`;
- `TEMPLATE_NOT_FOUND`;
- `TEMPLATE_PROJECT_TYPE_MISMATCH`;
- `PROJECT_ONBOARDING_FAILED` solo para fallos no clasificados;
- `LOCATION_CATALOG_INVALID` para importación administrativa.

Las respuestas de validación señalan el campo. Los errores no cierran el asistente ni eliminan la información escrita por el usuario.

Reglas principales:

- textos requeridos se recortan y no aceptan solo espacios;
- área y plantas no aceptan cero o negativos;
- el proyecto no puede enlazar una parroquia de otro cantón;
- una plantilla debe corresponder al tipo elegido, salvo una plantilla explícitamente universal;
- un cliente archivado no puede asignarse a una nueva obra;
- la ubicación predeterminada es una sugerencia y puede cambiarse.

## 11. Auditoría

Se registran:

- creación, edición y archivo de cliente;
- creación y edición de proyecto;
- plantilla aplicada;
- calendario inicial creado;
- presupuesto inicial creado;
- cambios de cliente, ubicación, responsable, tipo, área, plantas, fecha o estado.

El onboarding usa un solo `correlation_id`, para mostrar el conjunto como una operación coherente en Historial.

## 12. Pruebas

### Backend y base de datos

- migración `0009` sube y baja en SQLite de prueba y PostgreSQL;
- una sola cabeza Alembic;
- FK, índices, unicidad y `ondelete` verificados;
- importación DPA idempotente y con checksum;
- Paccha se resuelve bajo Cuenca/Azuay/Ecuador con código oficial;
- búsqueda `pac` encuentra Paccha sin distinguir mayúsculas o tildes;
- jerarquías incompatibles son rechazadas;
- altas y archivos de clientes quedan auditados;
- creación de proyecto exige cliente, tipo, responsable y ubicación;
- onboarding con plantilla crea exactamente un proyecto, un calendario, un presupuesto y sus capítulos;
- onboarding sin plantilla no crea presupuesto;
- un fallo inducido revierte toda la operación;
- proyectos heredados siguen siendo legibles;
- dashboard calcula y explica estados con y sin datos oficiales.

### Frontend

- navegación completa del asistente hacia adelante y atrás;
- Paccha aparece inicialmente;
- búsqueda y selección de otra ubicación;
- alta breve de cliente y selección de cliente existente;
- filtros de plantillas por tipo;
- revisión previa exacta;
- reintento conserva los datos tras error;
- estados loading, vacío y error;
- dashboard con datos y con `N/D`.

### Playwright

- flujo completo: proyecto → Paccha → tipo → plantilla → creación → dashboard;
- variante sin plantilla;
- cambio de Paccha a otra ubicación;
- escritorio 1440×900;
- laptop 1280×720;
- tablet 768×1024;
- móvil 390×844;
- sin overflow horizontal de página;
- diálogos, listas de resultados y tarjetas legibles;
- consola sin errores y peticiones críticas 2xx.

## 13. Seguridad y rendimiento

- consultas de lista usan límites y búsqueda acotada;
- el catálogo territorial se sirve desde la base local;
- no se envían datos sensibles de clientes a servicios externos;
- los endpoints de lectura evitan N+1 mediante cargas explícitas;
- el dashboard se calcula por solicitud y no crea una tabla duplicada;
- los archivos oficiales importados conservan fuente, versión y checksum;
- la aplicación continúa enlazada a `127.0.0.1` en la demo local.

## 14. Criterios de aceptación

El incremento se considera terminado solo si:

1. el proyecto existente sigue abriendo sin pérdida de datos;
2. `pac` encuentra Paccha y Paccha es el valor inicial del asistente;
3. el usuario puede seleccionar cualquier ubicación incluida en el catálogo nacional cargado;
4. se puede crear o reutilizar un cliente;
5. el proyecto guarda cliente, responsable, tipo, área, plantas y fecha tentativa;
6. las cuatro plantillas crean únicamente estructura editable;
7. onboarding es transaccional y auditable;
8. el dashboard usa datos reales o muestra `N/D` explicado;
9. lint, type checking, pruebas unitarias, integración y Playwright pasan;
10. escritorio, laptop, tablet y móvil pasan revisión visual;
11. README refleja módulos, esquema, flujo y fuente territorial;
12. no se introducen precios oficiales ficticios, JSON monolítico ni dependencias innecesarias.

## 15. Relación con el objetivo global

Este incremento es la primera entrega del objetivo aprobado. Los siguientes ciclos de especificación e implementación serán:

1. editor rápido y comparación de versiones de presupuesto;
2. PDF profesional resumido, detallado e interno;
3. calendario mes/semana/día/lista y calendarios múltiples;
4. feriados, recurrencias, drag and drop y reprogramación;
5. dos proyectos demostrativos completos y matriz final de calidad.

Cada ciclo reutilizará las entidades de este incremento y deberá mantener el flujo completo:

```text
Proyecto → APU → Presupuesto → Cronograma → Ejecución → Control → Reporte
```
