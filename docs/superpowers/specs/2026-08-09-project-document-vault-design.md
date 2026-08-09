# Diseño: bóveda documental por proyecto

Fecha: 2026-08-09  
Estado: aprobado en conversación, pendiente de revisión del documento  
Alcance: almacenamiento local preparado para migrar a nube

## 1. Objetivo

Cada proyecto de Arquiplanet tendrá una bóveda documental propia donde un arquitecto pueda arrastrar, organizar, versionar, previsualizar y descargar los archivos de la obra. La primera entrega funcionará completamente en el computador local; PostgreSQL conservará la estructura y la auditoría, mientras un volumen privado de Docker conservará los bytes de archivos grandes.

La bóveda admitirá planos CAD, modelos BIM/Revit, presupuestos, PDF, memorias, contratos, permisos, estudios, topografía, fotografías, renders, cronogramas, entregables y otros archivos de trabajo. Permitirá descargar un archivo, los seleccionados o toda la obra respetando la estructura de carpetas.

## 2. Decisiones aprobadas

- La bóveda es un módulo del monolito modular, no una base PostgreSQL independiente por proyecto.
- Todo registro se aísla mediante `project_id`; ninguna operación acepta rutas físicas del cliente.
- PostgreSQL guarda metadatos, carpetas, revisiones, auditoría y estado de papelera.
- Los bytes se guardan en el volumen Docker `project_files_data` mediante `LocalDocumentStorage`.
- Una interfaz `DocumentStorage` permitirá sustituir el almacenamiento local por `S3DocumentStorage` sin cambiar reglas de dominio ni contratos HTTP.
- El límite predeterminado es 2 GiB por archivo y será configurable.
- Un archivo con el mismo nombre normalizado en la misma carpeta crea una nueva revisión.
- Las revisiones anteriores son inmutables y nunca se sobrescriben.
- Un archivo idéntico a la revisión vigente no crea otra revisión.
- La papelera conserva documentos y carpetas durante 30 días. La eliminación definitiva será manual y solo después de vencer ese plazo.
- PDF, imágenes seguras y texto tendrán vista previa. DWG, DXF, RVT, RFA, IFC, NWC, NWD y demás formatos técnicos mostrarán ficha y descarga.
- La descarga completa incluye revisiones vigentes de forma predeterminada y puede incluir todo el historial.

## 3. Alternativas evaluadas

### 3.1 PostgreSQL y volumen local — elegida

PostgreSQL es la fuente de verdad para el catálogo documental; un volumen local guarda archivos mediante claves opacas. Mantiene la base ágil, permite modelos grandes y ofrece una frontera clara para migrar a almacenamiento de objetos.

### 3.2 Bytes dentro de PostgreSQL — descartada

`bytea` u objetos grandes producirían respaldos y restauraciones muy pesados, inflarían WAL y acoplarían archivos BIM de varios gigabytes al ciclo transaccional de datos estructurados.

### 3.3 MinIO local desde la primera versión — diferida

Ofrece compatibilidad S3, pero agrega credenciales, servicio, monitoreo y respaldo adicional sin aportar valor suficiente en una demo de un solo computador. La interfaz de almacenamiento deja esta migración abierta.

## 4. Arquitectura modular

Se crea el módulo backend `app.documents` con la misma dirección de dependencias del sistema:

```text
documents.router
    ↓ valida HTTP, multipart y respuestas streaming
documents.service
    ↓ reglas de proyecto, revisión, papelera y auditoría
documents.repository
    ↓ consultas y bloqueos SQLAlchemy
documents.models / documents.schemas

documents.service → storage.DocumentStorage
                         ├── LocalDocumentStorage
                         └── S3DocumentStorage (futuro)
```

El frontend crea `modules/documents` y consume únicamente la API. React no construye rutas físicas, hashes, números de revisión ni archivos ZIP.

```mermaid
flowchart LR
    UI["React · Archivos de la obra"] --> API["FastAPI · documents.router"]
    API --> SVC["documents.service"]
    SVC --> REPO["documents.repository"]
    REPO --> PG[("PostgreSQL · metadatos")]
    SVC --> PORT["DocumentStorage"]
    PORT --> LOCAL[("Volumen local privado")]
    PORT -. "mismo contrato" .-> S3[("S3 / nube futura")]
```

