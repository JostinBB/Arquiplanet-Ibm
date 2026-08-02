# Interfaz simple, ubicaciones normalizadas y borrado seguro

**Fecha:** 2026-08-02

**Estado:** aprobado verbalmente; pendiente de revisión del documento
**Alcance:** Arquiplanet Costos (FastAPI, React, PostgreSQL)

## Objetivo

La aplicación debe ser rápida para una persona sin conocimientos técnicos. Los códigos internos, revisiones y claves de importación no deben formar parte del flujo normal. La base de datos conservará trazabilidad, integridad referencial y cantidades exactas, pero la interfaz hablará únicamente de proyectos, recursos, APUs, rubros y presupuestos con nombres comprensibles.

El archivo Excel usado durante la demo queda separado del modelo principal: puede seguir importándose o exportándose, pero sus códigos y estructura no definen las tablas de negocio.

## Decisiones de experiencia de usuario

### Identificación visible

- El servidor genera y conserva los códigos técnicos para integraciones y compatibilidad.
- Ningún formulario pide códigos de proyecto, recurso, APU, rubro, partida o presupuesto.
- Ninguna tabla, tarjeta, selector, encabezado, buscador o mensaje de éxito muestra códigos como `PRJ-001`, `APU-001`, `MAT-001` o `PRES-001`.
- Cada entidad principal obtiene un `display_number` entero estable, generado por el servidor. La interfaz presenta etiquetas como `Proyecto 01`, `Recurso 03`, `APU 12` o `Presupuesto 02`, siempre acompañadas de su nombre.
- Las versiones siguen existiendo para trazabilidad, pero se muestran como “Borrador”, “Publicado” o “Versión anterior”; no como `V1`, `R1` ni identificadores técnicos.
- Los códigos originales del Excel viven solo en `external_references` y en los archivos exportados cuando sean necesarios.

### Creación de proyectos

El formulario principal contiene únicamente:

1. Nombre del proyecto.
2. Ciudad o cantón.
3. Parroquia opcional.
4. Fecha base.
5. Porcentaje de indirectos, dentro de una sección “Opcional”.
6. Descripción opcional.

La provincia, el país, la moneda y el impuesto predeterminado se resuelven automáticamente. La primera vez se selecciona Cuenca. Después de guardar un proyecto, el navegador recuerda su cantón mediante una clave versionada en `localStorage`; el próximo formulario selecciona ese cantón si todavía existe en el catálogo. Si el valor guardado deja de ser válido, se vuelve a Cuenca.

### Selección de ubicaciones

- El selector principal lista los cantones oficiales del Azuay con nombres completos y orden alfabético, dejando Cuenca primero por ser el valor predeterminado.
- La parroquia es un selector dependiente del cantón cuando exista catálogo cargado; también puede quedar vacía.
- No se permite texto libre para provincia o cantón en los formularios normales.
- La interfaz muestra `Cuenca, Azuay`, pero almacena únicamente claves foráneas.

### Eliminación

- “Eliminar proyecto” es una acción explícita y definitiva.
- Antes de ejecutar, la interfaz muestra el nombre del proyecto y explica que se eliminarán sus presupuestos y APUs propios.
- La confirmación nunca sugiere que se borrarán recursos, precios o APUs generales.
- Los errores de integridad se convierten en mensajes humanos; nunca se muestran nombres de restricciones, tablas, claves o códigos HTTP.

## Modelo de datos en tercera forma normal

### Catálogo geográfico

Se crean las tablas:

- `countries(id, iso_code, name)`
- `provinces(id, country_id, name)`
- `cantons(id, province_id, name)`
- `parishes(id, canton_id, name)`

Restricciones:

- `countries.iso_code` es único.
- `provinces(country_id, name)` es único.
- `cantons(province_id, name)` es único.
- `parishes(canton_id, name)` es único.

`projects` reemplaza `country`, `province`, `canton` y `parish` por `canton_id` obligatorio y `parish_id` opcional. La aplicación valida que la parroquia pertenezca al cantón seleccionado. País y provincia se obtienen por relación, evitando dependencias transitivas.

`resource_prices` usa las mismas referencias geográficas (`canton_id` y `parish_id`) cuando la cotización tiene ubicación. No repite país ni provincia.

### Catálogo de clasificaciones

Se crea `work_classifications(id, key, name, sort_order)`. `apus` y `budget_sections` referencian `work_classification_id`, de modo que el nombre oficial y el orden viven en un solo lugar. Las nueve clasificaciones ya aprobadas se cargan como catálogo inicial.

### Numeración amigable e identificadores técnicos

`projects`, `resources`, `apus` y `budgets` reciben `display_number`. El valor es inmutable y asignado transaccionalmente. La numeración de proyectos y recursos es global; la de APUs es independiente para la biblioteca general y para cada proyecto; la de presupuestos es independiente dentro de cada proyecto. `code` continúa siendo una clave alternativa interna autogenerada y no forma parte de los contratos de creación públicos.

Los registros existentes reciben números estables durante la migración, ordenados por `created_at` y `id`. Los códigos importados se conservan como referencias externas, no se copian a la presentación.

### Valores calculados e históricos

Los precios congelados, subtotales y totales en centavos permanecen almacenados porque son instantáneas contables de una versión publicada, no atributos descriptivos duplicados. Cantidades, coeficientes, desperdicios y rendimientos continúan en `NUMERIC(18,6)` y nunca usan `FLOAT`.

## Política de claves foráneas y borrado

