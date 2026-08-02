# Arquiplanet Costos

Primera demo local para proyectos de arquitectura y construcción en Cuenca, Ecuador. Permite registrar bancos de recursos y precios, crear APUs versionados, elaborar presupuestos auditables y exportarlos a Excel.

## Principios de cálculo

- Todo dinero se almacena como entero `BIGINT` en centavos USD.
- Cantidades, coeficientes, desperdicios, rendimientos y tasas usan `NUMERIC(18,6)`.
- Nunca se usa `float` para valores oficiales.
- Cada línea se redondea con `ROUND_HALF_UP` y los totales suman líneas ya redondeadas.
- Los APUs y presupuestos publicados son inmutables; los cambios crean una nueva versión o revisión.
- Las mutaciones, publicaciones, recálculos y exportaciones quedan en el historial con `local-admin`.

## Cómo funciona

Arquiplanet Costos parte de un proyecto, sus unidades y un banco de recursos con historial de precios. Un APU conserva sus componentes y versiones; una partida de presupuesto siempre congela una versión publicada del APU. Los presupuestos y APUs publicados son inmutables: una revisión o copia crea otro registro que conserva el enlace con su origen.

La interfaz no pide códigos técnicos. El usuario escribe nombres y selecciona ubicaciones; la aplicación genera identificadores internos y muestra rótulos sencillos como `Proyecto 01`, `Recurso 03`, `APU 07` y `Presupuesto 02`. Cuenca es la ciudad inicial y el navegador recuerda el último cantón elegido. El Excel es un adaptador de entrada/salida: sus códigos se conservan en `external_references` para trazabilidad, pero no gobiernan el modelo ni aparecen en el trabajo diario.

Las fórmulas de cálculo se expresan sobre valores técnicos `decimal` y se persisten en centavos enteros. Para equipo y mano de obra, el coeficiente efectivo se cuantiza primero a seis decimales:

$$K_{eq/mo}=\operatorname{quantize}_6(Q\times R,\mathrm{ROUND\_HALF\_UP})$$

$$C_{eq/mo}=\operatorname{round}_{\mathrm{HALF\_UP}}(T_{cents}\times K_{eq/mo}\times(1+D))$$

Para materiales y transporte, el coeficiente efectivo es la cantidad de entrada y se aplica directamente el precio congelado en centavos y el desperdicio:

$$C_{mat/trans}=\operatorname{round}_{\mathrm{HALF\_UP}}(P_{cents}\times Q\times(1+D))$$

$$PU=C_{directo}+\operatorname{round}(C_{directo}\times i)+C_{otros}$$

$$PT=\operatorname{round}(Q_{partida}\times PU)$$

Aquí `Q` es la cantidad de entrada, `R` el rendimiento, `D` la tasa de desperdicio y `T_cents`/`P_cents` el precio del recurso congelado en centavos. `quantize_6` aplica `ROUND_HALF_UP` a seis decimales antes de calcular el componente; todo `round` monetario también usa `ROUND_HALF_UP`. `i` es la tasa indirecta. El calculador redondea cada componente y cada partida antes de sumar. Una partida solo puede referenciar una versión de APU `published`, y las revisiones/copias preservan sus enlaces de origen (`source_apu_id` y `previous_budget_id`).

## Esquema de base de datos

