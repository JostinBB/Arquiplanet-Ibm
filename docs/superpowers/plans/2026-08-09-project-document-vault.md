# Project Document Vault Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Entregar una bóveda documental privada por proyecto para cargar por arrastre, organizar, versionar, previsualizar y descargar archivos arquitectónicos, con PostgreSQL como catálogo auditable y un volumen local de Docker como almacenamiento de bytes preparado para migrar a S3.

**Architecture:** El nuevo módulo `app.documents` conserva el patrón del monolito modular (`router → service → repository → models`) y accede a archivos exclusivamente mediante el puerto `DocumentStorage`. Cada consulta se delimita por `project_id`; los nombres visibles nunca se usan como rutas físicas. La interfaz React vive en `modules/documents`, usa contratos HTTP explícitos y no conoce claves internas de almacenamiento.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, Pydantic 2, almacenamiento local por `pathlib`, streaming y ZIP estándar de Python, React 19, TypeScript, TanStack Query, Vite, Vitest, Testing Library, Playwright, Docker Compose y Nginx.

## Global Constraints

- Aplicar TDD en cada tarea: prueba roja, ejecución que demuestre el fallo correcto, implementación mínima, prueba verde y commit.
- Ejecutar todos los bloques backend `pytest` con directorio de trabajo `backend` y el intérprete local `\.venv\Scripts\python.exe`; la imagen de runtime deliberadamente no contiene dependencias de desarrollo.
- Usar siempre enteros para bytes y centavos. Este módulo no introduce `float` ni convierte valores monetarios.
- Nunca guardar contenido binario en PostgreSQL ni exponer `storage_key`, rutas del host o rutas del contenedor por la API.
- Nunca construir una ruta física con texto proporcionado por el cliente. Las claves se forman únicamente con UUID generados por el servidor.
- Mantener las revisiones inmutables. El documento es la identidad lógica; cada carga aceptada crea una fila nueva en `project_document_revisions`.
- Un archivo idéntico a la revisión vigente, comparado por SHA-256 y tamaño, responde con la revisión vigente y `created_revision=false`.
- Tratar el proyecto archivado como solo lectura: listar, previsualizar y descargar sí; cargar, renombrar, mover, enviar a papelera o restaurar no.
- Aplicar el límite de 2 GiB tanto por `Content-Length` cuando exista como durante lectura por chunks; no confiar únicamente en el encabezado.
- Bloquear extensiones ejecutables y de script aun cuando el tipo MIME aparente ser seguro.
- Las descargas ZIP deben generarse en un archivo temporal privado y eliminarse después de la respuesta, incluso si el cliente desconecta.
- Los errores de dominio conservan el formato actual `{error:{code,message,field,correlation_id}}` y mensajes simples en español.
- No añadir edición interna de DWG/RVT/PDF, OCR, antivirus externo, proveedores de nube ni permisos multiusuario en esta entrega.
- Antes del cierre, ejecutar suites completas backend/frontend, migración PostgreSQL real, build, lint, Playwright y una revisión visual en navegador.

---

## Task 1: Crear el puerto de almacenamiento y las defensas de nombres/tipos

**Files:**

- Create: `backend/app/documents/__init__.py`
- Create: `backend/app/documents/storage.py`
- Create: `backend/app/documents/security.py`
- Modify: `backend/app/core/config.py`
- Create: `backend/tests/test_document_storage.py`
- Modify: `.env.example`

- [x] **Step 1: Escribir las pruebas rojas del almacenamiento local**

Crear pruebas con `tmp_path` que fijen este contrato:

```text
test_local_storage_stages_hashes_and_promotes_without_visible_name
test_local_storage_rejects_stream_larger_than_configured_limit
test_local_storage_never_escapes_root
test_local_storage_quarantine_can_restore_or_purge
test_filename_policy_blocks_executable_and_script_extensions
test_preview_policy_only_allows_pdf_safe_images_and_plain_text
```

La primera prueba debe usar un nombre como `../../plano final.pdf`, comprobar SHA-256 y verificar que ninguna ruta almacenada contiene el nombre del usuario. La prueba de límite debe utilizar un stream sin `Content-Length`.

- [x] **Step 2: Ejecutar la prueba y confirmar RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_storage.py -q
```

Expected: error de importación de `app.documents.storage` o símbolos ausentes; no aceptar un fallo de infraestructura Docker.

- [x] **Step 3: Implementar el contrato de almacenamiento**

Definir en `storage.py`:

```python
@dataclass(frozen=True)
class StagedObject:
    staging_key: str
    size_bytes: int
    sha256: str

@dataclass(frozen=True)
class QuarantinedObject:
    original_key: str
    quarantine_key: str

@dataclass(frozen=True)
class QuarantineBatch:
    token: UUID
    entries: tuple[QuarantinedObject, ...]

class DocumentStorage(Protocol):
    def stage(self, stream: BinaryIO, *, max_bytes: int) -> StagedObject:
        raise NotImplementedError
    def commit(self, staged: StagedObject, storage_key: str) -> None:
        raise NotImplementedError
    def open(self, storage_key: str) -> BinaryIO:
        raise NotImplementedError
    def exists(self, storage_key: str) -> bool:
        raise NotImplementedError
    def discard_staged(self, staging_key: str) -> None:
        raise NotImplementedError
    def quarantine(self, storage_keys: Sequence[str], token: UUID) -> QuarantineBatch:
        raise NotImplementedError
    def restore(self, batch: QuarantineBatch) -> None:
        raise NotImplementedError
    def purge(self, batch: QuarantineBatch) -> None:
        raise NotImplementedError
```

Implementar `LocalDocumentStorage` con `Path.resolve()` y verificación `candidate.is_relative_to(root)`, chunks de 1 MiB, `hashlib.sha256`, escritura exclusiva, `os.replace` para promoción atómica y directorios privados `staging/`, `objects/` y `quarantine/`.

Definir en `security.py`:

```python
def validate_document_name(value: str) -> str:
    raise NotImplementedError
def normalized_name_key(value: str) -> str:
    raise NotImplementedError
def detected_preview_kind(filename: str, media_type: str | None,
                          sample: bytes) -> Literal["pdf", "image", "text"] | None:
    raise NotImplementedError
