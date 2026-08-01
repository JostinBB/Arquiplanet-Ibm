# Arquiplanet Costos — diseño de la primera demo

Fecha: 2026-07-31
Estado: aprobado para planificación
Raíz del proyecto: `C:\Users\josti\OneDrive\Desktop\Proyectos-jostinbb\Arquiplanet\Arquiplanet-IMB`

## 1. Propósito

Arquiplanet Costos será una aplicación web local para crear proyectos, mantener bancos reutilizables de recursos y APUs, registrar precios históricos, elaborar presupuestos reproducibles y exportarlos a Excel. La primera demo debe resolver de principio a fin el trabajo de costos y análisis de precios unitarios de una vivienda o edificio en Cuenca, Ecuador.

El libro Excel entregado por el usuario es únicamente un caso de referencia para comprobar resultados conocidos. No define la arquitectura, el modelo de datos ni el diseño visual del producto.

## 2. Decisiones aprobadas

- Aplicación nueva e independiente de `Arquiplanet-web`.
- Monolito modular con FastAPI, React/Vite, PostgreSQL y Docker Compose.
- La carpeta `Arquiplanet-IMB` es la raíz directa; no se crea otra carpeta anidada.
- Primera versión centrada en Costos/APU y preparada para una futura conexión BIM.
- Interfaz de “mesa técnica”: navegación lateral, tablas densas, edición rápida y totales visibles.
- Un solo usuario local, sin inicio de sesión. Toda acción se atribuye a `local-admin`.
- Dinero en centavos enteros. Cantidades, coeficientes, desperdicios y rendimientos en decimal fijo.
- Todo cambio relevante deja un registro de auditoría.

## 3. Criterio de éxito

La demo se considera terminada cuando una persona puede completar sin editar la base de datos ni usar hojas auxiliares este recorrido:

1. Crear un proyecto.
2. Crear recursos.
3. Registrar precios vigentes.
4. Crear un APU.
5. Agregar componentes.
6. Calcular y publicar el precio unitario.
7. Crear secciones y rubros.
8. Generar y publicar un presupuesto.
9. Consultar el resumen de costos.
10. Descargar un archivo Excel verificable.

El resultado debe mantenerse idéntico después de reiniciar los contenedores y debe poder explicarse mediante sus versiones, precios y eventos de auditoría.

## 4. Alcance de la primera demo

### Incluido

- Proyectos con código, nombre, ubicación, moneda, fecha base y configuración de costos.
- Banco de recursos: materiales, mano de obra, equipos, transporte y auxiliares.
- Historial de precios por recurso, fuente, proveedor, ubicación y vigencia.
- Banco de APUs con borradores, versiones publicadas y componentes.
- Cálculo determinista de costos directos por APU.
- Presupuestos por secciones jerárquicas y rubros.
- Ajustes de presupuesto para indirectos, impuestos u otros porcentajes configurables.
- Resumen por categoría de recurso, sección y tipo de costo.
- Auditoría de altas, cambios, duplicados, publicaciones, archivados, recálculos y exportaciones.
- Exportación XLSX.
- Datos de demostración pequeños y un caso automatizado derivado del Excel de referencia.

### Excluido

- Autenticación, cuentas, permisos y trabajo multiusuario.
- Importación o visor IFC, integración Revit, cuantificación automática del modelo y BCF.
- Cronograma 4D, planificación de obra, compras, inventario, pagos y contabilidad.
- Gestión municipal de IPRUS, permisos, planos o documentos del ciclo arquitectónico.
- Aplicación móvil nativa, operación sin conexión y sincronización en la nube.
- Motor tributario legal. Las tasas son datos configurables y el usuario decide cuáles aplicar.

## 5. Arquitectura

El sistema será un monolito modular: un backend y una base de datos, con límites de dominio internos. Los módulos se comunican mediante servicios explícitos; ningún router accederá directamente a tablas de otro módulo.

```text
Arquiplanet-IMB/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   ├── projects/
│   │   ├── resources/
│   │   ├── apus/
│   │   ├── budgets/
│   │   └── costs/
│   ├── migrations/
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── modules/
│   │   │   ├── projects/
│   │   │   ├── resources/
│   │   │   ├── apus/
│   │   │   └── budgets/
│   │   └── shared/
│   └── tests/
├── docs/
├── docker-compose.yml
└── .env.example
```

### Responsabilidades