```mermaid
erDiagram
    projects {
        uuid id PK
        int display_number
        uuid canton_id FK
        uuid parish_id FK
        string name
        decimal default_indirect_rate
        decimal default_tax_rate
        string status
    }
    countries {
        uuid id PK
        string iso_code UK
        string name
    }
    provinces {
        uuid id PK
        uuid country_id FK
        string name
    }
    cantons {
        uuid id PK
        uuid province_id FK
        string name
    }
    parishes {
        uuid id PK
        uuid canton_id FK
        string name
    }
    work_classifications {
        uuid id PK
        string key UK
        string name UK
        int sort_order UK
    }
    units {
        uuid id PK
        string code
        string symbol
        string dimension
    }
    resources {
        uuid id PK
        int display_number
        uuid unit_id FK
        string name
        string category
    }
    resource_prices {
        uuid id PK
        uuid resource_id FK
        uuid country_id FK
        uuid province_id FK
        uuid canton_id FK
        uuid parish_id FK
        bigint amount_cents
        decimal tax_rate
        date valid_from
        date valid_to
    }
    apus {
        uuid id PK
        int display_number
        uuid output_unit_id FK
        uuid project_id FK
        uuid source_apu_id FK
        uuid work_classification_id FK
        string scope
    }
    apu_versions {
        uuid id PK
        uuid apu_id FK
        int version_number
        string status
        bigint direct_cost_cents
        decimal indirect_rate
        bigint other_indirect_cents
        bigint unit_price_cents
    }
    apu_components {
        uuid id PK
        uuid apu_version_id FK
        uuid resource_id FK
        uuid resource_price_id FK
        decimal input_quantity
        decimal consumption_coefficient
        decimal waste_rate
        decimal performance
        bigint unit_price_cents
        bigint subtotal_cents
    }
    budgets {
        uuid id PK
        int display_number
        uuid project_id FK
        uuid previous_budget_id FK
        int revision_number
        string status
        bigint direct_total_cents
        bigint adjustment_total_cents
        bigint total_cents
    }
    budget_sections {
        uuid id PK
        uuid budget_id FK
        uuid parent_id FK
        uuid work_classification_id FK
    }
    budget_items {
        uuid id PK
        uuid section_id FK
        uuid unit_id FK
        uuid apu_version_id FK
        decimal quantity
        bigint unit_price_cents
        bigint subtotal_cents
    }
    budget_adjustments {
        uuid id PK
        uuid budget_id FK
        string cost_type
        string kind
        decimal rate
        bigint fixed_cents
        bigint amount_cents
    }
    audit_events {
        uuid id PK
        string entity_type
        uuid entity_id
        string action
        uuid correlation_id
    }
    external_references {
        uuid id PK
        string entity_type
        uuid entity_id
        string system
        string external_id
        json details
    }
    classification_references {
        uuid id PK
        string entity_type
        uuid entity_id
        string system
        string code
    }
    quantity_measurements {
        uuid id PK
        uuid project_id FK
        uuid unit_id FK
        string entity_type
        uuid entity_id
        decimal value
    }
    code_counters {
        string namespace PK
        int next_value
    }

    countries ||--o{ provinces : "country_id"
    provinces ||--o{ cantons : "province_id"
    cantons ||--o{ parishes : "canton_id"
    cantons ||--o{ projects : "canton_id"
    parishes o|--o{ projects : "parish_id"
    countries o|--o{ resource_prices : "country_id"
    provinces o|--o{ resource_prices : "province_id"
    cantons o|--o{ resource_prices : "canton_id"
    parishes o|--o{ resource_prices : "parish_id"
    units ||--o{ resources : "unit_id"
    resources ||--o{ resource_prices : "resource_id"
    units ||--o{ apus : "output_unit_id"
    projects o|--o{ apus : "project_id"
    work_classifications ||--o{ apus : "work_classification_id"
    apus o|--o{ apus : "source_apu_id"
    apus ||--o{ apu_versions : "apu_id"
    apu_versions ||--o{ apu_components : "apu_version_id"
    resources ||--o{ apu_components : "resource_id"
    resource_prices ||--o{ apu_components : "resource_price_id"
    projects ||--o{ budgets : "project_id"
    budgets o|--o{ budgets : "previous_budget_id"
    budgets ||--o{ budget_sections : "budget_id"
    work_classifications ||--o{ budget_sections : "work_classification_id"
    budget_sections o|--o{ budget_sections : "parent_id"
    budget_sections ||--o{ budget_items : "section_id"
    units ||--o{ budget_items : "unit_id"
    apu_versions ||--o{ budget_items : "apu_version_id"
    budgets ||--o{ budget_adjustments : "budget_id"
    projects ||--o{ quantity_measurements : "project_id"
    units ||--o{ quantity_measurements : "unit_id"
```

Las tablas operativas están normalizadas hasta 3FN: país, provincia, cantón, parroquia y clasificación se guardan una vez en catálogos y se referencian por clave foránea. En un precio se exige exactamente un nivel de ubicación (`country_id`, `province_id`, `canton_id` o `parish_id`), evitando textos repetidos o ubicaciones contradictorias. Las claves `code` que aún existen en el almacenamiento son identificadores internos o referencias de interoperabilidad y la API pública resuelve las clasificaciones mediante el catálogo normalizado.

Al eliminar un proyecto, PostgreSQL borra en cascada sus presupuestos, rubros, partidas, ajustes, APUs propios, versiones, componentes y mediciones. No borra unidades, recursos, precios ni APUs generales porque son bancos compartidos. Si una copia apuntaba a un APU de origen o una revisión anterior, ese enlace se pone en `NULL` cuando corresponde para no dejar claves foráneas rotas. El evento de auditoría de la eliminación se conserva.