```

Rechazar caracteres de control y separadores, conservar un nombre humano limpio, normalizar clave con Unicode NFKC + `casefold`, y rechazar nombres vacíos, `.`/`..`, nombres reservados de Windows, páginas activas, extensiones ejecutables o de script. La vista previa exige además firma válida de PDF/imagen o decodificación UTF-8 segura; el MIME enviado por el navegador nunca decide por sí solo.

Añadir a `Settings`:

```python
document_storage_root: str = "/data/project-files"
document_max_file_bytes: int = 2_147_483_648
document_trash_retention_days: int = 30
document_zip_max_selection: int = 2_000
```

Reflejar las cuatro variables en `.env.example`.

- [x] **Step 4: Ejecutar focales y confirmar GREEN**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_storage.py -q
```

Expected: todas pasan; los archivos temporales de la prueba quedan solo bajo `tmp_path`.

- [x] **Step 5: Commit**

```powershell
git add backend/app/documents backend/app/core/config.py backend/tests/test_document_storage.py .env.example
git commit -m "feat: add private document storage port"
```

---

## Task 2: Crear el modelo 3FN, la migración 0010 y el catálogo de categorías

**Files:**

- Create: `backend/app/documents/models.py`
- Create: `backend/app/documents/seed.py`
- Create: `backend/migrations/versions/0010_project_document_vault.py`
- Modify: `backend/app/core/models.py`
- Modify: `backend/app/core/seed.py`
- Modify: `backend/tests/conftest.py`
- Modify: `backend/tests/test_schema.py`
- Modify: `backend/tests/test_migrations.py`
- Create: `backend/tests/test_document_models.py`

- [x] **Step 1: Escribir pruebas rojas de metadatos y migración**

Fijar tablas, claves únicas, índices, checks y acciones `ON DELETE`:

```python
EXPECTED_DOCUMENT_TABLES = {
    "document_categories", "project_folders", "project_documents",
    "project_document_revisions", "document_tags", "project_document_tags",
}
```

Probar como mínimo:

- carpeta única por `(project_id, parent_id, normalized_name)` mientras no esté en papelera;
- documento único por `(project_id, folder_id, normalized_name)` mientras esté activo;
- revisión única por `(document_id, revision_number)` y `size_bytes >= 0`;
- tags compartidos con nombre normalizado único;
- tabla puente única `(document_id, tag_id)`;
- cascada desde proyecto/documento y `SET NULL` para categoría o autor de revisión cuando corresponda;
- índices que comienzan por cada FK usada para cascada;
- Alembic con una sola cabeza `0010` y upgrade/downgrade sobre PostgreSQL.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_models.py tests/test_schema.py tests/test_migrations.py -q
```

Expected: faltan las tablas y la cabeza aún es `0009`.

- [x] **Step 3: Implementar modelos normalizados**

Crear exactamente estas entidades:

```text
DocumentCategory(id, key, name, description, sort_order, is_active, created_at, updated_at)
ProjectFolder(id, project_id, category_id, parent_id, name, normalized_name,
              deleted_at, purge_after, created_at, updated_at, row_version)
ProjectDocument(id, project_id, folder_id, category_id, title, normalized_title,
                description, deleted_at, purge_after, created_at, updated_at,
                row_version)
ProjectDocumentRevision(id, document_id, revision_number, storage_key,
                        original_filename, media_type, safe_extension, size_bytes,
                        sha256, note, uploaded_by, created_at)
DocumentTag(id, project_id, name, normalized_name, created_at)
ProjectDocumentTag(document_id, tag_id)
```

`project_documents` no contiene `current_revision_id`: la revisión vigente se obtiene por `MAX(revision_number)` para evitar doble fuente de verdad. Tampoco contiene columnas de alcance duplicadas: `folder_id` y `parent_id` siguen siendo nullable para representar la raíz. Claves foráneas compuestas garantizan que padre/carpeta compartan proyecto y categoría.

La migración debe crear índices parciales activos en PostgreSQL:

```sql
UNIQUE (project_id, category_id, normalized_name) WHERE parent_id IS NULL AND deleted_at IS NULL
UNIQUE (project_id, category_id, parent_id, normalized_name) WHERE parent_id IS NOT NULL AND deleted_at IS NULL
UNIQUE (project_id, category_id, normalized_title) WHERE folder_id IS NULL AND deleted_at IS NULL
UNIQUE (project_id, category_id, folder_id, normalized_title) WHERE folder_id IS NOT NULL AND deleted_at IS NULL
```

Crear los mismos cuatro índices parciales en SQLite y PostgreSQL. Separar raíz y nivel anidado evita la semántica de `NULL` sin almacenar valores derivados y conserva 3FN.

- [x] **Step 4: Sembrar categorías idempotentes**

Crear `documents.seed.DOCUMENT_CATEGORIES` y `seed_document_categories(session)`, e invocarlo desde `core.seed.main` y el fixture de tests, con claves estables:

```text
cad, bim, costs, reports, legal, survey, media, schedule, deliverables, other
```

Usar UUID constantes por clave, nombres visibles en español y `sort_order` estable. La migración inserta las mismas filas con `ON CONFLICT (key) DO UPDATE`; el seed de aplicación hace upsert equivalente por SQLAlchemy. Ejecutar el seed dos veces en la prueba y comprobar que no duplica ni cambia UUID existentes.

- [x] **Step 5: Registrar metadatos y ejecutar migración real**

Importar `app.documents.models` al final de `app/core/models.py`. Ejecutar:

```powershell
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
docker compose exec backend alembic heads
.\.venv\Scripts\python.exe -m pytest tests/test_document_models.py tests/test_schema.py tests/test_migrations.py -q
```

Expected: current/head `0010`; todas las pruebas focales pasan.

- [x] **Step 6: Commit**

```powershell
git add backend/app/documents/models.py backend/app/documents/seed.py backend/migrations/versions/0010_project_document_vault.py backend/app/core/models.py backend/app/core/seed.py backend/tests/conftest.py backend/tests/test_document_models.py backend/tests/test_schema.py backend/tests/test_migrations.py
git commit -m "feat: add normalized project document schema"
```

---

## Task 3: Exponer categorías, navegación y carpetas aisladas por proyecto

**Files:**

- Create: `backend/app/documents/schemas.py`
- Create: `backend/app/documents/repository.py`
- Create: `backend/app/documents/service.py`
- Create: `backend/app/documents/router.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_documents_api.py`

- [x] **Step 1: Escribir contratos API rojos**

Crear fixtures para dos proyectos y probar:

```text
GET    /api/v1/projects/{project_id}/documents/categories
GET    /api/v1/projects/{project_id}/documents/items
GET    /api/v1/projects/{project_id}/documents/folders
POST   /api/v1/projects/{project_id}/documents/folders
PATCH  /api/v1/projects/{project_id}/documents/folders/{folder_id}
```

`GET items` acepta `category_id`, `folder_id`, `q`, `type=all|folder|document`, `sort=name_asc|name_desc|updated_desc`, `include_deleted=false`, `limit=50`, `offset=0`; devuelve:

```json
{
  "items": [],
  "limit": 50,
  "offset": 0,
  "total": 0,
  "storage": {"used_bytes": 0, "document_count": 0, "deleted_count": 0}
}
```

Probar que un ID de carpeta perteneciente al proyecto B enviado por una ruta del proyecto A responde 404, no filtra datos y no revela el nombre de B. Probar colisiones normalizadas, ciclo de carpetas, mover una carpeta dentro de sí misma, proyecto archivado y `row_version` obsoleto.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_documents_api.py -q
```

