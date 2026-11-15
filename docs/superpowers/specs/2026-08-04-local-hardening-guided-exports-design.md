# Arquiplanet Costos: seguridad local, UX guiada y exportaciones

**Fecha:** 2026-08-04  
**Estado:** aprobado para uso local  
**Rama de partida:** `codex/simple-ux-normalized-data`

## 1. Objetivo

Convertir la demo local en una herramienta clara y segura para un arquitecto que necesita crear proyectos, registrar precios, construir APUs, preparar presupuestos y entregar resultados en Excel, CSV y PDF sin ver códigos internos ni representaciones técnicas innecesarias.

La versión seguirá siendo **local y de un solo usuario**. No se presentará como una aplicación apta para Internet: no habrá cuentas, contraseñas, roles ni acceso remoto. La protección se basa en impedir que los servicios queden expuestos fuera de la computadora, validar todas las entradas y conservar trazabilidad de las mutaciones.

## 2. Alcance

Este incremento incluye:

- Portada operativa y proyecto activo persistente.
- Flujo visible: Proyecto → Recursos → Precios → APUs → Presupuesto → Exportar.
- Ayuda contextual y nombres comprensibles para un arquitecto.
- Formularios con porcentajes y dólares visibles, errores por campo y límites explícitos.
- Corrección de borradores: editar y eliminar componentes, partidas y ajustes antes de publicar.
- Revisión obligatoria antes de publicar APUs y presupuestos.
- Exportación de presupuestos en XLSX, CSV y PDF.
- Exportación de APUs seleccionados en XLSX, CSV y PDF.
- Endurecimiento local de Docker, Nginx y FastAPI.
- Validaciones equivalentes en API, servicios y PostgreSQL para reglas críticas.
- Corrección del contador de numeración humana al migrar datos existentes.
- README reorganizado y documentación separada de usuario, seguridad y formatos.
- Pruebas unitarias, de integración, migración, navegador, accesibilidad y exportación.

No incluye:

- Publicación en Internet.
- Usuarios, contraseñas, OAuth, JWT, sesiones o permisos por organización.
- Colaboración simultánea entre varias personas.
- Firma electrónica, facturación fiscal o almacenamiento en la nube.
- Importación arbitraria de archivos subidos desde el navegador.

## 3. Enfoques considerados

### A. Endurecimiento local completo — seleccionado

Mantiene el monolito modular y la operación con Docker. Solo el frontend se publica en `127.0.0.1`; Nginx actúa como única entrada y reenvía `/api/` a la red interna de Docker. Es el equilibrio correcto entre rapidez, seguridad y simplicidad para la demo aprobada.

### B. Autenticación y roles

Añadiría usuarios, hash de contraseñas, sesiones, CSRF y autorización por proyecto. Es obligatorio antes de una publicación remota, pero no corresponde a la decisión actual de uso local.

### C. Solo documentación y nuevos formatos

Sería más corto, pero dejaría la API modificable desde la red local y conservaría varios errores de usabilidad. Se descarta porque no satisface el objetivo de seguridad.

## 4. Arquitectura

Se conserva el despliegue conjunto:

```text
Navegador local
    │ http://127.0.0.1:5173
    ▼
Nginx / React
    │ /api/* por red interna Docker
    ▼
FastAPI
    │ SQLAlchemy / transacciones
    ▼
PostgreSQL
```

Reglas de frontera:

1. El host publica únicamente `127.0.0.1:${FRONTEND_PORT}:8080`.
2. El frontend pertenece a una red `edge` y a una red `internal`; FastAPI y PostgreSQL pertenecen solo a `internal`, marcada `internal: true`.
3. FastAPI y PostgreSQL no publican puertos al host en Docker Compose.
4. El navegador consume la API por el mismo origen `/api/v1`.
5. El modo sin Docker documenta `uvicorn --host 127.0.0.1`; nunca `0.0.0.0` por defecto.
6. Las rutas de lectura y mutación permanecen en los módulos actuales; los exportadores son funciones puras de serialización que reciben modelos ya autorizados por las reglas de dominio.
7. Los registros publicados continúan inmutables. Toda corrección posterior requiere nueva versión o revisión.