`audit_events`, `external_references` y `classification_references` son polimórficas mediante `entity_type + entity_id`; por diseño no tienen una clave foránea de base de datos hacia una sola tabla de dominio. `quantity_measurements` usa ese mismo par polimórfico además de sus FK de proyecto y unidad.

Para cada partida importada, la columna JSON `external_references.details` preserva `source_unit_price` como cadena decimal exacta del libro —puede contener subcentavos— y guarda `source_line_total_cents`, `normalized_unit_price_cents`, `normalized_line_total_cents` y `variance_cents` como enteros JSON expresados en centavos. Esos nombres son claves dentro del documento JSON, no columnas SQL ni declaraciones `BIGINT`; el precio fuente subcentavo sirve de trazabilidad y el dinero oficial del dominio son exclusivamente los centavos enteros normalizados.

## Diagrama de clases

```mermaid
classDiagram
    class Project {
        +display_number
        +name
        +canton_id
        +parish_id
        +default_indirect_rate
        +default_tax_rate
    }
    class Unit {
        +code
        +symbol
        +dimension
    }
    class Resource {
        +display_number
        +name
        +category
        +unit_id
    }
    class ResourcePrice {
        +amount_cents
        +valid_from
        +valid_to
    }
    class Apu {
        +display_number
        +work_classification_id
        +scope
        +source_apu_id
    }
    class ApuVersion {
        +version_number
        +status
        +unit_price_cents
    }
    class ApuComponent {
        +consumption_coefficient
        +waste_rate
        +subtotal_cents
    }
    class Budget {
        +display_number
        +revision_number
        +status
        +total_cents
    }
    class BudgetSection {
        +work_classification_id
        +parent_id
    }
    class BudgetItem {
        +quantity
        +unit_price_cents
        +subtotal_cents
    }
    class BudgetAdjustment {
        +cost_type
        +rate
        +amount_cents
    }
    class AuditEvent {
        +entity_type
        +entity_id
        +action
        +correlation_id
    }
    class Canton {
        +name
        +province_id
    }
    class Parish {
        +name
        +canton_id
    }
    class WorkClassification {
        +key
        +name
        +sort_order
    }
    class costs_calculator["costs.calculator"] {
        <<module>>
        +effective_coefficient()
        +component_total()
        +percentage_total()
        +item_total()
    }
    class imports_reference_budget["imports.reference_budget"] {
        <<module>>
        +parse_reference_budget()
        +import_reference_budget()
    }
    class apus_export["apus.export"] {
        <<module>>
        +build_selected_apu_workbook()
    }
    class budgets_export["budgets.export"] {
        <<module>>
        +build_budget_workbook()
    }
    class core_audit["core.audit"] {
        <<module>>
        +write_audit_event()
    }

    Project "0..1" <-- "0..*" Apu : project_id
    Canton "1" <-- "0..*" Project
    Parish "0..1" <-- "0..*" Project
    WorkClassification "1" <-- "0..*" Apu
    WorkClassification "1" <-- "0..*" BudgetSection
    Project "1" o-- "0..*" Budget
    Unit "1" <-- "0..*" Resource
    Unit "1" <-- "0..*" Apu : output
    Unit "1" <-- "0..*" BudgetItem
    Resource "1" *-- "0..*" ResourcePrice
    Apu "1" *-- "1..*" ApuVersion
    Apu "0..1" <-- "0..*" Apu : source
    ApuVersion "1" *-- "0..*" ApuComponent
    Resource "1" <-- "0..*" ApuComponent
    ResourcePrice "1" <-- "0..*" ApuComponent
    Budget "1" *-- "0..*" BudgetSection
    Budget "1" *-- "0..*" BudgetAdjustment
    Budget "0..1" <-- "0..*" Budget : previous
    BudgetSection "1" *-- "0..*" BudgetItem
    BudgetSection "0..1" <-- "0..*" BudgetSection : parent
    ApuVersion "1" <-- "0..*" BudgetItem : published version
    imports_reference_budget ..> Budget : creates/reuses
    apus_export ..> ApuVersion : reads
    budgets_export ..> Budget : reads
    core_audit ..> AuditEvent : creates
```