Expected: rutas 404 porque el router aún no está registrado.

- [x] **Step 3: Implementar schemas y repositorio**

Definir schemas:

```python
DocumentCategoryRead
ProjectFolderCreate(name: str, parent_id: UUID | None)
ProjectFolderUpdate(name: str | None, parent_id: UUID | None, row_version: int)
ProjectFolderRead
DocumentRevisionRead
ProjectDocumentRead
DocumentItemRead(kind: Literal["folder", "document"], folder, document)
ProjectStorageSummary
DocumentItemPage
```

Todas las respuestas documentales deben omitir `storage_key` y `normalized_name`. `ProjectDocumentRead` incorpora `current_revision`, `revision_count`, `tags` y `category` por modelos de lectura, no por diccionarios libres.

Definir funciones de repositorio con alcance obligatorio:

```python
list_category_counts(session, project_id)
get_folder(session, project_id, folder_id, *, for_update=False, include_deleted=False)
list_folders(session, project_id, category_id, parent_id, *, include_deleted=False)
list_item_references(session, *, project_id, category_id, folder_id, query,
                     item_type, sort, include_deleted, limit, offset)
project_storage_values(session, project_id)
folder_contains(session, project_id, folder_id, candidate_parent_id) -> bool
```

Las consultas de lectura deben precargar categoría, tags y revisión vigente en un número constante de consultas por página.

- [x] **Step 4: Implementar reglas y router**

Crear `require_document_project(session, project_id, mutation: bool, for_update=False)`; incluir archivados para lectura y rechazar mutación con:

```text
PROJECT_ARCHIVED_READ_ONLY — “Esta obra está archivada; puedes consultar y descargar sus archivos, pero no modificarlos.”
```

Usar errores:

```text
DOCUMENT_FOLDER_NOT_FOUND (404)
DOCUMENT_FOLDER_NAME_EXISTS (409, field=name)
DOCUMENT_FOLDER_CYCLE (409, field=parent_id)
DOCUMENT_VERSION_CONFLICT (409, field=row_version)
```

Bloquear y refrescar proyecto/carpeta antes de comparar e incrementar `row_version`; auditar create/update/move con snapshots humanos. Registrar `project_documents_router` en `main.py`; categorías y demás recursos documentales viven bajo el proyecto de la URL.

- [x] **Step 5: Ejecutar focales y regresión de proyectos**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_documents_api.py tests/test_projects.py -q
```

Expected: todas pasan, incluidas las pruebas de aislamiento entre obras.

- [x] **Step 6: Commit**

```powershell
git add backend/app/documents backend/app/main.py backend/tests/test_documents_api.py
git commit -m "feat: add project document navigation API"
```

---

## Task 4: Implementar carga multipart, revisiones automáticas y descarga segura

**Files:**

- Modify: `backend/pyproject.toml`
- Modify: `backend/app/documents/schemas.py`
- Modify: `backend/app/documents/repository.py`
- Modify: `backend/app/documents/service.py`
- Modify: `backend/app/documents/router.py`
- Create: `backend/tests/test_document_uploads.py`
- Create: `backend/app/documents/dependencies.py`

- [x] **Step 1: Escribir pruebas rojas de carga y revisión**

Probar sobre almacenamiento temporal real:

```text
POST /api/v1/projects/{project_id}/documents/upload
POST /api/v1/projects/{project_id}/documents/{document_id}/revisions
GET  /api/v1/projects/{project_id}/documents/{document_id}
GET  /api/v1/projects/{project_id}/documents/{document_id}/revisions
GET  /api/v1/projects/{project_id}/documents/{document_id}/download
GET  /api/v1/projects/{project_id}/documents/{document_id}/revisions/{revision_id}/download
GET  /api/v1/projects/{project_id}/documents/{document_id}/revisions/{revision_id}/preview
```

La carga usa multipart con campos `file`, `folder_id`, `category_id`, `description`. Las pruebas deben cubrir:

- primera carga crea documento y revisión 1;
- mismo nombre normalizado y contenido distinto crea revisión 2;
- mismo nombre y mismo hash no crea revisión;
- mismo nombre en otra carpeta crea otro documento;
- endpoint explícito de revisión exige que el documento pertenezca al proyecto de la URL;
- dos cargas del mismo nombre quedan serializadas por el bloqueo del proyecto y reciben revisiones consecutivas sin duplicar;
- límite con/sin `Content-Length`, archivo vacío, extensión bloqueada y nombre traversal;
- fallo de DB después de staging elimina staging;
- fallo de promoción compensa la transacción y no deja fila huérfana;
- descarga actual/anterior conserva nombre visible y bytes exactos;
- preview solo permite PDF, PNG/JPEG/WebP/GIF no SVG y texto UTF-8 limitado;
- media type proviene de política servidor + extensión, nunca basta el valor del navegador.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_uploads.py -q
```

