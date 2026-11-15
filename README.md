# Arquiplanet Costos

Aplicación local para proyectos de arquitectura y construcción en Cuenca y Azuay. Permite mantener bancos de recursos y precios, crear APUs versionados, elaborar presupuestos auditables, controlar existencias, planificar con calendarios, registrar la ejecución real, resguardar archivos de cada obra y analizar costo, plazo y productividad.

> **Alcance de seguridad:** esta entrega está pensada para una sola computadora. Docker publica la interfaz y la API únicamente en `127.0.0.1`; no debe exponerse en Internet ni cambiarse a una interfaz de red sin añadir autenticación, autorización por proyecto y endurecimiento específico de despliegue.

## Inicio rápido

1. Inicia Docker Desktop.
2. Ejecuta `INICIAR-DEMO.bat` desde esta carpeta.
3. Espera a que aparezca `Demo lista` y abre <http://localhost:5173>.

El iniciador crea `.env` desde el ejemplo cuando hace falta, construye los contenedores, aplica las migraciones, espera los healthchecks y abre la interfaz. Al detener la demo se conservan tanto el volumen de PostgreSQL como el volumen privado de archivos de los proyectos.

## Flujo del arquitecto

```text
Proyecto → Recursos y precios → APU → Presupuesto publicado
         → Archivos del proyecto → planos, BIM, reportes y entregables
         → Bodega → Cronograma y línea base → Parte diario
         → Calendario real/pronóstico → Analítica y curva S → Excel
```

1. **Proyecto:** crea una ficha en cuatro pasos: proyecto y cliente, ubicación, características y estructura inicial. Paccha, Cuenca, es la ubicación inicial; después se recuerda la última parroquia usada.
2. **Recursos y precios:** registra materiales, mano de obra, equipo y transporte. Si la unidad es kg, escribe directamente el precio por kilogramo. Esta versión no convierte automáticamente el precio de sacos de 20 kg o 50 kg.
3. **APU:** selecciona componentes, cantidades, rendimiento y desperdicio; el sistema congela el precio usado y calcula el precio unitario.
4. **Presupuesto:** organiza partidas por capítulos, usa versiones publicadas de APU y muestra el resumen de costos.
5. **Almacén:** consulta existencias generales, por obra o por bodega y registra entradas, transferencias, consumos y devoluciones.
6. **Cronograma:** elige las partidas publicadas que conviene planificar, define rendimientos y dependencias, guarda una línea base y controla avance, restricciones y PPC.
7. **Ejecución:** registra un parte diario guiado con cantidades, horas, cuadrilla, clima y costos no materiales. Los materiales llegan del kardex de Almacén.
8. **Analítica:** compara plan, línea base y realidad mediante curva S, PV, EV, AC, SPI, CPI, EAC, PPC, rendimiento y alertas explicables.
9. **Archivos:** dentro de una obra abre **Archivos** para guardar planos, modelos, PDFs, fotos y documentos de respaldo; elige una categoría, carpeta y archivo sin ver rutas internas ni códigos de almacenamiento.
10. **Salida:** exporta los documentos oficiales disponibles sin depender del Excel de ejemplo.

## Arquitectura modular y criterio de POO

Arquiplanet usa un **monolito modular**: todos los módulos se despliegan juntos, pero cada uno conserva sus rutas, contratos, reglas, modelos y pruebas. Es la opción adecuada para esta etapa porque mantiene transacciones fuertes entre presupuesto, inventario y cronograma sin asumir la complejidad operativa de microservicios. Un módulo podrá separarse en el futuro si el uso real lo exige.

La POO se usa de forma selectiva: las entidades SQLAlchemy representan identidad y ciclo de vida; los modelos Pydantic son contratos de entrada y salida; y las `dataclass` inmutables representan valores del cálculo CPM. Las transacciones viven en servicios funcionales y los cálculos exactos permanecen como funciones puras sobre `int`, `Decimal` y `date`. Así se evita una jerarquía de clases innecesaria y los resultados monetarios, de inventario, CPM y PPC son deterministas y fáciles de probar.

Dentro de cada módulo, la dirección normal es `router → service → repository/models`; `schemas` valida el borde HTTP y los calculadores no importan ORM. Esta estructura permite ampliar un dominio sin convertir el proyecto en un único archivo ni obligar a desplegar microservicios antes de necesitarlos.

| Módulo | Es dueño de | Regla principal |
|---|---|---|
| `projects` | obras, unidades, alta atómica y tablero derivado | una obra activa gobierna el alcance |
| `clients` | personas y empresas reutilizables | identificación única; archivo lógico y auditoría |
| `templates` | tipos de proyecto y plantillas de rubros | solo estructura: nunca copia cantidades, APU ni precios |
| `resources` | recursos e historial de precios | el precio conserva fuente y vigencia |
| `apus` | APU, versiones y componentes congelados | publicar vuelve inmutable la versión |
| `budgets` | capítulos, partidas, ajustes y revisiones | cada partida usa una versión publicada |
| `inventory` | bodegas, documentos y movimientos | saldo derivado de un libro publicado |
| `schedules` | calendario, CPM, línea base, avance y Last Planner | línea base inmutable, avance append-only y compromisos auditados |
| `execution` | partes diarios, cantidades, horas y costos no materiales | borrador editable; publicación inmutable; corrección enlazada al original |
| `analytics` | curva S, valor ganado, productividad, alertas y comparación | solo lectura; fórmulas puras; falta de datos nunca se convierte en cero |
| `documents` | categorías, carpetas, archivos, revisiones, etiquetas y papelera | metadatos por obra en PostgreSQL; bytes opacos en volumen privado |
| `costs` | fórmulas de dinero exacto | funciones puras, sin acceso a base |
| `locations` | países, provincias, cantones y parroquias | catálogo territorial compartido, Cuenca/Azuay primero |
| `imports` | adaptadores para fuentes de referencia | traduce datos externos sin contaminar el dominio |
| `core` | base, errores, auditoría y códigos internos | infraestructura compartida mínima |

```mermaid
flowchart LR
    U["Arquitecto"] --> NGINX["Nginx<br/>sirve la SPA y enruta /api"]
    NGINX --> WEB["React / Vite<br/>interfaz por módulos"]
    NGINX --> API["FastAPI<br/>monolito modular"]
    subgraph MOD["Módulos de dominio"]
        PRJ["projects"]
        CLI["clients"]
        TPL["templates"]
        LOC["locations"]
        RES["resources"]
        APU["apus"]
        BUD["budgets"]
        INV["inventory"]
        SCH["schedules"]
        EXE["execution"]
        ANA["analytics<br/>solo lectura"]
        DOC["documents<br/>bóveda por obra"]
        COST["costs<br/>funciones puras"]
        IMP["imports<br/>adaptadores"]
    end
    API --> PRJ & CLI & TPL & LOC & RES & APU & BUD & INV & SCH & EXE & ANA & DOC
    PRJ --> CLI & TPL & LOC
    TPL -. "rubros vacíos" .-> BUD
    APU --> COST
    BUD --> COST
    IMP --> RES & APU & BUD
    INV -. "partidas consumidas" .-> BUD
    SCH -. "partidas seleccionadas" .-> BUD
    EXE --> SCH
    EXE -. "costos materiales publicados" .-> INV
    ANA -. "lee, no modifica" .-> BUD & INV & SCH & EXE
    PRJ & CLI & TPL & LOC & RES & APU & BUD & INV & SCH & EXE & DOC --> DB[("PostgreSQL<br/>FK, catálogos normalizados<br/>y snapshots auditables")]
    DOC --> FILES[("Volumen Docker privado<br/>bytes de archivos")]
    XLSX_REF["XLSX de referencia"] --> IMP
    BUD --> XLSX["XLSX"]
    APU --> XLSX
```

Cada módulo mantiene `models`, `schemas`, `repository`, `service` y `router` cuando los necesita; el frontend repite la separación bajo `src/modules`. `core` contiene infraestructura compartida y `costs` solo reglas matemáticas reutilizables. Los casos de uso que atraviesan varios dominios se coordinan en la capa de servicios y son el punto natural para extraer una fachada de aplicación si el sistema crece; no se duplican proyectos, partidas ni recursos para “simplificar”.

Los listados de cronogramas se consultan por lotes, con `limit=50` por defecto, máximo 100 y `offset`; cargar más cronogramas no multiplica las consultas por cada historial. Esta es una frontera HTTP paginable sin dividir prematuramente el despliegue.