- `core`: configuración, conexión a PostgreSQL, tipos monetarios, unidades, errores, transacciones y auditoría.
- `projects`: identidad, ubicación, fecha base y configuración predeterminada del proyecto.
- `resources`: catálogo, unidades y precios históricos.
- `apus`: identidad del APU, versiones, componentes, publicación y cálculo unitario.
- `budgets`: revisiones del presupuesto, secciones, rubros, publicación y exportación.
- `costs`: calculadoras puras, redondeo, ajustes, impuestos configurables y resúmenes.

El frontend consumirá una API versionada bajo `/api/v1`. FastAPI será la única autoridad para cálculos y validaciones; el navegador solo captura datos y presenta resultados.

## 6. Modelo de datos

Todas las entidades principales usan UUID como clave interna. Los códigos humanos se almacenan aparte y son únicos dentro de su contexto.

### Tablas del dominio

- `projects`: código, nombre, descripción, país, provincia, cantón, parroquia, dirección, moneda `USD`, fecha base, estado y tasas predeterminadas.
- `units`: código, nombre, símbolo, dimensión y precisión de presentación.
- `resources`: código, nombre, categoría, unidad base, descripción, clasificación opcional y estado.
- `resource_prices`: recurso, precio en centavos, fuente, proveedor, ubicación, fecha de captura, inicio y fin de vigencia, indicador de impuesto incluido y tasa informativa.
- `apus`: código, nombre, descripción, unidad de salida y estado general.
- `apu_versions`: APU, número de versión, estado, fecha base, costo directo publicado, notas, motivo del cambio y fecha de publicación.
- `apu_components`: versión del APU, recurso, precio exacto utilizado, coeficiente de consumo, desperdicio, rendimiento informativo, orden, precio unitario congelado y subtotal calculado.
- `budgets`: proyecto, código, nombre, número de revisión, presupuesto anterior opcional, fecha base, estado y totales congelados.
- `budget_sections`: presupuesto, sección padre opcional, código, nombre y orden.
- `budget_items`: sección, código, descripción, cantidad, unidad, versión exacta de APU, precio unitario congelado y subtotal.
- `budget_adjustments`: presupuesto, nombre, tipo, orden, tasa o importe fijo, base de aplicación y total calculado.
- `audit_events`: actor, entidad, identificador, acción, valores anteriores, valores nuevos, motivo, fecha y correlación de la operación.

### Preparación BIM sin implementar BIM

- `external_references`: relación genérica entre una entidad interna y un identificador de otro sistema, con sistema, versión y procedencia.
- `classification_references`: sistema de clasificación, edición, código y entidad interna relacionada.
- `quantity_measurements`: valor, unidad, tipo de medición, bruto/neto, método, origen, revisión, autor y sustitución manual opcional.

Estas tres tablas no tendrán pantallas en la primera demo. Evitan usar en el futuro `IfcGlobalId` o identificadores de Revit como claves internas y permiten conectar mediciones con rubros sin modificar las entidades centrales.

## 7. Precisión y reglas de cálculo

### Tipos

- Todo importe monetario se guarda como `BIGINT` en centavos de dólar.
- Cantidades, coeficientes, desperdicios y rendimientos usan `NUMERIC(18,6)`.
- Tasas usan decimal fijo; nunca números binarios de coma flotante.
- La API transmite dinero como enteros y decimales técnicos como cadenas.
- Python usa `Decimal`; JavaScript no calcula ni persiste totales oficiales.

### Redondeo

Se usa redondeo comercial `ROUND_HALF_UP` al centavo en cada línea persistida. Los totales se obtienen sumando líneas ya redondeadas. La misma política se aplica en API, exportación y pruebas.

### Fórmulas

Para cada componente de APU:

```text
cantidad_efectiva = coeficiente_consumo × (1 + tasa_desperdicio)
costo_componente_centavos = redondear(precio_recurso_centavos × cantidad_efectiva)
costo_directo_apu_centavos = suma(costo_componente_centavos)
```

El coeficiente representa el consumo por una unidad de salida del APU. El rendimiento se registra por separado como dato técnico y puede ayudar a calcular el coeficiente, pero no lo sustituye implícitamente.

El precio de un recurso y su coeficiente usan siempre la unidad base del recurso. La cantidad de un rubro usa siempre la unidad de salida del APU. La primera demo no realizará conversiones automáticas entre unidades; una discrepancia se rechaza para evitar cálculos silenciosamente incorrectos.