Expected: multipart/rutas aún no existen.

- [x] **Step 3: Añadir multipart y dependencia de almacenamiento**

Añadir `python-multipart>=0.0.20,<1` a dependencias. En `dependencies.py`:

```python
@lru_cache
def get_document_storage() -> DocumentStorage:
    settings = get_settings()
    return LocalDocumentStorage(Path(settings.document_storage_root))
```

En tests, sobrescribir la dependencia con una instancia por `tmp_path`. No usar el volumen real durante pytest.

- [x] **Step 4: Implementar el flujo staging → DB corta → promoción**

`upload_document` debe:

1. validar proyecto, carpeta, categoría y nombre;
2. stagear mientras calcula hash y límite fuera de la transacción de filas;
3. bloquear por proyecto/carpeta y buscar documento activo por nombre normalizado;
4. bloquear el documento si existe y calcular `MAX(revision_number)+1`;
5. devolver la vigente si tamaño+hash coinciden;
6. insertar documento/revisión con clave opaca definitiva;
7. promover mediante operación atómica;
8. hacer flush/auditoría/commit;
9. eliminar staging o compensar archivo promovido ante cualquier excepción.

Para PostgreSQL, serializar las cargas con el bloqueo transaccional del proyecto y, cuando ya existe, del documento. Esta primera versión favorece integridad simple sobre concurrencia máxima; el almacenamiento definitivo se confirma atómicamente y se compensa si la transacción falla.

Definir respuesta:

```python
class DocumentUploadRead(BaseModel):
    document: ProjectDocumentRead
    revision: DocumentRevisionRead
    is_new_document: bool
    created_revision: bool
    storage: ProjectStorageSummary
```

- [x] **Step 5: Implementar streaming de download/preview**

Usar `StreamingResponse`, `Content-Length`, `Content-Type`, `X-Content-Type-Options: nosniff`, `Content-Disposition` con `filename` ASCII y `filename*` UTF-8. No admitir `Range` en esta primera entrega; responder archivo completo. Para texto, rechazar bytes no UTF-8 y limitar preview a 1 MiB. Para imágenes/PDF usar `Content-Disposition: inline`; para formatos técnicos, `attachment`.

Errores mínimos:

```text
DOCUMENT_FILE_TOO_LARGE (413)
DOCUMENT_FILE_TYPE_BLOCKED (415)
DOCUMENT_FILE_EMPTY (422)
DOCUMENT_REVISION_NOT_FOUND (404)
DOCUMENT_STORAGE_MISSING (409)
DOCUMENT_PREVIEW_UNAVAILABLE (415)
```

- [x] **Step 6: Ejecutar focales y suite backend parcial**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_uploads.py tests/test_documents_api.py tests/test_document_storage.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_schema.py tests/test_migrations.py -q
```

Expected: todas pasan; ningún `storage_key` aparece en JSON ni logs de prueba.

- [x] **Step 7: Commit**

```powershell
git add backend/pyproject.toml backend/app/documents backend/tests/test_document_uploads.py docs/superpowers/plans/2026-08-09-project-document-vault.md
git commit -m "feat: upload and version project documents"
```

---

## Task 5: Implementar selección, ZIP individual/completo y manifiesto

**Files:**

- Create: `backend/app/documents/archive.py`
- Modify: `backend/app/documents/schemas.py`
- Modify: `backend/app/documents/repository.py`
- Modify: `backend/app/documents/service.py`
- Modify: `backend/app/documents/router.py`
- Create: `backend/tests/test_document_archives.py`

- [x] **Step 1: Escribir pruebas rojas del contenido ZIP**

Fijar endpoints:

```text
POST /api/v1/projects/{project_id}/documents/download.zip
GET  /api/v1/projects/{project_id}/documents/download-all.zip?include_history=false
```

El POST recibe:

```json
{
  "document_ids": ["uuid"],
  "folder_ids": ["uuid"],
  "include_history": false
}
```

Inspeccionar el ZIP con `zipfile.ZipFile` y probar:

- rutas lógicas de carpetas, nunca UUID ni rutas físicas;
- un folder incluye descendientes;
- selección mixta deduplica documentos;
- por defecto solo revisión vigente;
- `include_history=true` coloca anteriores en `_historial/<nombre>/revision-0001/`;
- nombres repetidos o equivalentes tras saneamiento reciben sufijo estable ` (2)`;
- `manifesto-arquiplanet.json` contiene proyecto, documento, revisión, SHA-256, tamaño y ruta ZIP;
- IDs de otro proyecto responden 404;
- selección vacía, más de 2.000 documentos y storage faltante fallan sin ZIP parcial;
- el archivo temporal se elimina al cerrar la respuesta y también ante error.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_archives.py -q
```

Expected: rutas 404 y módulo `archive` ausente.

- [x] **Step 3: Implementar constructor determinista de ZIP**

Definir:

```python
@dataclass(frozen=True)
class ArchiveEntry:
    revision_id: UUID
    storage_key: str
    archive_path: str
    size_bytes: int
    sha256: str

@dataclass(frozen=True)
class PreparedArchive:
    path: Path
    download_name: str
    size_bytes: int

def build_archive(storage: DocumentStorage, entries: Sequence[ArchiveEntry],
                  manifest: dict[str, object], temp_root: Path) -> PreparedArchive:
    raise NotImplementedError
```

Ordenar por ruta normalizada/documento/revisión para resultados repetibles. Usar `ZIP_STORED` para BIM/CAD ya comprimidos o mayores a 100 MiB y `ZIP_DEFLATED` para texto/PDF/imágenes pequeñas. No cargar un archivo entero a RAM.

- [x] **Step 4: Implementar servicio y respuesta con cleanup**

Expandir selección con consultas delimitadas por proyecto. Rechazar elementos en papelera salvo que una futura ruta específica lo autorice. Enviar `FileResponse` con una `BackgroundTask` que elimine el temporal; envolver construcción con `try/finally`.