### Alta profesional de una obra

El botón **Nuevo proyecto** abre una ficha guiada que no escribe nada hasta la confirmación final:

1. Escribe el nombre y responsable; selecciona un cliente existente o registra uno nuevo dentro de la misma operación.
2. Confirma Paccha o busca cualquier parroquia activa del catálogo oficial nacional. El navegador recuerda la última ubicación usada.
3. Elige el tipo de proyecto y, si se conocen, registra área, plantas e inicio tentativo. Las cantidades viajan como texto decimal fijo.
4. Elige una plantilla compatible o **Sin plantilla**. Una plantilla crea solo capítulos vacíos; el usuario selecciona después los APU apropiados.

`POST /api/v1/projects/onboard` coordina una sola transacción: cliente nuevo, proyecto, calendario predeterminado de lunes a sábado y presupuesto borrador. Si cualquier validación o inserción falla, PostgreSQL revierte todo, incluidos contadores y eventos pendientes. Los proyectos antiguos sin cliente, tipo o parroquia siguen siendo consultables y muestran **Perfil pendiente**.

Al abrir una obra, `GET /api/v1/projects/{project_id}/dashboard?as_of=AAAA-MM-DD` compone datos reales de presupuesto, cronograma, ejecución y analítica sin escribir ni recalcular en React. **N/D** significa que falta una fuente autoritativa; nunca se sustituye ausencia por cero. Cada N/D incluye la siguiente acción: crear presupuesto, crear cronograma o guardar línea base.

### Catálogo territorial DPA 2026

La migración `0009_project_foundation` crea la estructura normalizada y el arranque ejecuta un importador local, versionado e idempotente aun cuando `SEED_DEMO=false`. No existe una dependencia de red en tiempo de ejecución. `backend/app/locations/data/dpa_2026.csv` contiene 25 provincias/zonas, 223 cantones/zonas cantonales y 1.318 parroquias o cabeceras activas; Paccha usa el código `010160`.

Fuentes y verificación: INEC, *Clasificador Geográfico Estadístico 2026* (actualizado al 31-12-2025), y Ministerio de Gobierno, *Organización Territorial del Estado 2026*. Las URL, licencia, fecha, SHA-256 de cada fuente y SHA-256 del CSV transformado constan en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Para actualizarlo se descargan nuevas publicaciones oficiales, se verifican sus sumas, se regenera el CSV, se cambia la versión del importador y se ejecutan las pruebas de conteos, prefijos DPA, Paccha e idempotencia antes de desplegar.

## Principios de cálculo

- Todo dinero se almacena como entero `BIGINT` en centavos USD. El contrato oficial limita cada valor a `0..9 007 199 254 740 991` centavos para conservar exactamente cada centavo también en clientes JavaScript.
- Cantidades, coeficientes, desperdicios, rendimientos y tasas usan `NUMERIC(18,6)`.
- Nunca se usa `float` para valores oficiales.
- Cada línea se redondea con `ROUND_HALF_UP` y los totales suman líneas ya redondeadas.
- Los APUs y presupuestos publicados son inmutables; los cambios crean una nueva versión o revisión.
- El inventario se obtiene sumando movimientos firmados publicados; no existe una columna de saldo que pueda desincronizarse.
- Un recurso o una bodega con saldo publicado distinto de cero no se puede archivar; primero debe consumirse, transferirse o revertirse su movimiento.
- Las transferencias siempre tienen una salida y una entrada iguales dentro del mismo documento atómico.
- El cronograma usa `DATE`, días laborables enteros y cantidades `Decimal`; si falta rendimiento muestra **Falta duración** y no inventa días desde el costo.
- Las líneas base, los avances y los planes semanales bloqueados conservan su historial.
- Las mutaciones, publicaciones, recálculos y exportaciones quedan en el historial con `local-admin`.

## Cómo funciona

Arquiplanet Costos parte de un proyecto, sus unidades y un banco de recursos con historial de precios. Un APU conserva sus componentes y versiones; una partida de presupuesto siempre congela una versión publicada del APU. El almacén registra el movimiento físico sin convertir el precio en saldo, y el cronograma se genera únicamente desde partidas publicadas que el usuario elige. Los documentos oficiales, líneas base y registros publicados son inmutables: una revisión, reversión o corrección crea otro registro que conserva el enlace con su origen.

La interfaz no pide códigos técnicos. El usuario escribe nombres y selecciona ubicaciones; la aplicación genera identificadores internos y muestra rótulos sencillos como `Proyecto 01`, `Recurso 03`, `APU 07` y `Presupuesto 02`. Paccha es la parroquia inicial y el navegador recuerda la última ubicación elegida. El Excel es un adaptador de entrada/salida: sus códigos se conservan en `external_references` para trazabilidad, pero no gobiernan el modelo ni aparecen en el trabajo diario.

Las fórmulas de cálculo se expresan sobre valores técnicos `decimal` y se persisten en centavos enteros. Para equipo y mano de obra, el coeficiente efectivo se cuantiza primero a seis decimales:

$$K_{eq/mo}=\operatorname{quantize}_6(Q\times R,\mathrm{ROUND\_HALF\_UP})$$

$$C_{eq/mo}=\operatorname{round}_{\mathrm{HALF\_UP}}(T_{cents}\times K_{eq/mo}\times(1+D))$$

Para materiales y transporte, el coeficiente efectivo es la cantidad de entrada y se aplica directamente el precio congelado en centavos y el desperdicio:

$$C_{mat/trans}=\operatorname{round}_{\mathrm{HALF\_UP}}(P_{cents}\times Q\times(1+D))$$

$$PU=C_{directo}+\operatorname{round}(C_{directo}\times i)+C_{otros}$$

$$PT=\operatorname{round}(Q_{partida}\times PU)$$

Aquí `Q` es la cantidad de entrada, `R` el rendimiento, `D` la tasa de desperdicio y `T_cents`/`P_cents` el precio del recurso congelado en centavos. `quantize_6` aplica `ROUND_HALF_UP` a seis decimales antes de calcular el componente; todo `round` monetario también usa `ROUND_HALF_UP`. `i` es la tasa indirecta. El calculador redondea cada componente y cada partida antes de sumar. Una partida solo puede referenciar una versión de APU `published`, y las revisiones/copias preservan sus enlaces de origen (`source_apu_id` y `previous_budget_id`).

La existencia de un recurso se deriva del libro publicado:

$$S_{bodega,recurso}=\sum_{m\in publicados} \Delta Q_m$$

Una transferencia exige, dentro del mismo documento, $\sum \Delta Q_m=0$. Un consumo no puede dejar $S_{bodega,recurso}<0$ y nunca modifica el precio histórico del banco.

La duración propuesta de una actividad es:

$$D_{días}=\left\lceil\frac{Q_{planificada}}{R_{diario}\times N_{cuadrillas}}\right\rceil$$

Si $R_{diario}$ no existe, `duration_days` queda en `NULL` y la interfaz muestra **Falta duración**. El Porcentaje de Plan Cumplido usa exclusivamente compromisos válidos de planes bloqueados:

$$PPC=\operatorname{round}_{2}\left(100\times\frac{C_{completados}}{C_{completados}+C_{no\ completados}}\right)$$

## Archivos por proyecto

Cada obra tiene su propia bóveda local: entra por **Proyecto → Archivos**. Allí se puede elegir una de las categorías iniciales —CAD, BIM, costos, informes, legal, levantamiento, multimedia, cronograma, entregables u otros—, crear carpetas y cargar planos, modelos, PDFs, fotos o archivos de apoyo. Las búsquedas y descargas siempre se delimitan por la obra abierta.

Un archivo conserva una identidad lógica y un historial de revisiones inmutables. Si se carga el mismo nombre normalizado en la misma ubicación con contenido diferente, se agrega una revisión; si SHA-256 y tamaño coinciden con la revisión vigente, no se duplica. Las etiquetas, el cambio de categoría, el movimiento y el renombre usan versión de fila para evitar que una edición silenciosa reemplace el trabajo de otra operación local.

La vista previa solo admite PDF, PNG/JPEG/WebP/GIF y texto UTF-8 validado. Los formatos técnicos como DWG o RVT se descargan, pero no se intentan renderizar en el navegador. También se puede descargar un archivo, una revisión anterior, una selección de archivos/carpetas o toda la obra como ZIP; el ZIP contiene un manifiesto con revisiones, tamaños y hashes. Para proteger el equipo local, un ZIP admite como máximo 2.000 elementos seleccionados, 5.000 revisiones y 8 GiB totales.