Para cada rubro:

```text
subtotal_rubro_centavos = redondear(precio_unitario_apu_centavos × cantidad_rubro)
costo_directo_presupuesto_centavos = suma(subtotal_rubro_centavos)
```

Los ajustes se aplican en el orden guardado. Cada ajuste define expresamente su base: costo directo, directo más ajustes anteriores o una base seleccionada. El impuesto es un ajuste configurable; no se codifica una tasa fija. Se pueden registrar tasas como 0 %, 5 %, 13 % o 15 % sin cambiar el programa.

Los precios de recursos se registran netos por defecto. Si un precio incluye impuesto, se marca y se conserva la tasa informativa usada para capturarlo; el sistema no inferirá tratamiento tributario por la categoría del recurso.

## 8. Versiones e historial

- Un borrador de versión de APU es editable.
- Publicar cambia ese borrador a `published` y lo congela con sus componentes, precios y resultados.
- Para cambiar un APU publicado se duplica su última versión como un nuevo borrador.
- Los precios son registros históricos: un precio nuevo no sobrescribe al anterior.
- Un presupuesto publicado es inmutable. Una revisión se crea duplicándolo y enlazándola mediante `previous_budget_id`.
- Cada rubro conserva `apu_version_id` y `unit_price_cents`; cambios futuros del banco no alteran presupuestos anteriores.
- No existe borrado físico desde la interfaz. Los registros se archivan.

`audit_events` es de solo anexado y registra `create`, `update`, `duplicate`, `publish`, `archive`, `recalculate` y `export`. En la primera demo el actor siempre es `local-admin`. El modelo admite reemplazarlo después por un identificador de usuario.

## 9. Flujo de datos y transacciones

1. React envía datos crudos a la API; no envía totales confiables.
2. FastAPI valida formato, estado, unidades, vigencias y relaciones.
3. El servicio sugiere precios cuya vigencia incluya la fecha base del proyecto, priorizando cantón, provincia y país, y después la captura más reciente. El usuario confirma el registro exacto; nunca se publica un APU con una selección implícita.
4. `costs` calcula con `Decimal` y devuelve líneas y totales.
5. PostgreSQL guarda cambios, resultados y auditoría en una sola transacción.
6. La API responde con valores persistidos y un identificador de correlación.
7. React invalida su caché y vuelve a consultar la fuente oficial.

Los agregados editables tendrán un `row_version` entero. Cada escritura enviará la versión esperada y una discrepancia devolverá `409`. La publicación, además, bloqueará la fila principal con `SELECT ... FOR UPDATE` dentro de la misma transacción. Dos actualizaciones incompatibles nunca mezclarán resultados.

## 10. Interfaz aprobada

La aplicación será de escritorio primero, en español, con formato monetario USD y estilo técnico sobrio inspirado en arquitectura: verde profundo, superficies claras y acento cobre.

### Estructura

- Barra lateral: Proyectos, Recursos, Precios, APUs, Presupuestos e Historial.
- Cabecera: proyecto activo, ubicación, fecha base y estado de guardado.
- Área principal: tablas densas con búsqueda, filtros, ordenamiento y paginación.
- Panel lateral de edición para mantener visible el contexto de la tabla.
- Acciones explícitas: guardar borrador, duplicar, publicar, archivar, recalcular y exportar.
- Tarjetas compactas de costos directos, indirectos, impuestos y total.

### Pantallas

- Lista y ficha de proyectos.
- Banco y editor de recursos.
- Historial de precios por recurso.
- Banco de APUs y editor tabular de componentes.
- Presupuesto con árbol de secciones y tabla de rubros.
- Resumen de costos y exportación.
- Línea de tiempo de auditoría por entidad.

La interfaz será utilizable en tabletas, pero la edición masiva se optimiza para pantallas de escritorio. Acciones peligrosas requieren confirmación y explican sus consecuencias.

## 11. Errores y validaciones

La API devolverá errores estructurados con código estable, mensaje en español, campo afectado y correlación. Se usarán al menos estas categorías:

- `422`: datos inválidos, cantidad negativa, código incorrecto o unidad incompatible.
- `404`: entidad inexistente o archivada.
- `409`: código duplicado, conflicto de versión o intento de modificar un publicado.
- `422 PRICE_NOT_FOUND`: falta precio válido para la fecha y ubicación seleccionadas.
- `422 PUBLISHING_BLOCKED`: APU o presupuesto incompleto.
- `500`: error inesperado sin exponer detalles internos.