- [x] **Step 5: Ejecutar focales y confirmar GREEN**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_archives.py tests/test_document_uploads.py -q
```

Expected: ZIP y cleanup pasan con archivos de prueba pequeños y uno generado por streaming.

- [x] **Step 6: Commit**

```powershell
git add backend/app/documents backend/tests/test_document_archives.py
git commit -m "feat: export selected project files as zip"
```

---

## Task 6: Implementar etiquetas, movimientos masivos, papelera y ciclo de vida del proyecto

**Files:**

- Modify: `backend/app/documents/schemas.py`
- Modify: `backend/app/documents/repository.py`
- Modify: `backend/app/documents/service.py`
- Create: `backend/app/documents/lifecycle.py`
- Modify: `backend/app/documents/router.py`
- Modify: `backend/app/projects/router.py`
- Modify: `backend/app/projects/service.py`
- Create: `backend/tests/test_document_lifecycle.py`
- Modify: `backend/tests/test_projects.py`

- [x] **Step 1: Escribir pruebas rojas de mutaciones y papelera**

Fijar endpoints:

```text
PATCH  /projects/{project_id}/documents/{document_id}
POST   /projects/{project_id}/documents/bulk/move
POST   /projects/{project_id}/documents/trash
POST   /projects/{project_id}/documents/restore
GET    /projects/{project_id}/documents/trash
DELETE /projects/{project_id}/documents/trash/{kind}/{item_id}
```

El PATCH permite `name`, `description`, `folder_id`, `category_id`, `tag_names`, `row_version`. Los bulk usan listas separadas `document_ids` y `folder_ids`, más `row_versions` por ID.

Probar:

- crear/reusar tags por nombre normalizado y reemplazar asociación sin duplicar;
- movimiento masivo atómico: una colisión revierte todo;
- enviar folder a papelera oculta descendientes y conserva padre anterior;
- restaurar al padre original si existe; si no, a raíz;
- conflicto al restaurar ofrece `DOCUMENT_RESTORE_NAME_CONFLICT` sin renombrar solo;
- purga antes de 30 días responde 409;
- purga vencida pone bytes en cuarentena, borra DB, commit y luego purga cuarentena;
- rollback DB restaura cuarentena;
- proyecto archivado bloquea toda mutación y conserva downloads;
- borrar proyecto con solo archivos permitidos elimina catálogo en cascada y bytes;
- un error al preparar almacenamiento impide borrar el proyecto;
- escrituras concurrentes usan locks `Project → Folder → Document` sin orden inverso.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_lifecycle.py tests/test_projects.py -q
```

Expected: rutas y lifecycle ausentes.

- [x] **Step 3: Implementar tags y operaciones masivas**

Normalizar tags NFKC/casefold, máximo 20 por documento y 60 caracteres por tag. Bloquear las filas objetivo en orden UUID estable. Validar todo el lote antes de aplicar cambios. Escribir un evento audit por documento/folder afectado y un evento resumen con el mismo `correlation_id`.

- [x] **Step 4: Implementar papelera sin mover bytes**

Al enviar a papelera, actualizar `deleted_at` y `purge_after` en todo el subárbol sin cambiar `parent_id` ni `folder_id`; los bytes conservan claves opacas. La lista normal excluye cualquier elemento cuyo ancestro esté en papelera. La vista papelera presenta solo raíces de cada grupo para evitar doble selección accidental.

La purga manual verifica:

```python
now >= purge_after
```

No crear un job automático en esta entrega.

- [x] **Step 5: Integrar eliminación de proyecto con cuarentena compensable**

En `lifecycle.py` definir:

```python
@dataclass(frozen=True)
class ProjectDocumentDeletion:
    project_id: UUID
    quarantined: Sequence[QuarantinedObject]

def prepare_project_deletion(session, storage, project_id) -> ProjectDocumentDeletion:
    raise NotImplementedError
def restore_project_deletion(storage, prepared) -> None:
    raise NotImplementedError
def finalize_project_deletion(storage, prepared) -> None:
    raise NotImplementedError
```

Completar `prepare_project_deletion` con cuerpo real en implementación; la firma del plan se fija sin simular su lógica. Modificar `projects.router.delete_project` para inyectar `storage: Annotated[DocumentStorage, Depends(get_document_storage)]` y pasarlo explícitamente a `projects.service.delete_project`. El servicio prepara cuarentena antes de `session.delete`, hace un único commit para datos, restaura cuarentena ante rollback y purga después del commit. Mantener intactas las protecciones existentes de ejecución oficial, cronograma oficial e inventario publicado.

- [x] **Step 6: Ejecutar focales y regresión de integridad**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_lifecycle.py tests/test_projects.py tests/test_schedules.py tests/test_inventory.py -q
```

Expected: todas pasan y la prueba de borrado verifica DB y filesystem.

- [x] **Step 7: Commit**

```powershell
git add backend/app/documents backend/app/projects/router.py backend/app/projects/service.py backend/tests/test_document_lifecycle.py backend/tests/test_projects.py
git commit -m "feat: add document trash and project lifecycle"
```

---

## Task 7: Persistir archivos en Docker y documentar backup/restauración

**Files:**

- Modify: `docker-compose.yml`
- Modify: `backend/Dockerfile`
- Modify: `frontend/nginx.conf`
- Modify: `.env.example`
- Create: `scripts/backup-local.ps1`
- Create: `scripts/restore-local.ps1`
- Create: `backend/tests/test_document_deployment.py`

- [x] **Step 1: Escribir prueba roja de configuración desplegable**

La prueba debe parsear Compose/Nginx/Dockerfile y exigir:

- volumen nombrado `project_files_data` montado en `/data/project-files`;
- backend con `DOCUMENT_STORAGE_ROOT` y límite 2 GiB;
- directorio creado y perteneciente al usuario `arquiplanet` antes de `USER`;
- Nginx `client_max_body_size 2048m`, `proxy_request_buffering off`, timeouts de carga y descarga de al menos 3600 s;
- scripts que respalden PostgreSQL y volumen en el mismo directorio fechado y escriban checksums.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_document_deployment.py -q
```

Expected: falta volumen/configuración.

- [x] **Step 3: Implementar volumen y permisos**

En Compose:

```yaml
backend:
  environment:
    DOCUMENT_STORAGE_ROOT: /data/project-files
    DOCUMENT_MAX_FILE_BYTES: ${DOCUMENT_MAX_FILE_BYTES:-2147483648}
    DOCUMENT_TRASH_RETENTION_DAYS: ${DOCUMENT_TRASH_RETENTION_DAYS:-30}
  volumes:
    - project_files_data:/data/project-files

volumes:
  postgres_data:
  project_files_data:
```