La papelera conserva metadatos y bytes al menos durante 30 días configurables (`DOCUMENT_TRASH_RETENTION_DAYS`). Restaurar conserva el nombre cuando no hay conflicto; después de ese plazo se habilita la purga manual, pero no existe borrado automático. Una obra archivada permite consulta, preview y descarga, pero no cargar, mover, editar, restaurar ni enviar elementos a la papelera.

### Dónde se guardan los datos

PostgreSQL guarda exclusivamente el catálogo y la trazabilidad: categorías, carpetas, documentos, etiquetas, revisiones, SHA-256, tamaños, fechas y auditoría. Los bytes de DWG, RVT, PDF, imágenes y ZIP **no** se guardan en PostgreSQL: viven en el volumen Docker privado `project_files_data`, montado como `/data/project-files` dentro del backend. Las claves son UUID opacos generados por el servidor; nunca se devuelven rutas del host, del contenedor ni `storage_key` por la API.

El límite predeterminado por archivo es 2 GiB (`DOCUMENT_MAX_FILE_BYTES=2147483648`) y se controla al leer el stream, no solo por encabezado HTTP. Se bloquean nombres de ruta, extensiones ejecutables o de script y formatos de vista previa activos. La verificación del contenido decide si se puede previsualizar; el MIME entregado por el navegador no es suficiente.

### Respaldo y evolución del almacenamiento

Un respaldo útil siempre incluye **la base PostgreSQL y `project_files_data`**. Copiar solo la base deja el catálogo de planos y modelos, pero no sus bytes, por lo que no permite restaurar la obra. Usa los scripts coordinados ya incluidos:

```powershell
.\scripts\backup-local.ps1 -OutputDirectory "C:\Respaldos\Arquiplanet"
.\scripts\restore-local.ps1 -BackupDirectory "C:\Respaldos\Arquiplanet\arquiplanet-backup-20260811-165319"
```

Los scripts verifican el manifiesto y hashes, coordinan una restauración secuencial de PostgreSQL y el volumen, y vuelven a ejecutar `alembic upgrade head`. No es una transacción atómica entre ambos almacenes: conserva el respaldo hasta comprobar la restauración. Al iniciar, el backend reconcilia la cuarentena: restaura bytes todavía referenciados, purga huérfanos y deja cualquier fallo aislado para reintento sin bloquear la aplicación. Para una parada normal usa `DETENER-DEMO.bat` o `docker compose stop`; no borres volúmenes si quieres conservar las obras.

`LocalDocumentStorage` implementa el puerto `DocumentStorage`. Una futura implementación `S3DocumentStorage` puede ocupar ese mismo puerto sin cambiar routers, servicios, modelos ni el dominio; solo cambiará el adaptador que guarda y abre bytes.

## Esquema de base de datos

```mermaid
erDiagram
    projects {
        uuid id PK
        int display_number
        uuid client_id FK
        uuid project_type_id FK
        uuid canton_id FK
        uuid parish_id FK
        string name
        string responsible_name
        decimal approx_area
        int floor_count
        date tentative_start_date
        decimal default_indirect_rate
        decimal default_tax_rate
        string status
    }
    clients {
        uuid id PK
        int display_number
        string name
        string client_type
        string identification UK
        string email
        datetime archived_at
    }
    project_types {
        uuid id PK
        string key UK
        string name
        int sort_order UK
        boolean is_active
    }
    project_templates {
        uuid id PK
        uuid project_type_id FK
        string key UK
        string name
        boolean is_system
        boolean is_active
    }
    project_template_sections {
        uuid id PK
        uuid template_id FK
        uuid work_classification_id FK
        string name_override
        int sort_order
    }
    location_catalog_releases {
        uuid id PK
        string version UK
        date effective_date
        string source_url
        string checksum UK
        datetime imported_at
    }
    countries {
        uuid id PK
        uuid source_release_id FK
        string iso_code UK
        string name
        string official_code UK
    }
    provinces {
        uuid id PK
        uuid country_id FK
        uuid source_release_id FK
        string name
        string official_code UK
    }
    cantons {
        uuid id PK
        uuid province_id FK
        uuid source_release_id FK
        string name
        string official_code UK
    }
    parishes {
        uuid id PK
        uuid canton_id FK
        uuid source_release_id FK
        string name
        string official_code UK
        string parish_type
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
        string inventory_policy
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

    clients o|--o{ projects : "client_id RESTRICT"
    project_types o|--o{ projects : "project_type_id RESTRICT"
    project_types ||--o{ project_templates : "project_type_id"
    project_templates ||--o{ project_template_sections : "template_id CASCADE"
    work_classifications ||--o{ project_template_sections : "work_classification_id"
    location_catalog_releases o|--o{ countries : "source_release_id"
    location_catalog_releases o|--o{ provinces : "source_release_id"
    location_catalog_releases o|--o{ cantons : "source_release_id"
    location_catalog_releases o|--o{ parishes : "source_release_id"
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
    work_classifications o|--o{ apus : "work_classification_id"
    apus o|--o{ apus : "source_apu_id"
    apus ||--o{ apu_versions : "apu_id"
    apu_versions ||--o{ apu_components : "apu_version_id"
    resources ||--o{ apu_components : "resource_id"
    resource_prices ||--o{ apu_components : "resource_price_id"
    projects ||--o{ budgets : "project_id"
    budgets o|--o{ budgets : "previous_budget_id"
    budgets ||--o{ budget_sections : "budget_id"
    work_classifications o|--o{ budget_sections : "work_classification_id"
    budget_sections o|--o{ budget_sections : "parent_id"
    budget_sections ||--o{ budget_items : "section_id"
    units ||--o{ budget_items : "unit_id"
    apu_versions ||--o{ budget_items : "apu_version_id"
    budgets ||--o{ budget_adjustments : "budget_id"
    projects ||--o{ quantity_measurements : "project_id"
    units ||--o{ quantity_measurements : "unit_id"
```

### Bodega e inventario

```mermaid
erDiagram
    projects {
        uuid id PK
        string name
    }
    cantons {
        uuid id PK
        string name
    }
    parishes {
        uuid id PK
        uuid canton_id FK
        string name
    }
    resources {
        uuid id PK
        string name
        string inventory_policy
    }
    budget_items {
        uuid id PK
        uuid section_id FK
        decimal quantity
    }
    warehouses {
        uuid id PK
        int display_number
        uuid canton_id FK
        uuid parish_id FK
        string name
        datetime archived_at
    }
    warehouse_projects {
        uuid warehouse_id PK
        uuid project_id PK
        boolean is_default
    }
    inventory_documents {
        uuid id PK
        int display_number
        uuid project_id FK
        uuid reverses_document_id FK
        string document_type
        string status
        date occurred_on
        datetime posted_at
    }
    inventory_movements {
        uuid id PK
        uuid document_id FK
        uuid warehouse_id FK
        uuid resource_id FK
        uuid budget_item_id FK
        decimal quantity_delta
        bigint unit_cost_cents
        bigint total_cost_cents
    }

    cantons ||--o{ warehouses : "canton_id"
    parishes o|--o{ warehouses : "parish_id"
    warehouses ||--o{ warehouse_projects : "warehouse_id"
    projects ||--o{ warehouse_projects : "project_id"
    projects o|--o{ inventory_documents : "project_id"
    inventory_documents o|--o{ inventory_documents : "reverses_document_id"
    inventory_documents ||--o{ inventory_movements : "document_id"
    warehouses ||--o{ inventory_movements : "warehouse_id"
    resources ||--o{ inventory_movements : "resource_id"
    budget_items o|--o{ inventory_movements : "budget_item_id"
```

El precio del banco (`resource_prices`) y la existencia física son conceptos distintos. Una entrada puede registrar el costo observado, pero el saldo se calcula exclusivamente como $\sum quantity\_delta$ de documentos publicados. `stockable` permite almacenar y consumir, `returnable` representa elementos que deben volver a una bodega y `non_stock` queda fuera del inventario.

### Cronograma, línea base y Last Planner