## 5. Categorías iniciales

`document_categories` es un catálogo compartido e idempotente. Sus claves iniciales son:

| Clave | Nombre visible | Ejemplos |
|---|---|---|
| `cad` | Planos CAD | DWG, DXF, DGN |
| `bim` | Modelos BIM/Revit | RVT, RFA, IFC, NWC, NWD |
| `costs` | Presupuestos y costos | XLSX, XLS, CSV, BC3 |
| `reports` | PDF y memorias | PDF, DOCX, TXT |
| `legal` | Contratos, permisos y trámites | PDF, DOCX, firmas |
| `survey` | Topografía y estudios | DWG, DXF, LandXML, CSV |
| `media` | Fotografías y renders | JPG, PNG, WebP, TIFF |
| `schedule` | Cronogramas | XER, MPP, XML, XLSX |
| `deliverables` | Entregables | paquetes emitidos al cliente |
| `other` | Otros | formatos no bloqueados |

El usuario puede crear subcarpetas libres dentro de cualquier categoría, por ejemplo `Arquitectura`, `Estructuras`, `Entrega municipal` o `Revisión 2026`.

## 6. Modelo de datos

### 6.1 `document_categories`

- `id UUID PK`
- `key VARCHAR(40) UNIQUE NOT NULL`
- `name VARCHAR(100) UNIQUE NOT NULL`
- `description VARCHAR(255) NOT NULL`
- `sort_order INTEGER UNIQUE NOT NULL`
- `is_active BOOLEAN NOT NULL`
- auditoría temporal estándar

Las categorías son compartidas y no se eliminan con un proyecto.

### 6.2 `project_folders`

- `id UUID PK`
- `project_id UUID FK projects.id ON DELETE CASCADE`
- `category_id UUID FK document_categories.id ON DELETE RESTRICT`
- `parent_id UUID NULL FK project_folders.id ON DELETE RESTRICT`
- `name VARCHAR(255) NOT NULL`
- `normalized_name VARCHAR(255) NOT NULL`
- `deleted_at TIMESTAMPTZ NULL`
- `purge_after TIMESTAMPTZ NULL`
- `created_at`, `updated_at`

Una carpeta padre debe pertenecer al mismo proyecto y categoría. Dos carpetas activas no pueden repetir `normalized_name` bajo el mismo padre. La normalización usa Unicode NFKC, espacios recortados y `casefold`; la restricción se materializa con índices parciales separados para raíz y carpeta anidada.

### 6.3 `project_documents`

- `id UUID PK`
- `project_id UUID FK projects.id ON DELETE CASCADE`
- `category_id UUID FK document_categories.id ON DELETE RESTRICT`
- `folder_id UUID NULL FK project_folders.id ON DELETE RESTRICT`
- `title VARCHAR(255) NOT NULL`
- `normalized_title VARCHAR(255) NOT NULL`
- `description TEXT NULL`
- `deleted_at TIMESTAMPTZ NULL`
- `purge_after TIMESTAMPTZ NULL`
- `created_at`, `updated_at`

El proyecto y la categoría del documento deben coincidir con los de su carpeta. Se protege mediante claves compuestas e índices; documentos activos no repiten nombre normalizado en la misma carpeta o raíz. La revisión vigente se deriva como el mayor `revision_number`, evitando un puntero mutable redundante.

`document_tags` guarda `id`, `project_id`, `name` y `normalized_name` con unicidad por proyecto. `project_document_tags` es la relación N:M entre documento y etiqueta, con cascada desde ambos padres. No se usa una columna JSON para sustituir relaciones consultables.

### 6.4 `project_document_revisions`