## 5. Experiencia del arquitecto

### 5.1 Inicio y contexto

La ruta inicial será `/home`, denominada **Inicio** en la navegación. Mostrará:

- Proyecto activo, ciudad/cantón y fecha base.
- Estado de cada etapa del flujo.
- Siguiente acción recomendada.
- Accesos directos para crear el registro que falte.
- Nota visible: “Los precios y cálculos corresponden al proyecto y fecha indicados”.

`ActiveProjectProvider` conservará el último proyecto en `localStorage`. El selector global estará en la cabecera y afectará APUs de proyecto, sugerencias de precio y presupuestos. Recursos y el banco general seguirán siendo compartidos, pero la interfaz explicará esa diferencia.

Si el proyecto guardado ya no existe, se elimina la preferencia y se solicita seleccionar otro. Nunca se elegirá silenciosamente un proyecto diferente.

### 5.2 Navegación

Orden:

1. Inicio
2. Proyectos
3. Recursos
4. Precios
5. APUs
6. Presupuestos
7. Historial

En pantallas compactas se usará navegación apilada o menú accesible, no una fila horizontal que oculte opciones. Cada vista tendrá título, explicación breve y una acción primaria inequívoca.

### 5.3 Lenguaje y ayudas

- `0.120000` se muestra y edita como `12 %`.
- `1025` centavos se muestra y edita como `$10,25`.
- Cantidad, desperdicio y rendimiento incluyen unidad, ejemplo y explicación del efecto en el cálculo.
- Las fórmulas LaTeX permanecen disponibles dentro de un bloque “Cómo se calcula”, cerrado por defecto.
- Las ayudas serán texto persistente o paneles activables con teclado; ninguna información esencial dependerá solo de hover.
- Los errores se mostrarán junto al campo y también se anunciarán con `aria-live`.
- Un identificador de correlación se mostrará solo como dato de soporte cuando una operación falle inesperadamente.

### 5.4 Borradores y publicación

En borradores se podrá:

- Editar y eliminar componentes de APU.
- Editar y eliminar partidas y ajustes del presupuesto.
- Reordenar mediante orden numérico accesible; no se requerirá arrastrar.

Cada operación enviará `row_version`, se ejecutará con bloqueo transaccional y quedará en auditoría. Una respuesta `409` recargará el registro y explicará que otra edición cambió el borrador.

Antes de publicar aparecerá una revisión con:

- Proyecto y fecha base.
- Cantidad de componentes o partidas.
- Precios faltantes, vencidos o sin ubicación compatible.
- Totales directos, indirectos e impuestos.
- Consecuencia: “Después de publicar no podrás editar esta versión”.
- Motivo de publicación obligatorio, entre 3 y 500 caracteres.

No habrá exportación oficial de borradores. La interfaz deshabilitará los formatos y explicará “Publica esta revisión para generar documentos oficiales”.

### 5.5 Selección de APUs

La selección se reinicia al cambiar banco, proyecto de origen o contexto. Una bandeja mostrará nombre, origen y cantidad seleccionada, con acción “Limpiar selección”. Los filtros y el proyecto se reflejarán en la URL para que recargar o volver atrás conserve la vista.

## 6. Dirección visual

Se mantiene la identidad existente de **mesa técnica**, pero se corrigen problemas de lectura. No se adoptará el resultado genérico “Soft UI”, tipografía Lora/Raleway ni una página de precios sugeridos por la base de patrones: no corresponden a una herramienta de cómputos de construcción.

### Tokens