Crear `/data/project-files/{objects,staging,quarantine}` con propiedad del usuario no-root en la imagen.

- [x] **Step 4: Implementar backup y restore coherentes**

`backup-local.ps1 -OutputDirectory <ruta>` debe:

1. validar targets absolutos;
2. ejecutar `pg_dump` dentro de `db`;
3. crear un tar del volumen `project_files_data` mediante contenedor temporal read-only;
4. generar `manifest.json` con fecha, versión Alembic, nombres y SHA-256;
5. no borrar backups anteriores.

`restore-local.ps1 -BackupDirectory <ruta>` debe validar manifiesto/checksums, exigir confirmación salvo `-Force`, detener backend/frontend, restaurar DB y volumen, correr Alembic y reiniciar. Nunca usar rutas amplias ni borrados recursivos calculados sin validación.

- [x] **Step 5: Reconstruir y probar persistencia real**

```powershell
docker compose build backend frontend
docker compose up -d
docker compose exec backend alembic upgrade head
.\.venv\Scripts\python.exe -m pytest tests/test_document_deployment.py -q
docker compose restart backend
docker compose exec backend python -c "from pathlib import Path; assert Path('/data/project-files').is_dir()"
```

Expected: servicios healthy y volumen sigue presente tras reiniciar backend.

- [x] **Step 6: Commit**

```powershell
git add docker-compose.yml backend/Dockerfile frontend/nginx.conf .env.example scripts backend/tests/test_document_deployment.py
git commit -m "feat: persist and back up project files"
```

---

## Task 8: Crear cliente TypeScript de archivos, cargas con progreso y descargas

**Files:**

- Modify: `frontend/src/shared/types.ts`
- Modify: `frontend/src/shared/api.ts`
- Create: `frontend/src/modules/documents/documentApi.ts`
- Create: `frontend/src/modules/documents/documentDownload.ts`
- Create: `frontend/tests/documentApi.test.ts`

- [x] **Step 1: Escribir pruebas rojas del cliente**

Probar:

- `request` no agrega `Content-Type: application/json` a `FormData`;
- `uploadDocument` usa `XMLHttpRequest`, informa progreso 0–100 y propaga `ApiError` del envelope;
- cancelar una carga llama `xhr.abort()` y devuelve estado cancelado, no error de negocio;
- `downloadDocument`, `downloadSelection` y `downloadAll` crean/revocan object URL y usan el nombre de `Content-Disposition`;
- selección ZIP se envía como JSON y un error JSON no se descarga como archivo;
- todas las rutas incluyen `projectId` explícito.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
docker compose run --rm frontend npm test -- --run tests/documentApi.test.ts
```

Expected: imports/funciones ausentes o cabecera multipart incorrecta.

- [x] **Step 3: Añadir tipos estrictos**

Definir en `shared/types.ts`:

```typescript
type DocumentPreviewKind = "pdf" | "image" | "text";
interface DocumentCategory { id: string; key: string; name: string; sort_order: number; }
interface ProjectFolder { id: string; project_id: string; category_id: string; parent_id: string | null; name: string; row_version: number; deleted_at: string | null; purge_after: string | null; }
interface DocumentRevision { id: string; revision_number: number; original_filename: string; media_type: string | null; extension: string; size_bytes: number; sha256: string; preview_kind: DocumentPreviewKind | null; created_at: string; }
interface ProjectDocument { id: string; project_id: string; folder_id: string | null; category: DocumentCategory; title: string; description: string | null; row_version: number; deleted_at: string | null; purge_after: string | null; current_revision: DocumentRevision; revision_count: number; tags: DocumentTag[]; }
interface DocumentItemPage { items: DocumentItem[]; page: number; page_size: number; total: number; storage: ProjectStorageSummary; }
interface UploadProgress { loaded: number; total: number | null; percent: number | null; }
```

No usar `any` ni replicar `storage_key`.

- [x] **Step 4: Implementar helpers HTTP**

Modificar `request` para añadir JSON solo cuando body no sea `FormData`. Exponer `requestBlobWithName`. En `documentApi.ts`, mantener una función por endpoint y construir query strings con `URLSearchParams`. La carga XHR recibe `AbortSignal` y callback `onProgress`.

- [x] **Step 5: Ejecutar pruebas y lint focal**

```powershell
docker compose run --rm frontend npm test -- --run tests/documentApi.test.ts
docker compose run --rm frontend npm run lint -- --quiet
```

Expected: pruebas y lint pasan.

- [x] **Step 6: Commit**

```powershell
git add frontend/src/shared/types.ts frontend/src/shared/api.ts frontend/src/modules/documents/documentApi.ts frontend/src/modules/documents/documentDownload.ts frontend/tests/documentApi.test.ts
git commit -m "feat: add typed project document client"
```

---

## Task 9: Construir la bóveda visual con drag-and-drop y navegación simple

**Files:**

- Create: `frontend/src/modules/documents/ProjectFilesPage.tsx`
- Create: `frontend/src/modules/documents/DocumentSidebar.tsx`
- Create: `frontend/src/modules/documents/DocumentWorkspace.tsx`
- Create: `frontend/src/modules/documents/DocumentDetailPanel.tsx`
- Create: `frontend/src/modules/documents/UploadQueue.tsx`
- Create: `frontend/src/modules/documents/DocumentsEmptyState.tsx`
- Modify: `frontend/src/app/App.tsx`
- Modify: `frontend/src/modules/projects/ProjectDashboard.tsx`
- Modify: `frontend/src/styles/global.css`
- Create: `frontend/tests/documents.test.tsx`

- [x] **Step 1: Escribir pruebas rojas del flujo principal**

Con Testing Library probar:

- `/projects/:projectId/files` carga proyecto, categorías, carpetas e items de ese ID;
- el tablero muestra módulo `05 Archivos` con enlace directo a la obra;
- estado vacío ofrece “Subir archivos” y “Crear carpeta” sin códigos internos;
- drag enter muestra zona activa; drop encola varios archivos;
- cada carga presenta nombre, tamaño, progreso, éxito/error y botón cancelar/reintentar;
- elegir carpeta/categoría/búsqueda actualiza consulta sin perder selección del proyecto;
- grid/list es conmutable y persiste solo como preferencia local;
- click de fila abre detalles; doble click de folder navega;
- proyecto archivado muestra banda solo lectura y oculta mutaciones;
- archivos técnicos muestran “Descargar”; PDF/imagen/texto muestran “Vista previa”;
- todos los controles tienen nombre accesible y funcionan por teclado.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
docker compose run --rm frontend npm test -- --run tests/documents.test.tsx
```