Un APU no puede publicarse sin componentes ni precios seleccionados. Un presupuesto no puede publicarse con rubros incompletos. Una operación fallida revierte todos sus cambios, incluida la auditoría parcial.

Las advertencias no bloqueantes —por ejemplo, precio antiguo o sin proveedor— se muestran aparte y requieren confirmación antes de publicar.

## 12. Exportación Excel

El archivo XLSX contendrá valores oficiales calculados por el servidor, no fórmulas dependientes de Excel. Tendrá estas hojas:

- `Resumen`: proyecto, revisión, fecha base y totales.
- `Presupuesto`: secciones, rubros, cantidades, unidades, precios y subtotales.
- `APUs`: desglose de cada versión utilizada.
- `Recursos`: recursos y precios exactos aplicados.
- `Trazabilidad`: identificadores, versiones, fecha de exportación y actor.

El archivo usará celdas numéricas con formato monetario, encabezados congelados, filtros y anchos legibles. El nombre incluirá código de proyecto, revisión y fecha. Cada descarga genera un evento de auditoría con nombre, presupuesto, revisión y hash SHA-256 del contenido.

## 13. Ejecución y operación local

`docker-compose.yml` tendrá tres servicios:

- `db`: PostgreSQL con volumen persistente y comprobación de salud.
- `backend`: FastAPI, migraciones Alembic y `/health`.
- `frontend`: compilación React/Vite y servidor web local.

`docker compose up --build` debe levantar toda la demo. La API no se expondrá como servicio listo para Internet: CORS se limita al frontend local, los secretos viven en `.env` y `.env.example` contiene solo valores seguros de muestra.

Los registros serán estructurados e incluirán nivel, módulo, operación y correlación. No se registrarán cadenas de conexión ni secretos.

## 14. Estrategia de pruebas

### Backend

- Pruebas unitarias para dinero, decimales, redondeo y cada fórmula.
- Pruebas de propiedades para comprobar que sumas y redondeos sean deterministas.
- Pruebas de servicios para publicación, duplicado, archivo y auditoría.
- Pruebas de integración contra PostgreSQL para restricciones, transacciones y migraciones.
- Pruebas de API para respuestas exitosas, validaciones y conflictos.

### Frontend

- Pruebas de componentes y formularios.
- Pruebas de tablas, filtros, estados vacíos y mensajes de error.
- Pruebas de integración del editor de APU y presupuesto.
- Prueba de extremo a extremo del recorrido completo de diez pasos.

### Excel y contenedores

- Abrir automáticamente el XLSX exportado y comprobar hojas, tipos, valores y totales.
- Comparar un caso controlado con los resultados esperados derivados del Excel de referencia.
- Prueba de humo con Docker Compose y verificación de persistencia después de reiniciar servicios.

## 15. Condiciones de aceptación

- El flujo de diez pasos funciona desde una instalación limpia.
- Ningún importe oficial usa `float`.
- El mismo conjunto de entradas produce exactamente los mismos centavos en API, pantalla y Excel.
- APUs y presupuestos publicados no pueden modificarse.
- Todo cambio relevante deja un evento consultable.
- La ausencia de precios, versiones o unidades válidas produce un error comprensible y no datos parciales.
- El Excel de referencia se reproduce como caso de prueba configurable, incluso si usa una tasa histórica distinta.
- Los datos sobreviven al reinicio de contenedores.
- El proyecto puede levantarse mediante un único comando documentado.

## 16. Referencias de dominio

- Municipio de Cuenca, IPRUS: <https://www.cuenca.gob.ec/index.php/content/informe-predial-de-regulaciones-de-usos-de-suelo-iprus-anterior-certificado-de-afectacion-y>
- Municipio de Cuenca, aprobación de proyectos arquitectónicos: <https://www.cuenca.gob.ec/content/aprobacion-de-proyectos-arquitectonicos>
- Municipio de Cuenca, permiso de construcción: <https://www.cuenca.gob.ec/node/14556>
- SRI, IVA vigente y antecedentes: <https://www.sri.gob.ec/impuesto-al-valor-agregado-iva>
- buildingSMART, IFC: <https://www.buildingsmart.org/standards/bsi-standards/industry-foundation-classes/>