```mermaid
erDiagram
    projects {
        uuid id PK
        string name
    }
    budgets {
        uuid id PK
        uuid project_id FK
        string status
    }
    budget_items {
        uuid id PK
        uuid section_id FK
        decimal quantity
    }
    work_calendars {
        uuid id PK
        uuid project_id FK
        string name
        decimal hours_per_day
        string timezone
        boolean is_default
    }
    work_calendar_weekdays {
        uuid calendar_id PK
        int weekday PK
        boolean is_working
    }
    work_calendar_exceptions {
        uuid id PK
        uuid calendar_id FK
        date exception_date
        boolean is_working
    }
    schedules {
        uuid id PK
        uuid budget_id FK
        uuid work_calendar_id FK
        string name
        date start_date
        string status
    }
    schedule_activities {
        uuid id PK
        uuid schedule_id FK
        uuid parent_id FK
        string wbs_code
        int duration_days
        decimal planned_quantity
        decimal daily_productivity
        int crews
        date planned_start
        date planned_finish
        int total_float_days
        boolean is_critical
    }
    schedule_activity_budget_items {
        uuid activity_id PK
        uuid budget_item_id PK
        decimal allocated_quantity
    }
    schedule_dependencies {
        uuid id PK
        uuid predecessor_id FK
        uuid successor_id FK
        string dependency_type
        int lag_days
    }
    schedule_baselines {
        uuid id PK
        uuid schedule_id FK
        int number
        string name
    }
    schedule_baseline_activities {
        uuid baseline_id PK
        uuid activity_id PK "identidad copiada, sin FK viva"
        date planned_start
        date planned_finish
        int duration_days
        decimal planned_quantity
    }
    schedule_progress_entries {
        uuid id PK
        uuid activity_id FK
        uuid supersedes_entry_id FK
        date entry_date
        decimal cumulative_quantity
        decimal cumulative_percent
    }
    schedule_constraints {
        uuid id PK
        uuid activity_id FK
        string constraint_type
        date required_by
        string status
        date released_on
    }
    weekly_plans {
        uuid id PK
        uuid schedule_id FK
        date week_start
        string status
        datetime locked_at
    }
    weekly_commitments {
        uuid id PK
        uuid weekly_plan_id FK
        uuid activity_id FK
        decimal committed_quantity
        string status
        string failure_reason
    }

    projects ||--o{ work_calendars : "project_id"
    projects ||--o{ budgets : "project_id"
    work_calendars ||--o{ work_calendar_weekdays : "calendar_id"
    work_calendars ||--o{ work_calendar_exceptions : "calendar_id"
    budgets ||--o| schedules : "budget_id único"
    work_calendars ||--o{ schedules : "work_calendar_id"
    schedules ||--o{ schedule_activities : "schedule_id"
    schedule_activities o|--o{ schedule_activities : "parent_id"
    schedule_activities ||--o{ schedule_activity_budget_items : "activity_id"
    budget_items ||--o{ schedule_activity_budget_items : "budget_item_id"
    schedule_activities ||--o{ schedule_dependencies : "predecessor_id"
    schedule_activities ||--o{ schedule_dependencies : "successor_id"
    schedules ||--o{ schedule_baselines : "schedule_id"
    schedule_baselines ||--o{ schedule_baseline_activities : "baseline_id"
    schedule_activities ||--o{ schedule_progress_entries : "activity_id"
    schedule_progress_entries o|--o| schedule_progress_entries : "supersedes_entry_id"
    schedule_activities ||--o{ schedule_constraints : "activity_id"
    schedules ||--o{ weekly_plans : "schedule_id"
    weekly_plans ||--o{ weekly_commitments : "weekly_plan_id"
    schedule_activities ||--o{ weekly_commitments : "activity_id"
```

El presupuesto sigue siendo dueño de sus partidas y el cronograma solo guarda la asignación normalizada. `schedules.budget_id` es único y el proyecto se obtiene a través del presupuesto; no se repite `project_id`. Las dependencias son filas FK, no listas JSON. Una línea base copia valores planificados inmutables; su `activity_id` es identidad de origen dentro del snapshot y deliberadamente no conserva una FK viva que pudiera borrar la historia. Una corrección de avance añade otro registro mediante `supersedes_entry_id`.

Los catálogos y las relaciones operativas están normalizados: cliente, tipo de proyecto, plantilla, país, provincia, cantón, parroquia y clasificación se guardan una vez y se referencian por clave foránea. Las secciones de plantilla son un puente entre una plantilla y el catálogo de clasificaciones; no repiten precios ni partidas. En un precio se exige exactamente un nivel de ubicación (`country_id`, `province_id`, `canton_id` o `parish_id`), evitando textos repetidos o ubicaciones contradictorias. Las claves `code` que aún existen son identificadores internos o referencias de interoperabilidad.

No se afirma una 3FN estricta para cada columna. Existen desnormalizaciones deliberadas y comprobables: totales monetarios materializados para reproducibilidad, precios congelados de componentes y partidas, copias de línea base, referencias polimórficas `entity_type + entity_id`, detalles externos JSON y algunos campos heredados de clasificación/ubicación conservados durante la transición al catálogo. Estas excepciones priorizan inmutabilidad, auditoría e interoperabilidad y están protegidas por reglas de dominio y pruebas.

Al eliminar un proyecto sin planificación oficial, se borran en cascada sus cronogramas borrador, calendarios, presupuestos, rubros, partidas, ajustes, APUs propios, versiones, componentes y mediciones. También se eliminan documentos de inventario que seguían como borrador y asociaciones `warehouse_projects`. Los documentos de inventario ya publicados o revertidos se conservan como libro histórico y su `project_id` pasa a `NULL`. No se borran clientes, tipos, plantillas, unidades, recursos, precios, bodegas ni APUs generales porque son bancos compartidos. Si una copia apuntaba a un APU de origen o una revisión anterior, ese enlace se pone en `NULL` cuando corresponde para no dejar claves foráneas rotas. El evento de auditoría de la eliminación se conserva.

Si el cronograma ya tiene una línea base, un avance o un plan semanal bloqueado, eliminar responde `409 PROJECT_HAS_OFFICIAL_SCHEDULE`: esos registros no se destruyen y se debe **archivar** la obra. Archivar mantiene la trazabilidad y archiva también su cronograma.

`audit_events`, `external_references` y `classification_references` son polimórficas mediante `entity_type + entity_id`; por diseño no tienen una clave foránea de base de datos hacia una sola tabla de dominio. `quantity_measurements` usa ese mismo par polimórfico además de sus FK de proyecto y unidad.

Para cada partida importada, la columna JSON `external_references.details` preserva `source_unit_price` como cadena decimal exacta del libro —puede contener subcentavos— y guarda `source_line_total_cents`, `normalized_unit_price_cents`, `normalized_line_total_cents` y `variance_cents` como enteros JSON expresados en centavos. Esos nombres son claves dentro del documento JSON, no columnas SQL ni declaraciones `BIGINT`; el precio fuente subcentavo sirve de trazabilidad y el dinero oficial del dominio son exclusivamente los centavos enteros normalizados.

### Bóveda documental por obra

El siguiente fragmento muestra el alcance documental. Es una parte normalizada del esquema: las revisiones no duplican el documento y la relación de etiquetas usa una tabla puente. No pretende afirmar que todas las tablas de la aplicación completa tengan una única forma normal global; cada módulo conserva sus restricciones de dominio y sus FK.

```mermaid
erDiagram
    PROJECT ||--o{ PROJECT_FOLDER : organiza
    PROJECT ||--o{ PROJECT_DOCUMENT : contiene
    DOCUMENT_CATEGORY ||--o{ PROJECT_FOLDER : clasifica
    DOCUMENT_CATEGORY ||--o{ PROJECT_DOCUMENT : clasifica
    PROJECT_FOLDER o|--o{ PROJECT_FOLDER : contiene
    PROJECT_FOLDER o|--o{ PROJECT_DOCUMENT : ubica
    PROJECT_DOCUMENT ||--o{ PROJECT_DOCUMENT_REVISION : versiona
    PROJECT ||--o{ DOCUMENT_TAG : define
    PROJECT_DOCUMENT ||--o{ PROJECT_DOCUMENT_TAG : etiqueta
    DOCUMENT_TAG ||--o{ PROJECT_DOCUMENT_TAG : enlaza

    PROJECT_FOLDER {
        uuid id PK
        uuid project_id FK
        uuid category_id FK
        uuid parent_id FK
        string name
        string normalized_name
        datetime deleted_at
        datetime purge_after
        int row_version
    }
    PROJECT_DOCUMENT {
        uuid id PK
        uuid project_id FK
        uuid category_id FK
        uuid folder_id FK
        string title
        string normalized_title
        datetime deleted_at
        datetime purge_after
        int row_version
    }
    PROJECT_DOCUMENT_REVISION {
        uuid id PK
        uuid document_id FK
        int revision_number
        string storage_key
        string original_filename
        bigint size_bytes
        string sha256
        datetime created_at
    }
    DOCUMENT_TAG {
        uuid id PK
        uuid project_id FK
        string name
        string normalized_name
    }
    PROJECT_DOCUMENT_TAG {
        uuid document_id FK
        uuid tag_id FK
    }
```