- `id UUID PK`
- `document_id UUID FK project_documents.id ON DELETE CASCADE`
- `revision_number INTEGER NOT NULL`
- `original_filename VARCHAR(255) NOT NULL`
- `safe_extension VARCHAR(20) NOT NULL`
- `media_type VARCHAR(150) NOT NULL`
- `storage_key VARCHAR(500) UNIQUE NOT NULL`
- `size_bytes BIGINT NOT NULL`
- `sha256 CHAR(64) NOT NULL`
- `note VARCHAR(500) NULL`
- `uploaded_by VARCHAR(120) NOT NULL DEFAULT 'local-admin'`
- `created_at TIMESTAMPTZ NOT NULL`

Restricciones:

- `UNIQUE(document_id, revision_number)`;
- `size_bytes > 0 AND size_bytes <= configured_limit` se valida en servicio, pues el límite es configurable;
- `revision_number > 0`;
- una revisión publicada es inmutable;
- `UNIQUE(document_id, sha256)` evita contenido duplicado dentro del mismo documento.

No se guarda una ruta absoluta. `storage_key` es generada por servidor con UUID y siempre se resuelve dentro del root configurado.

### 6.5 Diagrama ER

```mermaid
erDiagram
    projects ||--o{ project_folders : "project_id CASCADE"
    projects ||--o{ project_documents : "project_id CASCADE"
    projects ||--o{ document_tags : "project_id CASCADE"
    document_categories ||--o{ project_folders : "category_id RESTRICT"
    document_categories ||--o{ project_documents : "category_id RESTRICT"
    project_folders o|--o{ project_folders : "parent_id RESTRICT"
    project_folders o|--o{ project_documents : "folder_id RESTRICT"
    project_documents ||--|{ project_document_revisions : "document_id CASCADE"
    project_documents ||--o{ project_document_tags : "document_id CASCADE"
    document_tags ||--o{ project_document_tags : "tag_id CASCADE"

    document_categories {
        uuid id PK
        string key UK
        string name UK
        int sort_order UK
        boolean is_active
    }
    project_folders {
        uuid id PK
        uuid project_id FK
        uuid category_id FK
        uuid parent_id FK
        string name
        string normalized_name
        datetime deleted_at
        datetime purge_after
    }
    project_documents {
        uuid id PK
        uuid project_id FK
        uuid category_id FK
        uuid folder_id FK
        string title
        string normalized_title
        datetime deleted_at
        datetime purge_after
    }
    project_document_revisions {
        uuid id PK
        uuid document_id FK
        int revision_number UK
        string original_filename
        string media_type
        string storage_key UK
        bigint size_bytes
        string sha256
    }
    document_tags {
        uuid id PK
        uuid project_id FK
        string name
        string normalized_name UK
    }
    project_document_tags {
        uuid document_id PK,FK
        uuid tag_id PK,FK
    }
```

## 7. Almacenamiento físico

### 7.1 Contrato

```python
class DocumentStorage(Protocol):
    def stage(self, stream, *, max_bytes: int) -> StagedObject: ...
    def commit(self, staged: StagedObject, storage_key: str) -> None: ...
    def open(self, storage_key: str) -> BinaryIO: ...
    def exists(self, storage_key: str) -> bool: ...
    def quarantine(self, keys: list[str], token: UUID) -> QuarantineBatch: ...
    def restore(self, batch: QuarantineBatch) -> None: ...
    def purge(self, batch: QuarantineBatch) -> None: ...
```

El servicio depende del protocolo, nunca de `Path` ni de boto3. `LocalDocumentStorage` recibe `DOCUMENT_STORAGE_ROOT=/data/project-files` y `DOCUMENT_MAX_FILE_BYTES=2147483648`.

### 7.2 Layout local

```text
/data/project-files/
├── objects/
│   └── {project_uuid}/{document_uuid}/{revision_uuid}
├── staging/
└── quarantine/
```

Los nombres originales solo aparecen en PostgreSQL y encabezados de descarga. El almacenamiento valida `resolve()` contra el root y rechaza `..`, separadores, claves absolutas y enlaces simbólicos.

### 7.3 Consistencia entre base y archivos

Carga:

1. FastAPI recibe `UploadFile`; Starlette puede derivar el cuerpo a disco y el servicio lo copia por bloques, sin mantener el archivo completo en RAM.
2. `LocalDocumentStorage.stage` escribe en `staging`, cuenta bytes y calcula SHA-256.
3. El servicio valida proyecto, categoría, carpeta, límite, extensión y duplicado.
4. En una transacción corta se bloquea el documento lógico, se asigna el siguiente número y se inserta la revisión.
5. El temporal se mueve con `os.replace` a la clave final dentro del mismo volumen.
6. Se escribe auditoría y se confirma PostgreSQL.
7. Cualquier excepción elimina el temporal y compensa el objeto final si ya fue movido.

El servicio no mantiene bloqueos SQL durante la transmisión de hasta 2 GiB. Las restricciones únicas resuelven carreras del mismo documento; un conflicto se traduce a error estable y no deja objetos huérfanos.

Borrado definitivo y eliminación de proyecto usan cuarentena reversible:

1. mover objetos a `quarantine/{token}`;
2. ejecutar y confirmar la transacción SQL;
3. purgar cuarentena;
4. si SQL falla, restaurar los objetos.

Un reconciliador administrativo identifica temporales vencidos y objetos sin metadatos, pero nunca borra automáticamente un objeto listo sin pasar por cuarentena.

## 8. Tipos de archivo y seguridad

Se admiten formatos de arquitectura y documentos comunes, y se permiten otros como descarga si no están bloqueados. Se bloquean al menos:

- ejecutables y librerías: `.exe`, `.msi`, `.com`, `.dll`, `.scr`;
- scripts: `.bat`, `.cmd`, `.ps1`, `.sh`, `.vbs`, `.js`, `.jar`;
- páginas activas: `.html`, `.htm`, `.mht`;
- archivos cuyo nombre sea vacío, reservado por Windows o supere 255 caracteres.

El encabezado multipart no es autoritativo. PDF, PNG, JPEG, WebP, GIF y texto se verifican mediante firma o decodificación limitada antes de habilitar vista previa. SVG y formatos no verificables se sirven como `attachment`, nunca inline. Toda respuesta incluye `X-Content-Type-Options: nosniff`; las vistas previas usan una política de contenido restrictiva.

Los ZIP evitan Zip Slip: cada entrada se construye desde nombres normalizados de PostgreSQL, elimina separadores peligrosos y resuelve colisiones con sufijos estables. No se extraen ZIP subidos en el servidor.

No se integra antivirus en la demo local. El puerto `DocumentScanner` queda como punto de extensión previo a `commit` para un despliegue compartido futuro.

## 9. API HTTP

Prefijo: `/api/v1/projects/{project_id}/documents`.

### 9.1 Catálogo y navegación

- `GET /categories` — categorías activas con conteos del proyecto.
- `GET /folders?category_id=&parent_id=&include_deleted=false` — hijos inmediatos.
- `POST /folders` — crear subcarpeta.
- `PATCH /folders/{folder_id}` — renombrar o mover dentro de la misma categoría/proyecto.
- `GET /items?category_id=&folder_id=&q=&type=&sort=&include_deleted=false&limit=50&offset=0` — carpetas y documentos paginados.
- `GET /documents/{document_id}` — ficha y todas las revisiones.

Cada listado tiene límite máximo 100 y orden estable. La búsqueda consulta título, nombre original, descripción y etiquetas normalizadas, siempre dentro del proyecto.

### 9.2 Carga y revisión

- `POST /upload` multipart: `file`, `category_id`, `folder_id?`, `title?`, `note?`.
- `POST /documents/{document_id}/revisions` multipart: `file`, `note?`.

`POST /upload` crea documento o revisión automática por nombre normalizado dentro de la carpeta. El endpoint explícito de revisiones permite cargar un archivo renombrado como nueva revisión del documento seleccionado.

La respuesta incluye documento, revisión, `is_new_document`, `preview_kind` y espacio usado del proyecto. La interfaz carga varios archivos como peticiones independientes con concurrencia máxima tres para mostrar progreso y reintentar solo los fallidos.

### 9.3 Descarga y vista previa

- `GET /documents/{document_id}/download` — revisión vigente.
- `GET /documents/{document_id}/revisions/{revision_id}/download` — revisión concreta.
- `GET /documents/{document_id}/revisions/{revision_id}/preview` — solo formatos seguros.
- `POST /download.zip` JSON: `document_ids`, `folder_ids`, `include_history`.
- `GET /download-all.zip?include_history=false` — toda la obra activa.