| Relación | Acción al borrar padre | Motivo |
|---|---|---|
| Proyecto → presupuestos | `CASCADE` | El presupuesto pertenece al proyecto. |
| Presupuesto → rubros, ajustes | `CASCADE` | Son partes internas del presupuesto. |
| Rubro → subrubros, partidas | `CASCADE` | No tienen sentido fuera de su presupuesto. |
| Proyecto → APUs propios | `CASCADE` | Son copias privadas del proyecto. |
| APU → versiones → componentes | `CASCADE` | Forman el agregado APU. |
| APU copiado → APU de origen | `SET NULL` | Una copia sigue siendo válida si desaparece su origen. |
| Proyecto → mediciones | `CASCADE` | Las mediciones pertenecen al proyecto. |
| País/provincia/cantón/parroquia en uso | `RESTRICT` | El catálogo oficial no se elimina accidentalmente; una migración de catálogo resuelve los hijos explícitamente. |
| Recurso → precios | `CASCADE` | Los precios pertenecen al recurso. |
| Recurso usado por componentes | `RESTRICT` | Protege APUs e historia de costos. |
| Unidad usada por recursos o partidas | `RESTRICT` | Protege consistencia dimensional. |
| Versión APU usada por una partida | `RESTRICT` | Una partida publicada no puede perder su fuente. |
| Presupuesto anterior de una revisión | `SET NULL` | La revisión superviviente conserva sus valores. |

PostgreSQL ejecuta la cascada completa de un proyecto dentro de una transacción. Antes del borrado, el servicio escribe un evento de auditoría con el nombre, número visible y resumen de hijos. `audit_events` no tiene cascada hacia entidades de negocio y conserva esa evidencia después del borrado.

Los registros compartidos —unidades, recursos, precios y APUs generales— nunca dependen de `projects.id`; por ello no participan en su cascada.

## Contratos de API

- `POST /projects` deja de aceptar o exigir `code`, país, provincia, moneda e impuesto en el formulario normal. Recibe `name`, `canton_id`, `parish_id`, `base_date`, indirectos y campos opcionales.
- `GET /locations/cantons?province=Azuay` entrega el catálogo ordenado.
- `GET /locations/cantons/{canton_id}/parishes` entrega las parroquias válidas.
- `DELETE /projects/{project_id}` elimina el agregado y responde `204 No Content`.
- `PATCH /projects/{project_id}` permite cambiar nombre, ubicación y valores opcionales dentro de una transacción; valida nuevamente la relación parroquia–cantón.
- Las respuestas de proyecto, recurso, APU y presupuesto incluyen `display_number`; `code` puede mantenerse temporalmente en la API para compatibilidad interna, pero el frontend no lo consume ni lo presenta.
- Los endpoints de creación de presupuesto tampoco reciben código; el servidor lo genera.

## Migración

La migración nueva debe:

1. Crear y sembrar el catálogo geográfico oficial del Ecuador necesario para Azuay y las clasificaciones.
2. Añadir las nuevas claves y números visibles como campos inicialmente anulables.
3. Resolver las ubicaciones existentes por nombre normalizado, conservando los datos desconocidos en una referencia de migración verificable.
4. Poblar `display_number` de forma determinista.
5. Sustituir las claves foráneas con las acciones `CASCADE`, `SET NULL` y `RESTRICT` definidas.
6. Comprobar huérfanos y duplicados antes de hacer los campos obligatorios.
7. Eliminar las columnas geográficas repetidas únicamente después de verificar la migración.

Esta será la revisión Alembic `0005`, posterior a `0004`, y no modificará migraciones que ya pudieron ejecutarse en otras instalaciones.

La operación es reversible hasta el punto en que se retiren columnas antiguas. El `downgrade` reconstruye sus valores desde el catálogo antes de retirar las claves nuevas.

## Cambios de interfaz por módulo

- **Proyectos:** formulario corto con selector de cantón, numeración humana y acción de eliminación.
- **Recursos y precios:** sin códigos; selección por nombre, categoría y unidad. Ubicación de precio mediante catálogo.
- **APUs:** búsqueda por nombre; tarjetas, selectores y componentes sin códigos ni versiones técnicas.
- **Presupuestos:** creación sin código; rubros y partidas por nombre; clasificación con nombre completo; trazabilidad APU mediante enlace y estado humano.
- **Historial:** mensajes traducidos a acciones comprensibles. Los UUID, correlaciones y nombres internos quedan fuera de la vista principal.

## Validación y pruebas

### Base de datos y backend

- Migración desde una base en revisión `0004` con datos reales.
- Verificación de que no quedan proyectos ni hijos huérfanos después de borrar.
- Verificación de que recursos, precios y APUs generales sobreviven al borrado de un proyecto.
- `RESTRICT` comprobado para recursos, unidades y versiones todavía referenciadas.
- Validación parroquia–cantón.
- Numeración concurrente sin duplicados.
- Cantidades decimales y dinero exacto sin regresiones.

### Frontend

- No aparece ningún código técnico en formularios, tablas, selectores, búsquedas ni mensajes normales.
- El primer proyecto usa Cuenca.
- El siguiente proyecto recupera el último cantón guardado.
- Un valor antiguo o inválido vuelve a Cuenca.
- Confirmación de borrado describe exactamente lo que se elimina.
- Formularios y tablas siguen funcionando en móvil sin desbordamiento horizontal innecesario.

### Flujo completo

Una prueba E2E crea un proyecto sin código, selecciona un cantón, crea presupuesto y APU propios, elimina el proyecto y confirma por API que sus hijos desaparecieron mientras la biblioteca general permanece intacta.

## Fuera de alcance

- Eliminar físicamente recursos o APUs generales que estén en uso.
- Convertir el Excel de referencia en esquema maestro.
- Editar manualmente códigos internos.
- Autenticación multiusuario o permisos avanzados en esta iteración.