`storage_key` solo existe en la revisión interna para enlazar el byte opaco con el adaptador de almacenamiento. No se serializa al frontend. La revisión vigente se obtiene por el número más alto de revisión, evitando una segunda referencia mutable dentro de `PROJECT_DOCUMENT`.

## Diagrama de clases

```mermaid
classDiagram
    class Project {
        +display_number
        +name
        +client_id
        +responsible_name
        +project_type_id
        +canton_id
        +parish_id
        +approx_area
        +floor_count
        +tentative_start_date
        +default_indirect_rate
        +default_tax_rate
    }
    class Client {
        +display_number
        +name
        +client_type
        +identification
        +archived_at
    }
    class ProjectType {
        +key
        +name
        +sort_order
        +is_active
    }
    class ProjectTemplate {
        +key
        +name
        +is_system
        +is_active
    }
    class ProjectTemplateSection {
        +work_classification_id
        +name_override
        +sort_order
    }
    class LocationCatalogRelease {
        +version
        +effective_date
        +checksum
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
        +inventory_policy
        +unit_id
    }
    class ResourcePrice {
        +amount_cents
        +valid_from
        +valid_to
    }
    class Warehouse {
        +display_number
        +name
        +canton_id
        +parish_id
        +archived_at
    }
    class WarehouseProject {
        +warehouse_id
        +project_id
        +is_default
    }
    class InventoryDocument {
        +document_type
        +status
        +occurred_on
    }
    class InventoryMovement {
        +quantity_delta
        +unit_cost_cents
        +total_cost_cents
    }
    class WorkCalendar {
        +project_id
        +hours_per_day
        +timezone
        +is_default
    }
    class WorkCalendarWeekday {
        +weekday
        +is_working
    }
    class WorkCalendarException {
        +exception_date
        +is_working
    }
    class Schedule {
        +budget_id
        +work_calendar_id
        +start_date
        +status
    }
    class ScheduleActivity {
        +wbs_code
        +duration_days
        +planned_quantity
        +daily_productivity
        +crews
        +total_float_days
        +is_critical
    }
    class CpmActivityResult {
        <<dataclass inmutable>>
        +early_start
        +early_finish
        +late_start
        +late_finish
        +total_float_days
        +is_critical
    }
    class ScheduleActivityBudgetItem {
        +allocated_quantity
    }
    class ScheduleDependency {
        +dependency_type
        +lag_days
    }
    class ScheduleBaseline {
        +number
        +name
        +reason
    }
    class ScheduleBaselineActivity {
        +planned_start
        +planned_finish
        +duration_days
    }
    class ScheduleProgressEntry {
        +entry_date
        +cumulative_quantity
        +cumulative_percent
    }
    class ScheduleConstraint {
        +constraint_type
        +required_by
        +status
    }
    class WeeklyPlan {
        +week_start
        +status
        +locked_at
    }
    class WeeklyCommitment {
        +committed_quantity
        +status
        +failure_reason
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
    class inventory_service["inventory.service"] {
        <<module>>
        +create_document_with_movements()
        +post_document()
        +reverse_document()
        +archive_warehouse()
    }
    class schedules_calculator["schedules.calculator"] {
        <<module>>
        +duration_days()
        +add_working_days()
        +validate_acyclic()
        +calculate_cpm()
        +calculate_ppc()
    }
    class schedules_service["schedules.service"] {
        <<module>>
        +generate_from_budget()
        +create_baseline()
        +record_progress()
        +lock_weekly_plan()
    }

    Client "0..1" <-- "0..*" Project : client_id
    ProjectType "0..1" <-- "0..*" Project : project_type_id
    ProjectType "1" *-- "0..*" ProjectTemplate
    ProjectTemplate "1" *-- "1..*" ProjectTemplateSection
    WorkClassification "1" <-- "0..*" ProjectTemplateSection
    LocationCatalogRelease "0..1" <-- "0..*" Canton : source
    LocationCatalogRelease "0..1" <-- "0..*" Parish : source
    Project "0..1" <-- "0..*" Apu : project_id
    Canton "1" <-- "0..*" Project
    Parish "0..1" <-- "0..*" Project
    WorkClassification "0..1" <-- "0..*" Apu
    WorkClassification "0..1" <-- "0..*" BudgetSection
    Project "1" o-- "0..*" Budget
    Unit "1" <-- "0..*" Resource
    Unit "1" <-- "0..*" Apu : output
    Unit "1" <-- "0..*" BudgetItem
    Resource "1" *-- "0..*" ResourcePrice
    Warehouse "1" *-- "0..*" WarehouseProject
    Project "1" -- "0..*" WarehouseProject
    Project "0..1" <-- "0..*" InventoryDocument
    InventoryDocument "1" *-- "0..*" InventoryMovement
    InventoryDocument "0..1" <-- "0..*" InventoryDocument : reverses
    Warehouse "1" <-- "0..*" InventoryMovement
    Resource "1" <-- "0..*" InventoryMovement
    BudgetItem "0..1" <-- "0..*" InventoryMovement : consumption
    inventory_service ..> Warehouse : validates
    inventory_service ..> InventoryDocument : transacts
    inventory_service ..> InventoryMovement : writes
    Project "1" o-- "0..*" WorkCalendar
    WorkCalendar "1" *-- "7" WorkCalendarWeekday
    WorkCalendar "1" *-- "0..*" WorkCalendarException
    Budget "1" <-- "0..1" Schedule
    WorkCalendar "1" <-- "0..*" Schedule
    Schedule "1" *-- "0..*" ScheduleActivity
    ScheduleActivity "0..1" <-- "0..*" ScheduleActivity : parent
    ScheduleActivity "1" *-- "0..*" ScheduleActivityBudgetItem
    BudgetItem "1" <-- "0..*" ScheduleActivityBudgetItem
    ScheduleDependency "0..*" --> "1" ScheduleActivity : predecessor
    ScheduleDependency "0..*" --> "1" ScheduleActivity : successor
    Schedule "1" *-- "0..*" ScheduleBaseline
    ScheduleBaseline "1" *-- "1..*" ScheduleBaselineActivity
    ScheduleActivity "1" o-- "0..*" ScheduleProgressEntry
    ScheduleProgressEntry "0..1" <-- "0..1" ScheduleProgressEntry : supersedes
    ScheduleActivity "1" o-- "0..*" ScheduleConstraint
    Schedule "1" *-- "0..*" WeeklyPlan
    WeeklyPlan "1" *-- "0..*" WeeklyCommitment
    ScheduleActivity "1" <-- "0..*" WeeklyCommitment
    schedules_service ..> Schedule : transacts
    schedules_service ..> ScheduleBaseline : copies
    schedules_calculator ..> CpmActivityResult : returns values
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

Los estereotipos `<<module>>` representan módulos Python reales, no clases inventadas para el diagrama. Las cardinalidades expresan restricciones físicas de la base; algunas invariantes adicionales viven en el servicio. Por ejemplo, un borrador de inventario puede existir momentáneamente sin líneas, pero solo se publica con la forma válida, y el servicio permite una sola reversión efectiva aunque la FK histórica no sea `UNIQUE`.

`costs.calculator` expone funciones puras sobre `int` y `Decimal` (`effective_coefficient()`, `component_total()`, `percentage_total()` e `item_total()`) y no importa ni modifica modelos. `inventory.service` concentra la transacción y la inmutabilidad del libro de movimientos; `schedules.calculator` recibe datos simples y devuelve duraciones, fechas, holguras, camino crítico y PPC sin escribir en la base. Los servicios funcionales de cada módulo validan pertenencia y estados, invocan esos cálculos y luego persisten dentro de una transacción.

`imports.reference_budget` expone `parse_reference_budget()` e `import_reference_budget()`; `apus.export` construye libros con `build_selected_apu_workbook()`; `budgets.export` usa `build_budget_workbook()`; y `core.audit.write_audit_event()` crea entidades `AuditEvent`.

### Clases y responsabilidades de la bóveda documental

```mermaid
classDiagram
    class DocumentStorage {
        <<interface>>
        +stage(stream, max_bytes) StagedObject
        +commit(staged, storage_key)
        +open(storage_key)
        +quarantine(storage_keys, token)
        +restore(batch)
        +purge(batch)
    }
    class LocalDocumentStorage {
        +root Path
        +stage()
        +commit()
        +open()
    }
    class documents_router {
        +upload()
        +download()
        +preview()
        +bulk_move()
        +trash_selection()
    }
    class documents_service {
        +upload_document()
        +prepare_document_archive()
        +update_document()
        +trash_selection()
        +purge_trash_item()
    }
    class documents_repository {
        +get_document()
        +list_item_references()
        +list_revisions()
    }
    class ProjectDocument
    class ProjectDocumentRevision
    class ProjectFolder
    class DocumentTag

    DocumentStorage <|.. LocalDocumentStorage
    documents_router --> documents_service
    documents_router --> DocumentStorage
    documents_service --> documents_repository
    documents_service --> DocumentStorage
    documents_repository --> ProjectDocument
    ProjectDocument "1" *-- "1..*" ProjectDocumentRevision
    ProjectFolder "0..1" --> "0..*" ProjectDocument
    ProjectDocument "*" -- "*" DocumentTag