Los archivos individuales se transmiten con `FileResponse`/streaming, nombre UTF-8 seguro y tamaño conocido. Los ZIP se construyen en un temporal del mismo volumen usando modo almacenado para binarios ya comprimidos y se eliminan mediante tarea de fondo después de enviar la respuesta. El ZIP conserva `Categoría/Subcarpetas/Archivo.ext`; con historial usa `Archivo/Historial/R1_nombre.ext`. Incluye `_Arquiplanet_manifiesto.csv` con documento, revisión, SHA-256, tamaño y ruta lógica.

### 9.4 Gestión y papelera

- `PATCH /documents/{document_id}` — título, descripción, etiquetas, categoría o carpeta.
- `POST /documents/bulk-move` — mover selección validada dentro del proyecto.
- `POST /trash` — enviar documentos o carpetas a papelera.
- `GET /trash?limit=50&offset=0` — papelera del proyecto.
- `POST /trash/restore` — restaurar selección; rechaza conflictos de nombre.
- `DELETE /trash/{item_type}/{item_id}` — eliminación definitiva solo con `purge_after <= now` y confirmación explícita.

Eliminar una carpeta envía también sus descendientes y documentos a papelera con el mismo `purge_after`. Restaurar una carpeta restaura el subárbol si padres, categoría y nombres siguen disponibles.

## 10. Experiencia de usuario

### 10.1 Acceso

El tablero del proyecto agrega **Archivos** a su riel de módulos. La ruta canónica es `/projects/{projectId}/files`; no existe una bóveda global que mezcle obras.

### 10.2 Escritorio

```text
┌ Archivos de la obra ─ 18,4 GB ─ Subir ─ Descargar toda la obra ┐
├ Categorías/carpetas ┬ Lista o cuadrícula ┬ Detalle / vista previa ┤
│ Planos CAD          │ □ Planta baja R3   │ PDF / imagen           │
│ Modelos BIM         │ □ Modelo central   │ revisiones R1–R3       │
│ Presupuestos        │ □ Presupuesto      │ tamaño, hash, autor     │
│ ...                 │                    │ descargar / papelera   │
└─────────────────────┴────────────────────┴────────────────────────┘
```

- El área central acepta arrastrar múltiples archivos y también ofrece **Seleccionar archivos**.
- Un breadcrumb permite navegar categorías y subcarpetas.
- La lista muestra icono por familia, nombre, revisión, tamaño, fecha y autor.
- La barra de selección múltiple ofrece **Descargar ZIP**, **Mover**, **Cambiar categoría** y **Enviar a papelera**.
- El panel de detalle muestra vista previa segura, propiedades, notas y línea de revisiones.
- Acciones irreversibles requieren diálogo que nombre el objeto y explique el efecto.
- Carga, hashing, ZIP y descarga muestran estados accesibles; un fallo indica causa y acción de reintento.

La firma visual reutiliza el lenguaje de plano técnico de Arquiplanet. Las carpetas se leen como pestañas de un expediente de obra; la única expresión visual fuerte es una columna vertical de categorías codificada con rótulos técnicos, no colores arbitrarios.

### 10.3 Móvil

- Categorías y árbol se abren en un panel modal.
- El contenido usa lista de una columna; no se comprime una tabla de escritorio.
- El detalle aparece debajo o en pantalla propia.
- Las acciones masivas permanecen visibles en una barra inferior que respeta 44 px.
- No hay overflow horizontal de página; breadcrumb y revisiones tienen scroll interno controlado.

## 11. Auditoría y concurrencia

Acciones auditadas con `correlation_id`:

- crear/renombrar/mover carpeta;
- cargar documento;
- crear revisión;
- descargar archivo, selección o obra completa;
- editar metadatos;
- enviar a papelera;
- restaurar;
- purgar definitivamente;
- limpieza o reconciliación administrativa.

La auditoría de descarga representa que el servidor aceptó y comenzó la respuesta, no garantiza que el navegador recibió el último byte. Cada revisión mantiene SHA-256 para comprobar integridad.