Expected: componentes/ruta ausentes.

- [x] **Step 3: Implementar composición de página**

`ProjectFilesPage` mantiene solo estado de navegación y selección; TanStack Query conserva datos remotos. Estructura escritorio:

```text
PageHeader: Archivos de la obra | búsqueda | Subir | Nueva carpeta
Sidebar: Todo / categorías / árbol de carpetas / Papelera / uso
Workspace: breadcrumbs / vista / selección / items / dropzone
DetailPanel: metadatos / revisión vigente / historial / acciones
UploadQueue: cargas activas, progreso, cancelar, reintentar
```

En móvil, sidebar y detalle se abren como paneles, el workspace ocupa todo el ancho y la selección usa una barra fija inferior. Usar `<button>` para acciones y `<a>`/`Link` solo para navegación.

- [x] **Step 4: Implementar carga directa y actualización de consultas**

El selector oculto acepta múltiples archivos; no usar un `accept` restrictivo que oculte DWG/RVT. Cada archivo conserva su propio `AbortController`. Al completar, invalidar `document-items`, `document-folders` y `document-detail` del proyecto; no invalidar consultas globales ajenas.

Los errores deben aparecer junto al archivo:

```text
“El archivo supera el límite de 2 GB.”
“Este tipo de archivo puede ejecutar programas y no se admite.”
“Ya existe otro elemento con ese nombre en esta carpeta.”
“La obra está archivada y es de solo lectura.”
```

- [x] **Step 5: Aplicar diseño visual y responsive**

Reutilizar tokens existentes. Añadir estilos scoped `.documents-*` con tipografía legible, filas mínimas de 44 px, foco visible, contraste AA, truncado con `title`, skeletons estables y estados drag/error/success que no dependan solo del color. No añadir una librería de íconos; reutilizar símbolos/iconos existentes con `aria-hidden` y texto visible.

- [x] **Step 6: Ejecutar prueba, build y lint**

```powershell
docker compose run --rm frontend npm test -- --run tests/documents.test.tsx
docker compose run --rm frontend npm run build
docker compose run --rm frontend npm run lint -- --quiet
```

Expected: pruebas, TypeScript, Vite y ESLint verdes.

- [x] **Step 7: Commit**

```powershell
git add frontend/src/modules/documents frontend/src/app/App.tsx frontend/src/modules/projects/ProjectDashboard.tsx frontend/src/styles/global.css frontend/tests/documents.test.tsx
git commit -m "feat: add project document vault interface"
```

---

## Task 10: Completar selección masiva, historial, preview y papelera en la UI

**Files:**

- Modify: `frontend/src/modules/documents/ProjectFilesPage.tsx`
- Modify: `frontend/src/modules/documents/DocumentWorkspace.tsx`
- Modify: `frontend/src/modules/documents/DocumentDetailPanel.tsx`
- Create: `frontend/src/modules/documents/DocumentPreview.tsx`
- Create: `frontend/src/modules/documents/DocumentTrashView.tsx`
- Modify: `frontend/src/modules/documents/documentApi.ts`
- Modify: `frontend/tests/documents.test.tsx`

- [x] **Step 1: Añadir pruebas rojas de flujos avanzados**

Probar:

- selección con checkboxes, Shift para rango visible y “Seleccionar página”;
- descargar seleccionados envía documentos/folders correctos;
- “Descargar toda la obra” permite marcar “Incluir historial” y confirma tamaño estimado;
- mover varios exige destino y muestra conflicto sin perder selección;
- panel detalle renombra, cambia categoría, edita descripción/tags con `row_version`;
- subir “Nueva revisión” al documento seleccionado no crea otro documento;
- historial descarga revisión antigua;
- modal preview usa URL segura del backend, tiene título, cerrar/Escape y nunca intenta renderizar DWG/RVT;
- papelera restaura, informa días restantes y bloquea eliminación definitiva antes de 30 días;
- confirmación de purga nombra el elemento y explica irreversibilidad;
- respuestas 409 refrescan elemento y explican conflicto de edición.

- [x] **Step 2: Ejecutar y confirmar RED**

```powershell
docker compose run --rm frontend npm test -- --run tests/documents.test.tsx
```

Expected: controles avanzados ausentes.

- [x] **Step 3: Implementar acciones masivas y edición optimista segura**

No aplicar optimistic update a papelera/purga. Para nombre, descripción, categoría y tags se permite optimistic update con rollback e invalidación final. En cada mutación enviar la versión leída. Cuando el backend responda `DOCUMENT_VERSION_CONFLICT`, refrescar y mostrar “Otra operación actualizó este archivo; revisa los datos nuevos.”

- [x] **Step 4: Implementar preview e historial**

`DocumentPreview` obtiene un blob autenticado mediante `documentApi`, crea URL de objeto y la revoca al cerrar/cambiar. Renderizar:

- PDF en `<iframe title="Vista previa de …">`;
- imagen en `<img alt="Vista previa de …">`;
- texto en `<pre>` después de recibir string UTF-8;
- formatos técnicos: ficha con extensión, tamaño, hash abreviado y botón descarga.

- [x] **Step 5: Implementar papelera y confirmaciones**

Mostrar roots de papelera, fecha de eliminación y `eligible_for_purge_at` provisto por API. Deshabilitar purga antes de esa fecha. Restauración conserva selección solo si el elemento sigue visible en la vista actual.

- [x] **Step 6: Ejecutar focales y suite frontend completa**

```powershell
docker compose run --rm frontend npm test -- --run tests/documents.test.tsx tests/documentApi.test.ts
docker compose run --rm frontend npm test -- --run
docker compose run --rm frontend npm run build
docker compose run --rm frontend npm run lint -- --quiet
```