```

La POO se aplica solo donde agrega una frontera útil: `DocumentStorage` es un puerto y `LocalDocumentStorage` su adaptador local. El flujo de negocio queda en `documents.service`; el acceso SQL delimitado por `project_id` queda en `documents.repository`; el router traduce HTTP. Los modelos SQLAlchemy representan identidad y relaciones, mientras que validación de nombres, cálculo de hashes y empaquetado ZIP son funciones y valores simples, no jerarquías de clases artificiales.

## Casos de uso

```mermaid
flowchart LR
    actor[Arquitecto / Usuario local]
    subgraph config[Configuración]
        client[Registrar o reutilizar cliente]
        project[Crear ficha completa de proyecto]
        location[Buscar ubicación DPA oficial]
        template[Elegir plantilla o empezar vacío]
        dashboard[Consultar tablero y siguientes acciones]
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
    subgraph warehouse[Almacén]
        balance[Consultar existencias globales, por obra o bodega]
        receipt[Registrar entrada]
        transfer[Transferir entre bodegas]
        consumption[Consumir contra una partida]
        return[Registrar devolución]
        reverse[Revertir documento publicado]
    end
    subgraph schedule[Cronograma y Last Planner]
        generate[Generar desde partidas elegidas]
        dependency[Definir dependencias y calcular CPM]
        baseline[Guardar línea base]
        progress[Registrar avance]
        constraints[Gestionar restricciones]
        commitments[Planificar seis semanas y compromisos]
        ppc[Consultar PPC]
    end
    actor --> client & project & location & template & dashboard & units & resources & prices
    actor --> apu & copy & deleteproject & classification & audit
    actor --> createbudget & summary & import & exportapu & exportbudget
    actor --> balance & receipt & transfer & consumption & return & reverse
    actor --> generate & dependency & baseline & progress & constraints & commitments & ppc
    resources --> prices
    client --> project
    location --> project
    template --> project
    project --> dashboard
    prices --> apu
    apu --> createbudget
    classification --> createbudget
    import --> createbudget
    createbudget --> consumption
    createbudget --> generate
    receipt --> balance
    transfer --> balance
    consumption --> balance
    return --> balance
    generate --> dependency --> baseline --> progress
    constraints --> commitments --> ppc
```

### Caso de uso: archivos de una obra

```mermaid
flowchart LR
    U["Arquitecto / residente"] --> A["Abrir Proyecto → Archivos"]
    A --> C["Elegir categoría y carpeta"]
    C --> UP["Cargar archivo o nueva revisión"]
    UP --> V["Consultar historial y vista previa segura"]
    V --> D["Descargar archivo, revisión o ZIP"]
    A --> E["Editar nombre, descripción, categoría y etiquetas"]
    A --> M["Mover selección"]
    A --> T["Enviar a papelera"]
    T --> R["Restaurar antes del plazo"]
    T --> P["Purgar al vencer 30 días"]
```

## Diagramas de secuencia

### Alta atómica y tablero del proyecto

```mermaid
sequenceDiagram
    actor Usuario as Arquitecto / usuario local
    participant React
    participant API as projects.router
    participant Service as projects.service
    participant DB as PostgreSQL
    Usuario->>React: completa cliente, ubicación, tipo y plantilla
    Note over React: no existe escritura antes de confirmar
    React->>API: POST /api/v1/projects/onboard
    API->>Service: ProjectOnboardingCreate validado
    Service->>DB: BEGIN
    Service->>DB: valida cliente/tipo/plantilla/parroquia activa
    opt cliente nuevo
        Service->>DB: INSERT Client + AuditEvent
    end
    Service->>DB: INSERT Project + calendario lunes-sábado
    opt plantilla elegida
        Service->>DB: INSERT Budget draft + capítulos vacíos
    end
    alt cualquier paso falla
        Service->>DB: ROLLBACK completo
        API-->>React: error estable; el borrador visual se conserva
    else todo válido
        Service->>DB: COMMIT único
        API-->>React: ProjectOnboardingRead
        React->>API: GET /projects/{id}/dashboard?as_of=fecha
        API->>DB: lee presupuesto, cronograma, ejecución y alertas
        API-->>React: métricas reales o N/D con warning_codes
    end
```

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

### Entrada, transferencia, consumo y reversión de inventario

```mermaid
sequenceDiagram
    actor Usuario as Responsable de bodega
    participant React
    participant API as inventory.router
    participant Service as inventory.service
    participant DB as PostgreSQL
    Usuario->>React: elige entrada, transferencia, consumo o devolución
    React->>API: POST /api/v1/inventory/documents/with-movements
    API->>Service: documento + movimientos firmados
    Service->>DB: BEGIN y valida proyecto, recurso, política y bodegas
    alt dato o pareja inválida
        Service->>DB: ROLLBACK completo
        API-->>React: 409/422 sin borrador parcial
    else borrador válido
        Service->>DB: INSERT documento y todos los movimientos
        Service->>DB: COMMIT único
        API-->>React: borrador completo
    end
    Usuario->>React: Publicar
    React->>API: POST /api/v1/inventory/documents/{id}/post
    API->>Service: post_document(id)
    Service->>DB: bloquea documento, bodegas y recursos en orden estable
    Service->>DB: suma movimientos publicados + borrador
    alt produciría existencia negativa
        Service->>DB: ROLLBACK
        API-->>React: 409 Existencia insuficiente
    else saldo válido
        Service->>DB: estado posted + AuditEvent
        Service->>DB: COMMIT
        API-->>React: documento publicado e inmutable
    end
    opt corrección posterior
        React->>API: POST /api/v1/inventory/documents/{id}/reverse
        Service->>DB: crea y publica movimientos opuestos
        Service->>DB: marca original reversed sin editarlo
    end