Las revisiones se numeran bajo bloqueo corto y restricción única. Dos cargas concurrentes del mismo nombre no pueden producir dos documentos activos ni repetir número. Operaciones de mover/restaurar usan `row_version` o bloqueo pesimista y devuelven `409` ante cambios concurrentes.

## 12. Errores de dominio

| Código | HTTP | Mensaje de interfaz |
|---|---:|---|
| `DOCUMENT_PROJECT_MISMATCH` | 404 | El archivo no pertenece a esta obra. |
| `DOCUMENT_FILE_TOO_LARGE` | 413 | El archivo supera el límite de 2 GB. |
| `DOCUMENT_FILE_TYPE_BLOCKED` | 415 | Este tipo de archivo está bloqueado por seguridad. |
| `DOCUMENT_REVISION_DUPLICATE` | 409 | Este contenido ya es la revisión vigente. |
| `DOCUMENT_NAME_EXISTS` | 409 | Ya existe un documento con este nombre en la carpeta. |
| `DOCUMENT_FOLDER_NAME_EXISTS` | 409 | Ya existe una carpeta con este nombre. |
| `DOCUMENT_FOLDER_CYCLE` | 409 | Una carpeta no puede moverse dentro de sí misma. |
| `DOCUMENT_STORAGE_FULL` | 507 | No hay espacio suficiente en el disco local. |
| `DOCUMENT_OBJECT_MISSING` | 409 | El archivo físico no está disponible; revisa el almacenamiento. |
| `DOCUMENT_OBJECT_CORRUPT` | 409 | El archivo no coincide con su huella de integridad. |
| `DOCUMENT_PREVIEW_UNAVAILABLE` | 415 | Este formato se puede descargar, pero no previsualizar. |
| `DOCUMENT_IN_TRASH` | 409 | Restaura el documento antes de usarlo. |
| `DOCUMENT_PURGE_NOT_READY` | 409 | Aún está dentro de los 30 días de recuperación. |
| `DOCUMENT_DOWNLOAD_EMPTY` | 422 | Selecciona al menos un archivo para descargar. |

Errores de almacenamiento siempre limpian staging y no cierran el contexto visual del usuario. Una carga múltiple puede terminar parcialmente: cada archivo es una unidad transaccional y la UI muestra éxito o fallo por fila.

## 13. Ciclo del proyecto

- Archivar un proyecto conserva todos los objetos y hace la bóveda de solo lectura.
- Restaurar el proyecto recupera acceso normal.
- Eliminar un proyecto permitido por las reglas actuales elimina metadatos documentales por cascada y bytes mediante cuarentena transaccional compensable.
- Un proyecto con planificación oficial que no puede borrarse tampoco puede usar la eliminación de proyecto para evadir conservación documental; debe archivarse.

## 14. Docker, respaldo y nube

Docker agrega:

```yaml
backend:
  environment:
    DOCUMENT_STORAGE_ROOT: /data/project-files
    DOCUMENT_MAX_FILE_BYTES: 2147483648
  volumes:
    - project_files_data:/data/project-files

volumes:
  postgres_data:
  project_files_data:
```

Nginx configura `client_max_body_size 2048m`, tiempos de carga adecuados y `proxy_request_buffering off`. El backend sigue enlazado únicamente a `127.0.0.1` en la demo.

Un respaldo consistente requiere:

1. poner la aplicación en modo de mantenimiento o detener backend;
2. respaldar PostgreSQL;
3. respaldar `project_files_data`;
4. guardar un manifiesto con versión Alembic y sumas de ambos artefactos.

La restauración carga primero PostgreSQL y luego el volumen, ejecuta Alembic y corre el reconciliador en modo lectura. El README incluirá comandos PowerShell reproducibles.

`S3DocumentStorage` futuro conservará las mismas `storage_key`, operaciones de staging/commit/open/quarantine y URLs firmadas de duración corta. Los modelos no guardarán URLs públicas ni nombres de bucket.

## 15. Pruebas

### 15.1 Backend y base de datos