Los estereotipos `<<module>>` representan módulos Python reales, no clases de servicio: `costs.calculator` expone funciones puras sobre `int` y `Decimal` (`effective_coefficient()`, `component_total()`, `percentage_total()` e `item_total()`) y no importa ni modifica modelos. `apus.service` invoca esas funciones y después actualiza `ApuVersion`/sus componentes; `budgets.service` las invoca y después actualiza `Budget`/sus partidas y ajustes. `imports.reference_budget` expone `parse_reference_budget()` e `import_reference_budget()`; `apus.export` construye libros con `build_selected_apu_workbook()`; `budgets.export` usa `build_budget_workbook()`; y `core.audit.write_audit_event()` crea entidades `AuditEvent`.

## Casos de uso

```mermaid
flowchart LR
    actor[Arquitecto / Usuario local]
    subgraph config[Configuración]
        project[Crear proyecto]
        units[Registrar unidades]
        resources[Registrar recursos]
        prices[Registrar historial de precios]
    end
    subgraph costs[Costos y APUs]
        apu[Crear, versionar y publicar APU]
        copy[Copiar APU selectivamente al proyecto]
        deleteproject[Eliminar una obra y sus datos propios]
        classification[Clasificar rubros]
        audit[Consultar historial y trazabilidad]
    end
    subgraph budget[Presupuesto y salida]
        createbudget[Crear presupuesto, capítulos y partidas]
        summary[Revisar resumen de costos]
        import[Importar presupuesto Excel de referencia]
        exportapu[Exportar APUs seleccionados a Excel]
        exportbudget[Exportar presupuesto a Excel]
    end
    actor --> project & units & resources & prices
    actor --> apu & copy & deleteproject & classification & audit
    actor --> createbudget & summary & import & exportapu & exportbudget
    resources --> prices
    prices --> apu
    apu --> createbudget
    classification --> createbudget
    import --> createbudget
```

## Diagramas de secuencia

### Flujo operativo

```mermaid
sequenceDiagram
    actor Usuario as Arquitecto / usuario local
    participant React
    participant API as FastAPI
    participant DB as PostgreSQL
    Usuario->>React: registra recurso y precio
    React->>API: POST /api/v1/resources y /api/v1/resources/{resource_id}/prices
    API->>DB: guarda Resource, ResourcePrice y AuditEvent
    Usuario->>React: crea APU borrador
    React->>API: POST /api/v1/apus
    API-->>React: ApuDetail.id y ApuDetail.versions[].id (draft)
    Usuario->>React: añade componente
    React->>API: POST /api/v1/apus/{apu_id}/versions/{version_id}/components
    API->>API: calcula componentes, indirectos y PU
    API->>DB: guarda ApuVersion y ApuComponent
    React->>API: POST /api/v1/apus/{apu_id}/versions/{version_id}/publish
    API->>DB: valida, publica e inmoviliza la versión
    Usuario->>React: crea presupuesto, capítulo y partida clasificada
    React->>API: POST /api/v1/budgets
    React->>API: POST /api/v1/budgets/{budget_id}/sections
    React->>API: POST /api/v1/budgets/{budget_id}/sections/{section_id}/items
    API->>DB: exige ApuVersion published y guarda BudgetItem
    React->>API: POST /api/v1/budgets/{budget_id}/publish
    React->>API: GET /api/v1/budgets/{budget_id}/summary
    API->>DB: recalcula, publica Budget y lee totales
    React->>API: POST /api/v1/apus/export.xlsx
    React->>API: GET /api/v1/budgets/{budget_id}/export.xlsx
    API->>DB: lee datos congelados y registra AuditEvent
    API-->>React: archivo Excel
```

### Eliminación segura de un proyecto

```mermaid
sequenceDiagram
    actor Usuario
    participant React
    participant API as FastAPI
    participant DB as PostgreSQL
    Usuario->>React: Eliminar proyecto
    React-->>Usuario: confirma presupuestos y APUs propios afectados
    Usuario->>React: confirma eliminación
    React->>API: DELETE /api/v1/projects/{project_id}
    API->>DB: registra AuditEvent de eliminación
    API->>DB: DELETE Project
    DB->>DB: CASCADE a budgets, sections, items, adjustments y APUs propios
    DB->>DB: conserva resources, resource_prices y APUs generales
    API-->>React: 204 No Content
    React-->>Usuario: proyecto retirado de la lista
```

### Importación del Excel de referencia