- Verde plano: `#0D3B32` — navegación y totales oficiales.
- Verde de trabajo: `#1F5A4A` — acciones primarias.
- Azul papel: `#E8F0ED` — superficies de contexto.
- Blanco técnico: `#FCFCF8` — formularios y tablas.
- Grafito: `#17211D` — texto principal.
- Cobre señal: `#C8693C` — foco, advertencias y estado de revisión.
- Rojo error: `#B42318` — únicamente errores y acciones destructivas.

La tipografía de interfaz será una sans del sistema legible; una monoespaciada se reservará para cantidades alineadas y fórmulas. El cuerpo nunca será menor a 16 px y los textos auxiliares nunca menores a 13 px. Los objetivos interactivos medirán al menos 44×44 px.

### Firma visual

La pieza distintiva será la **franja de proyecto y fecha base**, semejante al cajetín de un plano. Será funcional: mostrará el contexto que determina precios y documentos, no decoración.

Movimiento limitado a transiciones de estado de 150–220 ms, con `prefers-reduced-motion`. Tablas extensas tendrán encabezado y primera columna fijos, indicación de desplazamiento y vistas simplificadas en móvil.

## 7. Exportaciones

### 7.1 Reglas comunes

- Solo registros publicados.
- Valores oficiales provenientes de centavos enteros y `Decimal`; nunca se recalculan con `float`.
- Nombre de archivo compuesto únicamente por letras ASCII, números, guion y guion bajo.
- `Content-Disposition` usa nombre saneado y variante UTF-8 segura.
- Cada exportación registra actor local, formato, entidad, SHA-256 y fecha.
- Texto proveniente del usuario se neutraliza frente a fórmulas de hoja de cálculo.
- Los tres formatos deben contener el mismo total oficial.

### 7.2 Presupuesto CSV

Ruta: `GET /api/v1/budgets/{budget_id}/export.csv`.

Formato UTF-8 con BOM y separador punto y coma para abrir correctamente en Excel con configuración regional española. Columnas:

```text
tipo;clasificacion;descripcion;unidad;cantidad;precio_unitario_usd;subtotal_usd
```

`tipo` distingue `capitulo`, `partida`, `ajuste` y `total`. Cantidades usan seis decimales con punto en el archivo; dinero usa dos decimales con punto y sin símbolo para conservar lectura numérica. Las celdas que comiencen por `=`, `+`, `-` o `@` se prefijan con apóstrofo.

### 7.3 APUs CSV

Ruta: `POST /api/v1/apus/export.csv`.

Columnas:

```text
tipo;apu;clasificacion;categoria;recurso;unidad;cantidad;desperdicio;rendimiento;precio_unitario_usd;subtotal_usd
```

`tipo` distingue `apu`, `componente` y `total`. Se aceptan entre 1 y 100 APUs publicados, sin duplicados.

### 7.4 Presupuesto PDF

Ruta: `GET /api/v1/budgets/{budget_id}/export.pdf`.

Documento A4, orientación vertical, generado con ReportLab:

- Marca Arquiplanet Costos y leyenda “Presupuesto publicado”.
- Proyecto, ubicación, fecha base, revisión y fecha de emisión.
- Capítulos y partidas con encabezados repetidos.
- Cantidad, unidad, precio unitario y subtotal alineados.
- Resumen de directos, indirectos, impuestos y total.
- Pie con número de página y hash corto de trazabilidad.

Si una descripción no cabe, se envuelve; nunca se corta silenciosamente. El PDF debe poder extraerse como texto y no depender de fuentes remotas.

### 7.5 APUs PDF

Ruta: `POST /api/v1/apus/export.pdf`.

Cada APU inicia en página nueva y muestra proyecto/origen, clasificación, unidad, fecha base, componentes, fórmulas resumidas y precio unitario oficial. El índice inicial lista los APUs seleccionados.

### 7.6 Excel existente

Se mantiene la estructura actual XLSX y su trazabilidad. El frontend respetará el nombre entregado por `Content-Disposition`; no sustituirá el nombre fechado de APUs por uno genérico.

## 8. Seguridad local

### 8.1 Red