- migración `0010` sube, baja y deja una sola cabeza;
- FKs, índices parciales, claves compuestas y cascadas verificadas;
- categorías idempotentes;
- aislamiento estricto entre dos proyectos;
- jerarquía de carpetas sin ciclos ni cruces de categoría;
- streaming por bloques y rechazo al superar el límite sin objeto parcial;
- nombre normalizado y número de revisión concurrente;
- SHA-256 y duplicado exacto;
- compensación de staging/final ante fallo SQL;
- descarga individual y revisión histórica con encabezados seguros;
- ZIP seleccionado/completo, estructura, manifiesto e historial opcional;
- protección contra traversal, enlaces simbólicos y Zip Slip;
- preview permitido/bloqueado;
- papelera, restauración, conflicto y purga a 30 días;
- archivo/borrado de proyecto y cuarentena compensable;
- eventos de auditoría por operación.

Las pruebas de almacenamiento usan directorios temporales reales. No se simula `Path` cuando se verifica seguridad o limpieza.

### 15.2 Frontend

- carga por selector y drag-and-drop;
- progreso y resultado individual por archivo;
- navegación por categoría, carpeta y breadcrumb;
- búsqueda, filtros y paginación;
- selección múltiple y acciones masivas;
- historial y carga explícita de revisión;
- vista previa PDF/imagen y ficha técnica;
- papelera, restauración y confirmación de purga;
- descarga individual, ZIP y toda la obra;
- estados vacío, cargando, error de API y almacenamiento lleno;
- foco, teclado, lector de pantalla y `prefers-reduced-motion`.

### 15.3 Playwright

En Chromium real contra Docker:

1. crear dos proyectos;
2. cargar PDF, PNG, DWG simulado y XLSX al primero;
3. crear subcarpeta y mover selección;
4. subir segunda revisión del PDF;
5. comprobar que el segundo proyecto no puede leer ni descargar esos UUID;
6. previsualizar PDF/imagen y descargar DWG;
7. descargar selección y toda la obra, abrir ZIP y validar rutas/manifiesto;
8. enviar a papelera, restaurar y verificar el plazo;
9. recorrer todos los botones habilitados del módulo;
10. revisar consola, red, 1440×900, 1280×720, 768×1024, 390×844 y paisaje.

## 16. Criterios de aceptación

El incremento se considera completo solo si:

1. cada proyecto muestra únicamente sus carpetas, documentos y espacio usado;
2. se pueden arrastrar varios archivos de arquitectura de hasta el límite configurado;
3. los bytes sobreviven a reconstruir y reiniciar contenedores;
4. el mismo nombre crea R2, R3 y conserva cada descarga histórica;
5. un duplicado idéntico se explica y no ocupa espacio nuevamente;
6. se pueden crear, renombrar y mover subcarpetas sin ciclos;
7. PDF, imágenes y texto seguros se previsualizan; formatos técnicos se descargan;
8. descargar uno, selección o toda la obra produce nombres y ZIP correctos;
9. la descarga completa incluye solo vigentes por defecto e historial cuando se solicita;
10. papelera restaura antes de 30 días y bloquea purga prematura;
11. ningún UUID de otra obra permite lectura, preview, mutación o descarga;
12. nombres maliciosos, scripts y traversal son rechazados;
13. un fallo de disco o PostgreSQL no deja una revisión visible incompleta;
14. archivar conserva la bóveda y borrar un proyecto autorizado limpia sus objetos;
15. PostgreSQL, volumen, respaldo y restauración están documentados;
16. backend, frontend, build, lint, Docker y Playwright pasan sin errores de consola ni overflow.

## 17. Fuera de alcance de esta entrega

- edición de DWG, RVT o PDF dentro del navegador;
- sincronización bidireccional con Autodesk Construction Cloud, BIM 360, Drive o Dropbox;
- colaboración multiusuario y permisos por persona;
- antivirus integrado y cuarentena por malware;
- OCR, clasificación automática o extracción BIM;
- URLs públicas permanentes;
- almacenamiento S3 activo.

Estas capacidades pueden añadirse detrás de las fronteras definidas sin cambiar el modelo de proyecto ni los contratos principales.