```mermaid
sequenceDiagram
    actor Usuario as Arquitecto / usuario local
    participant Importer as imports.reference_budget
    participant Formula as Libro formulas
    participant Cache as Libro valores cacheados
    participant DB as PostgreSQL
    Usuario->>Importer: importar XLSX y proyecto
    Importer->>Formula: lee formulas
    Importer->>Cache: lee valores cacheados
    Importer->>Importer: reconcilia secciones, 85 partidas y totales
    Importer->>Importer: normaliza importes a centavos enteros
    Importer->>DB: busca ExternalReference por clave idempotente
    alt presupuesto ya importado
        DB-->>Importer: reutiliza Budget existente
    else nueva importacion valida
        Importer->>DB: crea Budget publicado, 9 secciones y 85 partidas enlazadas
        Importer->>DB: guarda APU publicado auxiliar si falta detalle
        Importer->>DB: guarda details JSON: decimal fuente exacto y enteros en centavos normalizados/variación
    end
    Importer-->>Usuario: presupuesto reutilizado o importado
```

## Arranque con Docker

Requisitos: Docker Desktop con Compose v2 y puertos 5173/8000 disponibles.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Abrir:

- Aplicación: <http://localhost:5173>
- Documentación API: <http://localhost:8000/docs>
- Salud API: <http://localhost:8000/health>

Con `SEED_DEMO=true` se crea una sola vez el caso `Casa Bellavista`: dos unidades, un recurso con precio de Cuenca, un APU publicado y un presupuesto publicado. El sembrado es idempotente y no duplica registros al reiniciar.

### Importar el presupuesto Excel de referencia

El importador lee el libro en modo fórmula y en modo de valores cacheados, conserva el archivo fuente sin cambios y reconcilia las 85 partidas, las nueve secciones oficiales, el subtotal y el ajuste del 15 % antes de escribir en la base. Las partidas sin un APU detallado se enlazan a un APU general auxiliar, publicado y marcado como referencia solo-precio. Repetir el comando con el mismo nombre de archivo, fecha fuente y proyecto devuelve el presupuesto ya importado.

El libro original contiene precios unitarios con fracciones menores a un centavo. Como Arquiplanet almacena todo importe monetario en centavos enteros, cada subtotal persistido se recalcula con el precio unitario redondeado y la cantidad técnica de seis decimales. El valor original, el valor normalizado y su diferencia quedan registrados por partida en `external_references`, de modo que los recálculos futuros sean estables y la conversión nunca sea silenciosa.

Con la base migrada, ejecute desde `backend`:

```powershell
python -m app.imports.reference_budget "C:\ruta\PRESUPUESTO.xlsx" "UUID-DEL-PROYECTO"
```

También puede integrarlo al sembrado local:

```powershell
$env:SEED_DEMO = "true"
$env:REFERENCE_BUDGET_XLSX = "C:\ruta\PRESUPUESTO.xlsx"
python -m app.core.seed
```

Los errores de fórmula o diferencias mayores a un centavo detienen la importación e indican la celda fuente. La fila del libro que no contiene cantidad se conserva con cantidad cero y deja un diagnóstico en la referencia externa del presupuesto.

Para detener sin borrar datos:

```powershell
docker compose down
```

Para borrar también la base local (operación destructiva):

```powershell
docker compose down --volumes
```

## Desarrollo sin contenedores

Backend (Python 3.12–3.14 y PostgreSQL disponible):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend (Node 22 o superior):

```powershell
cd frontend
npm ci
npm run dev
```

## Verificación

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app

cd ..\frontend
npm test -- --run
npm run build
npm run e2e
```

## Migraciones y respaldo

Crear una migración después de cambiar modelos:

```powershell
cd backend
alembic revision --autogenerate -m "descripcion"
alembic upgrade head
```

Respaldar la base del volumen:

```powershell
docker compose exec -T db pg_dump -U arquiplanet arquiplanet > arquiplanet-backup.sql
```

Restaurar en una base vacía:

```powershell
Get-Content arquiplanet-backup.sql | docker compose exec -T db psql -U arquiplanet arquiplanet
```

## Alcance de esta primera versión

Incluye proyectos, unidades, recursos, historial de precios, APUs, versiones, componentes, presupuestos, rubros, partidas, ajustes, resumen de costos, auditoría y Excel de cinco hojas. El modelo está preparado para referencias BIM, clasificaciones y mediciones, pero la importación directa IFC/Revit, usuarios remotos, cotizaciones automáticas y trabajo multiempresa quedan fuera de esta demo.