- Solo Nginx publica un puerto y lo enlaza a `127.0.0.1`.
- Backend y base de datos quedan en una red Docker `internal: true`.
- CORS acepta únicamente los orígenes locales configurados.
- `TrustedHostMiddleware` acepta `localhost`, `127.0.0.1`, `frontend` y `testserver`; los valores son configurables.
- La documentación interactiva de FastAPI queda deshabilitada en Docker por defecto y puede activarse explícitamente en desarrollo.

### 8.2 HTTP

Nginx aplicará las cabeceras a la aplicación completa. Un middleware de FastAPI repetirá `Cache-Control`, `nosniff`, protección de framing y política de referencia en respuestas API para conservar la protección en pruebas y desarrollo directo:

- `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'`.
- `X-Content-Type-Options: nosniff`.
- `X-Frame-Options: DENY`.
- `Referrer-Policy: no-referrer`.
- `Permissions-Policy` sin cámara, micrófono, geolocalización ni pagos.
- `Cache-Control: no-store` para respuestas API.
- Límite de cuerpo de 1 MiB.
- Métodos CORS limitados a `GET`, `POST`, `PATCH`, `DELETE` y `OPTIONS`.
- Headers CORS limitados a `Content-Type`, `X-Correlation-ID` e `If-Match` si se usa.

### 8.3 Límite honesto

CORS y las cabeceras no sustituyen autenticación. Un proceso malicioso ejecutándose en la misma computadora podría llamar al puerto local. Antes de publicar la aplicación o habilitar acceso LAN será obligatorio diseñar autenticación, sesiones seguras, CSRF, roles y autorización por proyecto. El README mostrará esta advertencia de forma visible.

## 9. Validación y consistencia

### 9.1 API

Todas las entradas de mutación heredarán una configuración Pydantic con `extra="forbid"` y normalización de espacios. Reglas:

- Nombres: 1–255 caracteres después de `strip`.
- Descripciones, notas y motivos: máximo 2.000 caracteres.
- Motivo de publicación: 3–500 caracteres.
- Fuente y proveedor: máximo 255 caracteres.
- Moneda: exactamente `USD`.
- Tasas de indirectos, impuestos y desperdicio: `0` a `1`, seis decimales.
- Cantidades, coeficientes y rendimientos: mayores que `0` y hasta `1.000.000.000`, seis decimales.
- Dinero recibido: `0` a `9.000.000.000.000` centavos, dentro de `Number.MAX_SAFE_INTEGER`.
- Selecciones de exportación: 1–100 UUID únicos.
- Fechas: vigencia final igual o posterior a vigencia inicial.
- Ubicación de precio: exactamente un nivel normalizado.
- Campos desconocidos: error `422`, nunca ignorados.

El frontend validará las mismas reglas para feedback inmediato, pero la API seguirá siendo la autoridad.

### 9.2 Servicios y base de datos

- Se comprueba existencia, pertenencia, estado y vigencia de cada FK antes de mutar.
- Los `CHECK` de PostgreSQL reflejan estados, rangos monetarios, tasas, cantidades, ubicación exclusiva y coherencia de ajustes.
- `row_version` protege todas las ediciones de borradores incluidas las nuevas operaciones CRUD.
- La migración `0006` sincroniza `code_counters` con el máximo número humano ya migrado antes de permitir nuevas altas.
- La migración se prueba contra PostgreSQL 16 real, además de las pruebas portables existentes.

## 10. Manejo de errores

- `422`: error debajo del campo y explicación concreta.
- `404`: el registro ya no existe; volver a la lista.
- `409`: versión desactualizada; recargar datos sin perder una explicación de lo ocurrido.
- `413`: solicitud demasiado grande; reducir selección o texto.
- `500`: mensaje genérico, identificador de correlación y detalle solo en logs locales.
- Fallo de exportación: no se descarga archivo parcial y se registra error sin hash de éxito.