```

### Presupuesto a cronograma, línea base, avance y PPC

```mermaid
sequenceDiagram
    actor Usuario as Arquitecto / planificador
    participant React
    participant API as schedules.router
    participant Service as schedules.service
    participant Calc as schedules.calculator
    participant DB as PostgreSQL
    Usuario->>React: elige presupuesto publicado y partidas
    React->>API: POST /api/v1/schedules/from-budget
    API->>Service: budget_id + budget_item_ids únicos + fecha
    Service->>DB: valida presupuesto publicado, pertenencia y calendario
    loop solo partidas elegidas
        Service->>DB: actividad sin duración + asignación FK a BudgetItem
    end
    Usuario->>React: elige duración manual o rendimiento y cuadrillas
    React->>API: PATCH actividad
    API->>Service: cantidad + rendimiento + cuadrillas como decimales exactos
    Service->>Calc: duration_days(cantidad, rendimiento, cuadrillas)
    Calc-->>Service: días laborables enteros
    Service->>DB: guarda la fuente de duración elegida
    Usuario->>React: define FS/SS/FF/SF y desfases
    React->>API: POST dependencia y POST /recalculate
    Service->>Calc: validate_acyclic() + calculate_cpm()
    alt existe ciclo
        Calc-->>Service: ScheduleCycleError
        Service->>DB: ROLLBACK
        API-->>React: 409 Dependencia cíclica
    else red válida
        Service->>DB: fechas, holguras y camino crítico
        API-->>React: Gantt recalculado
    end
    Usuario->>React: guarda línea base
    React->>API: POST /api/v1/schedules/{id}/baselines
    Service->>DB: copia inmutable de cada actividad
    Usuario->>React: registra avance acumulado
    React->>API: POST /api/v1/schedules/{id}/progress
    Service->>DB: INSERT append-only; corrección enlaza supersedes_entry_id
    Usuario->>React: libera restricciones y bloquea plan semanal
    React->>API: POST /api/v1/schedules/{id}/weekly-plans/{plan_id}/lock
    Usuario->>React: marca compromisos completos o no completos
    React->>API: PATCH /api/v1/schedules/{id}/commitments/{commitment_id}
    React->>API: GET /api/v1/schedules/{id}/ppc
    Service->>Calc: calculate_ppc(completos, no_completos)
    Calc-->>React: porcentaje Decimal con dos decimales
```

### Carga atómica de un archivo

```mermaid
sequenceDiagram
    actor U as Arquitecto
    participant UI as React Archivos
    participant API as documents.router
    participant SVC as documents.service
    participant STORE as DocumentStorage
    participant DB as PostgreSQL

    U->>UI: arrastra archivo y elige categoría/carpeta
    UI->>API: POST upload multipart
    API->>SVC: validar nombre, tipo, obra y carpeta
    SVC->>STORE: stage(stream, límite 2 GiB)
    STORE-->>SVC: staging_key, SHA-256 y tamaño
    SVC->>DB: BEGIN; bloquea obra y documento si existe
    SVC->>DB: INSERT documento/revisión pendiente
    SVC->>STORE: commit(staged, UUID opaco)
    SVC->>DB: INSERT AuditEvent; COMMIT
    alt falla la promoción o el commit de PostgreSQL
        SVC->>DB: ROLLBACK de revisión/documento
        SVC->>STORE: descarta staging u objeto promovido
        API-->>UI: error sin archivo huérfano visible
    else operación válida
        API-->>UI: documento, revisión y resumen de almacenamiento
    end
```

### Revisión automática y descarga segura

```mermaid
sequenceDiagram
    actor U as Arquitecto
    participant UI as React Archivos
    participant SVC as documents.service
    participant DB as PostgreSQL
    participant STORE as DocumentStorage

    U->>UI: carga archivo con el mismo nombre y ubicación
    UI->>SVC: upload_document
    SVC->>DB: busca documento activo por nombre normalizado
    SVC->>STORE: calcula SHA-256 y tamaño durante staging
    alt hash y tamaño iguales a la vigente
        SVC-->>UI: revisión vigente; created_revision=false
    else contenido distinto
        SVC->>DB: bloquea documento y crea revisión N+1
        SVC->>STORE: confirma bytes con clave opaca
        SVC-->>UI: revisión N+1 inmutable
    end
    U->>UI: solicita revisión o preview
    UI->>SVC: ruta delimitada por project_id
    SVC->>DB: valida obra, documento y revisión
    SVC->>STORE: abre stream
    SVC-->>UI: descarga; preview solo PDF, imagen o texto validado
```

### Papelera, cuarentena y eliminación de una obra

```mermaid
sequenceDiagram
    actor U as Arquitecto
    participant API as documents/projects router
    participant SVC as documents.service
    participant LIFE as documents.lifecycle
    participant STORE as DocumentStorage
    participant DB as PostgreSQL

    U->>API: enviar archivo/carpeta a papelera
    API->>SVC: marca deleted_at y purge_after
    SVC->>DB: actualiza árbol; bytes permanecen intactos
    U->>API: purgar después de purge_after
    API->>SVC: comprueba retención de 30 días
    SVC->>STORE: quarantine(bytes)
    SVC->>DB: elimina catálogo y COMMIT
    SVC->>STORE: purge(cuarentena)
    alt falla DB antes del commit
        SVC->>STORE: restore(cuarentena)
    end
    U->>API: eliminar obra permitida
    API->>LIFE: prepare_project_deletion
    LIFE->>STORE: quarantine todas las revisiones
    API->>DB: DELETE Project; cascadas de catálogo
    DB-->>API: COMMIT
    LIFE->>STORE: purge(cuarentena)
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
    API->>DB: consulta línea base, avance y planes bloqueados
    alt existe planificación oficial
        API-->>React: 409 PROJECT_HAS_OFFICIAL_SCHEDULE
        React-->>Usuario: archivar para conservar la historia
    else solo datos borrador
        API->>DB: registra AuditEvent de eliminación
        API->>DB: DELETE Project
        DB->>DB: CASCADE a cronograma borrador, presupuestos y APUs propios
        DB->>DB: conserva libro publicado, recursos, precios, bodegas y APUs generales
        API-->>React: 204 No Content
        React-->>Usuario: proyecto retirado de la lista
    end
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

## Ejecución real y analítica de ingeniería

El ciclo nuevo es **Planificar → Ejecutar → Medir → Aprender**. `schedules` conserva el plan y sus calendarios; `execution` guarda hechos de campo; `inventory` aporta consumos de materiales valorizados; y `analytics` combina únicamente registros publicados. Cada módulo conserva su propio `models`, `schemas`, `repository`, `service`, `router` y pruebas cuando los necesita.

### Guía de uso diario

1. En **Cronograma**, configura los días laborables, feriados y jornadas extraordinarias; guarda una línea base cuando el plan contractual esté aprobado.
2. La vista **Calendario** compara línea base, plan vigente y fechas reales/pronosticadas. Una actividad puede usar el calendario general o uno particular.
3. Al finalizar la jornada, abre **Ejecución → Nuevo parte**. El sistema propone el responsable anterior y las actividades programadas para el día.
4. Registra cantidad, horas, personas y días restantes. Los costos de material provienen del consumo publicado en **Almacén**; aquí solo se agregan mano de obra, equipo, transporte, subcontrato o extras.
5. Revisa y publica. El parte queda inmutable; cualquier cambio crea una corrección enlazada y conserva el original.
6. En **Analítica**, selecciona obra y fecha de corte para ver costo semanal, curva S, valor ganado, productividad, PPC, pronóstico y alertas.

`N/D` significa que no existe evidencia suficiente para calcular el indicador. **No es un valor cero**. La pantalla explica qué dato falta: línea base, avance publicado, costo real o compromisos cerrados.

### Esquema normalizado de ejecución

```mermaid
erDiagram
    PROJECTS ||--o{ DAILY_REPORTS : registra
    SCHEDULES ||--o{ DAILY_REPORTS : contextualiza
    DAILY_REPORTS ||--o{ DAILY_ACTIVITY_ENTRIES : contiene
    DAILY_REPORTS ||--o{ EXECUTION_COST_ENTRIES : contiene
    DAILY_REPORTS o|--o{ DAILY_REPORTS : corrige
    SCHEDULE_ACTIVITIES ||--o{ DAILY_ACTIVITY_ENTRIES : ejecuta
    SCHEDULE_ACTIVITIES ||--o{ EXECUTION_COST_ENTRIES : imputa
    BUDGET_ITEMS ||--o{ EXECUTION_COST_ENTRIES : valoriza
    WORK_CALENDARS ||--o{ SCHEDULE_ACTIVITIES : calendario_opcional
    INVENTORY_DOCUMENT_LINES }o--o| BUDGET_ITEMS : consumo_real

    DAILY_REPORTS {
        uuid id PK
        uuid project_id FK
        uuid schedule_id FK
        date report_date
        text responsible
        numeric working_hours
        text status
        uuid corrects_report_id FK
        timestamptz published_at
        int row_version
    }
    DAILY_ACTIVITY_ENTRIES {
        uuid id PK
        uuid daily_report_id FK
        uuid activity_id FK
        text entry_status
        numeric quantity_today
        numeric work_hours
        int crew_size
        int remaining_duration_days
    }
    EXECUTION_COST_ENTRIES {
        uuid id PK
        uuid daily_report_id FK
        uuid activity_id FK
        uuid budget_item_id FK
        text category
        numeric quantity
        bigint unit_cost_cents
        bigint total_cents
    }
```