Expected: suite completa, build y lint verdes.

- [x] **Step 7: Commit**

```powershell
git add frontend/src/modules/documents frontend/tests/documents.test.tsx
git commit -m "feat: complete document vault workflows"
```

---

## Task 11: Validar la app real con Playwright y PostgreSQL

**Files:**

- Create: `frontend/e2e/documents.spec.ts`
- Create: `frontend/e2e/fixtures/plano-demo.pdf`
- Create: `frontend/e2e/fixtures/modelo-demo.ifc`
- Modify: `frontend/playwright.config.ts`
- Create: `backend/tests/test_documents_e2e_support.py`

- [x] **Step 1: Escribir el E2E rojo de una obra real**

El test debe:

1. crear una obra por API o usar una fixture aislada;
2. abrir su tablero y entrar por “Archivos”;
3. crear `Diseño/Entregables`;
4. arrastrar PDF e IFC;
5. observar progreso y éxito;
6. previsualizar PDF;
7. verificar que IFC solo ofrece descarga;
8. subir un PDF del mismo nombre con bytes distintos y ver revisión 2;
9. descargar revisión 1 y comprobar bytes;
10. seleccionar ambos y descargar ZIP, inspeccionarlo con Node `adm-zip` no se añadirá: usar `node:zlib` no basta para ZIP, por lo que el test valida nombre/status y la integridad profunda queda en backend;
11. mover a papelera, restaurar y confirmar visibilidad;
12. recargar la página y comprobar persistencia.

- [x] **Step 2: Ejecutar y confirmar RED funcional**

```powershell
docker compose up -d --build
docker compose exec backend alembic upgrade head
docker compose run --rm frontend npm run e2e -- frontend/e2e/documents.spec.ts
```

Expected: inicialmente falla en el primer comportamiento todavía no reconciliado; el fallo debe señalar producto/UI, no ausencia del browser.

- [x] **Step 3: Corregir exclusivamente defectos descubiertos por E2E**

Aplicar ciclo TDD en el test unitario/backend correspondiente antes de cada fix. No ampliar el alcance. Verificar en DevTools/Playwright que:

- ningún endpoint documental responde 404/500 inesperado;
- no hay errores de consola React;
- los botones Subir, Nueva carpeta, Descargar, Mover, Papelera, Restaurar y Reintentar funcionan;
- no se filtran rutas físicas en red/DOM;
- la UI sigue operable a 390×844 y 1440×900.

- [x] **Step 4: Ejecutar E2E y captura visual**

```powershell
docker compose run --rm frontend npm run e2e -- frontend/e2e/documents.spec.ts
```

Expected: Playwright verde en Chromium. Guardar screenshots/traces solo en directorios ignorados de salida, no en el commit.

- [x] **Step 5: Commit**

```powershell
git add frontend/e2e/documents.spec.ts frontend/e2e/fixtures frontend/playwright.config.ts backend/tests/test_documents_e2e_support.py
git commit -m "test: cover project document vault end to end"
```

---

## Task 12: Actualizar README, diagramas y cerrar con verificación total

**Files:**

- Modify: `README.md`
- Modify: `INICIAR-DEMO.bat`
- Modify: `DETENER-DEMO.bat`

- [x] **Step 1: Actualizar documentación operativa y arquitectura**

El README debe explicar en lenguaje simple:

- PostgreSQL guarda metadatos y el volumen guarda bytes;
- cómo entrar a “Proyecto → Archivos”;
- categorías, carpetas, revisión automática, preview, descargas y papelera;
- límite configurable de 2 GiB y formatos bloqueados;
- backup/restore coordinado de base + volumen;
- migración futura `LocalDocumentStorage → S3DocumentStorage` sin cambiar dominio;
- advertencia: copiar solo PostgreSQL no respalda planos/modelos.

Actualizar diagramas Mermaid existentes con:

```text
Project 1 ── * ProjectFolder
Project 1 ── * ProjectDocument
ProjectDocument 1 ── * ProjectDocumentRevision
ProjectDocument * ── * DocumentTag
DocumentCategory 1 ── * ProjectDocument
```

Añadir secuencias de carga atómica, revisión automática y eliminación con cuarentena. No afirmar que bytes viven en PostgreSQL.

- [x] **Step 2: Ajustar scripts de demo**

`INICIAR-DEMO.bat` debe crear/arrancar servicios, migrar a `0011`, sembrar catálogos, esperar healthchecks y abrir la app. `DETENER-DEMO.bat` debe usar `docker compose stop`, no `down -v`, para conservar base y archivos.

- [x] **Step 3: Ejecutar verificación backend completa**

```powershell
docker compose exec backend alembic current
docker compose exec backend alembic heads
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: `0011 (head)`, una sola cabeza, suite backend completa verde.

- [x] **Step 4: Ejecutar verificación frontend completa**

```powershell
docker compose run --rm frontend npm test -- --run
docker compose run --rm frontend npm run build
docker compose run --rm frontend npm run lint -- --quiet
docker compose run --rm frontend npm run e2e -- frontend/e2e/documents.spec.ts
```

Expected: Vitest, TypeScript/Vite, ESLint y Playwright verdes.

- [x] **Step 5: Validar despliegue y persistencia**

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose restart backend
docker compose ps
git diff --check
git status --short
```

Expected: db/backend/frontend healthy antes y después del restart; `git diff --check` sin errores; solo cambios documentales finales pendientes.

- [x] **Step 6: Commit final de documentación y endurecimiento**

```powershell
git add README.md docs/superpowers/plans/2026-08-09-project-document-vault.md backend frontend scripts
git commit -m "fix: harden project document vault"
```

- [x] **Step 7: Revisión final de alcance y seguridad**

Confirmar manualmente:

- no hay marcadores pendientes, implementaciones vacías ni rutas físicas en respuestas;
- todos los endpoints verifican `project_id` antes de acceder a folder/document/revision;
- no hay contenido binario en tablas;
- todas las revisiones son inmutables;
- cada objeto físico referenciado existe y cada objeto bajo `objects/` está referenciado;
- papelera de 30 días y proyecto archivado se comportan como el diseño aprobado;
- README, esquema real, API y UI describen el mismo sistema.