Los logs no incluirán contraseñas —no existen— ni contenidos completos de notas/descripciones. La auditoría conserva antes/después solo para campos de dominio necesarios.

## 11. Documentación

El README será una entrada breve y ordenada:

1. Qué resuelve.
2. Inicio rápido con `INICIAR-DEMO.bat`.
3. Flujo del arquitecto.
4. Formatos de salida.
5. Principios de cálculo.
6. Estructura del repositorio.
7. Seguridad local y límite de no publicación.
8. Desarrollo, pruebas y respaldo.
9. Enlaces a documentación técnica.

Documentos complementarios:

- `docs/USER_GUIDE.md`: tareas paso a paso y significado de campos.
- `docs/SECURITY.md`: modelo de amenaza, controles, respaldo y requisitos antes de Internet.
- `docs/EXPORTS.md`: contrato XLSX/CSV/PDF, columnas, redondeo y trazabilidad.
- Los diagramas ER, clases, casos de uso y secuencia permanecen en un apéndice técnico del README; las guías los enlazan, pero no los duplican.

## 12. Pruebas

### Backend

- Validaciones límite y rechazo de campos extra.
- Propiedades de cálculo con enteros y `Decimal`.
- CRUD de borradores, concurrencia e inmutabilidad publicada.
- CSV parseable, BOM, separador, neutralización de fórmulas y totales exactos.
- PDF válido, texto extraíble, paginación y totales exactos.
- Nombres de archivo saneados y auditoría SHA-256.
- Headers, hosts y CORS.
- Migración `0006` sobre SQLite donde sea portable y PostgreSQL 16 para constraints/contadores.

### Frontend

- Proyecto activo persistente y recuperación si desaparece.
- Formatos humanos `%`/USD y conversión exacta.
- Errores por campo y `aria-live`.
- Revisión antes de publicar.
- Selección APU reiniciada al cambiar contexto.
- Botones CSV/PDF solo para publicados y nombres recibidos del servidor.
- CRUD visible solo en borradores.

### Navegador

- Flujo completo desde proyecto hasta XLSX, CSV y PDF.
- Teclado, foco, diálogo de publicación y recuperación de errores.
- Viewports 375, 768, 1024 y 1440 sin scroll horizontal global.
- Objetivos táctiles de 44 px y contraste WCAG AA.
- Sin errores ni warnings de consola.
- Servicios no accesibles mediante el puerto backend desde el host en Docker.

## 13. Criterios de aceptación

El incremento estará terminado cuando:

1. El usuario pueda identificar siempre el proyecto y fecha base activos.
2. Un arquitecto pueda completar el flujo sin introducir centavos ni tasas decimales internas.
3. Los borradores puedan corregirse y los publicados permanezcan inmutables.
4. Solo registros publicados produzcan documentos oficiales.
5. XLSX, CSV y PDF coincidan exactamente en sus totales.
6. Los archivos resistan texto con prefijos de fórmula y nombres no seguros.
7. Docker no publique backend ni PostgreSQL y el frontend escuche solo en loopback.
8. API, servicios y PostgreSQL rechacen entradas fuera de rango o desconocidas.
9. La numeración posterior a la migración continúe desde el máximo existente.
10. README y guías expliquen uso, arquitectura, seguridad, validaciones, respaldo y exportaciones.
11. Pruebas backend, frontend, build, lint, PostgreSQL, E2E y revisión visual pasen sobre el estado final.

## 14. Entregas independientes

El alcance se implementará y revisará en tres incrementos que producen software utilizable por separado:

1. [Seguridad local y validación estricta](2026-08-04-local-security-validation-design.md).
2. [Experiencia guiada para el arquitecto](2026-08-04-architect-guided-ux-design.md).
3. [Exportaciones CSV/PDF y documentación operativa](2026-08-04-csv-pdf-documentation-design.md).

Cada incremento tendrá su propio plan TDD, commits y verificación. El documento actual es la fuente de restricciones compartidas y los tres documentos enlazados fijan los criterios específicos.