`daily_reports` es la cabecera atómica; `daily_activity_entries` evita repetir datos del parte por actividad; `execution_cost_entries` separa costos no materiales y los relaciona con una partida. Los movimientos de inventario siguen en su libro independiente para no duplicar cantidades ni costos. Las claves foráneas aplican cascada solo a borradores eliminables; un proyecto con ejecución oficial se archiva en vez de destruir su historia.

### Clases y dependencias de módulos

```mermaid
classDiagram
    class DailyReportService {
      +createDraft()
      +publish()
      +createCorrection()
    }
    class ForecastCalculator {
      +calculate(statusDate) ScheduleForecast
    }
    class EarnedValueCalculator {
      +overview(statusDate) EarnedValue
      +curve(bucket) CurvePoint[]
    }
    class InventoryValuation {
      +movingAverage()
      +freezeConsumptionCost()
    }
    class DailyReport
    class DailyActivityEntry
    class ExecutionCostEntry
    class Schedule
    class WorkCalendar

    DailyReport "1" *-- "1..*" DailyActivityEntry
    DailyReport "1" *-- "0..*" ExecutionCostEntry
    DailyReportService --> DailyReport
    DailyActivityEntry --> Schedule
    ForecastCalculator --> DailyActivityEntry
    ForecastCalculator --> WorkCalendar
    EarnedValueCalculator --> ForecastCalculator
    EarnedValueCalculator --> InventoryValuation
```

No se usa POO por obligación. Las entidades con identidad y ciclo de vida son clases SQLAlchemy; los contratos son modelos Pydantic; valores complejos del calendario son `dataclass` inmutables. Las fórmulas estadísticas y monetarias son funciones puras con `Decimal` e enteros porque así son más fáciles de revisar y probar.

### Caso de uso completo

```mermaid
flowchart LR
    A["Arquitecto / residente"] --> P["Publicar presupuesto"]
    P --> C["Crear cronograma y calendario"]
    C --> B["Guardar línea base"]
    B --> D["Registrar parte diario"]
    D --> M["Publicar consumo de almacén"]
    D --> F["Recalcular fechas reales y pronóstico"]
    M --> E["Calcular costo real"]
    F --> E
    E --> S["Curva S y valor ganado"]
    S --> R["Revisar alertas, rendimiento y PPC"]
    R --> D
```

### Secuencia de publicación y medición

```mermaid
sequenceDiagram
    actor U as Responsable de obra
    participant UI as Ejecución React
    participant EX as execution.service
    participant DB as PostgreSQL
    participant AN as analytics.service
    participant SC as schedules.forecast

    U->>UI: completa y revisa parte
    UI->>EX: crear borrador
    EX->>DB: valida obra, cronograma y actividades
    UI->>EX: publicar borrador
    EX->>DB: bloquea y marca published
    U->>UI: abre Analítica al corte
    UI->>AN: solicita resumen y curva S
    AN->>DB: lee línea base, partes y kardex publicados
    AN->>SC: calcula estado real y fin proyectado
    SC-->>AN: fechas y advertencias
    AN-->>UI: PV, EV, AC, SPI, CPI, EAC y alertas
```

### Fórmulas auditables

Para una fecha de corte, el presupuesto a la terminación es $BAC$. El valor planificado es la parte del presupuesto que la línea base debía completar; el valor ganado usa la fracción física realmente ejecutada; y el costo real suma consumos valorizados publicados más costos no materiales publicados:

$$PV=\sum_i BAC_i\times \%Plan_i$$

$$EV=\sum_i BAC_i\times \%Real_i$$

$$AC=\sum CostoMaterialPublicado+\sum CostoNoMaterialPublicado$$

Los índices y pronósticos se calculan sin `float`:

$$SPI=\frac{EV}{PV}$$

$$CPI=\frac{EV}{AC}$$

$$SV=EV-PV \qquad CV=EV-AC$$

$$EAC=\frac{BAC}{CPI} \qquad ETC=EAC-AC$$

Para productividad observada:

$$R_{observado}=\frac{\sum CantidadEjecutada}{\sum HorasTrabajadas}$$

La curva S acumula por semana $PV$, $EV$ y $AC$. Un índice menor que 1 genera una advertencia explicable; no modifica el cronograma ni publica decisiones automáticamente.

### Analítica de datos y evolución responsable

La primera etapa es descriptiva y determinista: tendencia semanal, desviaciones, rendimiento observado, alertas por umbral y comparación entre obras. El módulo `analytics` es de solo lectura y devuelve `formula_version`, fecha de cálculo y advertencias de calidad. Esto permite reproducir cualquier resultado.

Antes de entrenar modelos de ciencia de datos se requieren suficientes obras comparables, unidades homogéneas, calendarios completos y partes publicados sin huecos. Una futura predicción de duración o costo deberá versionar conjunto de datos y modelo, separar entrenamiento/evaluación, mostrar error e intervalo de confianza y exigir aprobación humana. Hasta entonces, el pronóstico operativo usa reglas transparentes de calendario, duración restante, dependencias y rendimiento observado.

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

Los catálogos DPA, clasificaciones, tipos y plantillas se cargan siempre desde archivos locales versionados. Con `SEED_DEMO=true` se crea además, una sola vez, el caso `Casa Bellavista`: dos unidades, un recurso con precio de Cuenca, un APU publicado y un presupuesto publicado. Ambos sembrados son idempotentes y no duplican registros al reiniciar.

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

Para detener sin borrar datos ni archivos del proyecto:

```powershell
.\DETENER-DEMO.bat
# o, desde una terminal:
docker compose stop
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

La aceptación de alta y tablero se puede ejecutar de forma aislada con:

```powershell
cd frontend
npx playwright test e2e/project-onboarding.spec.ts
```

## Migraciones y respaldo

Crear una migración después de cambiar modelos:

```powershell
cd backend
alembic revision --autogenerate -m "descripcion"
alembic upgrade head
```

Para un respaldo recuperable de una obra no basta con exportar PostgreSQL: los bytes de planos, modelos y PDFs están en `project_files_data`. Usa el respaldo coordinado de base y volumen:

```powershell
.\scripts\backup-local.ps1 -OutputDirectory "C:\Respaldos\Arquiplanet"
```

Para restaurar, detén los servicios normalmente y usa el directorio de respaldo creado:

```powershell
.\scripts\restore-local.ps1 -BackupDirectory "C:\Respaldos\Arquiplanet\arquiplanet-backup-20260811-165319"
```

`pg_dump` aislado sigue siendo útil para diagnóstico de metadatos, pero no es una copia de seguridad completa de la bóveda documental.

Antes de migrar una base con datos reales, crea el respaldo y verifica que la migración aplicada y la cabeza coincidan:

```powershell
docker compose exec -T backend alembic current
docker compose exec -T backend alembic heads
```

Para esta entrega ambos comandos deben señalar `0011_document_tag_project_scope (head)`. Después de actualizar, comprueba `/health`, `/api/v1/locations/catalog-release`, Paccha en `/api/v1/locations/default`, el conteo de tipos/plantillas y la categoría documental en **Proyecto → Archivos** antes de permitir nuevas altas.

## Alcance de esta primera versión

Incluye proyectos, unidades, recursos, historial de precios, APUs, versiones, componentes, presupuestos, rubros, partidas, ajustes, resumen de costos, auditoría, almacén con kardex valorizado, cronograma CPM con calendarios, líneas base, partes diarios corregibles, avance real, pronóstico, Last Planner, restricciones, compromisos, PPC, curva S, valor ganado, productividad, alertas explicables y bóveda documental privada por obra con revisiones, ZIP y papelera.

| Salida | Disponible | Formato |
|---|---:|---|
| Presupuesto oficial | Sí | XLSX de cinco hojas |
| APUs elegidos | Sí | XLSX de cuatro hojas |
| Inventario / kardex | No en esta versión | — |
| Cronograma | No en esta versión | — |
| CSV o PDF | No en esta versión | — |

El modelo está preparado para referencias BIM, clasificaciones y mediciones, pero la importación directa IFC/Revit, usuarios remotos, cotizaciones automáticas, exportación de inventario/cronograma y trabajo multiempresa quedan fuera de esta demo.

OpenConstructionERP se estudió como referencia funcional, sin copiar su código en esta implementación. El commit auditado y sus condiciones publicadas se registran en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
