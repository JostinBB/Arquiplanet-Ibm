# Exportaciones CSV/PDF y documentación operativa

**Fecha:** 2026-08-04

## Propósito

Entregar presupuestos y APUs publicados en formatos verificables y comprensibles, y reorganizar la documentación para que el README sirva primero al usuario y después al desarrollador.

## Formatos oficiales

Todos los formatos leen la misma versión publicada, conservan centavos enteros y decimales fijos, usan filenames saneados, calculan SHA-256 y crean un evento de auditoría. Un borrador devuelve un error de dominio que la interfaz explica; nunca genera un documento que parezca oficial.

### Presupuesto

- XLSX existente: conserva `Resumen`, `Presupuesto`, `APUs`, `Recursos` y `Trazabilidad`.
- CSV: `GET /api/v1/budgets/{id}/export.csv`.
- PDF: `GET /api/v1/budgets/{id}/export.pdf`.

CSV usa UTF-8 con BOM, separador `;` y estas columnas:

```text
tipo;clasificacion;descripcion;unidad;cantidad;precio_unitario_usd;subtotal_usd
```

Incluye capítulos, partidas, ajustes y total. Cantidades usan seis decimales y dinero dos, ambos con punto y sin símbolo para conservar tipo numérico.

PDF usa A4 vertical, fuentes incluidas, encabezado de proyecto/revisión/fecha base, tabla paginada, resumen de directos/indirectos/impuestos, número de página y hash corto. Textos largos se envuelven y el contenido es extraíble.

### APUs seleccionados

- XLSX existente con nombre entregado por backend.
- CSV: `POST /api/v1/apus/export.csv`.
- PDF: `POST /api/v1/apus/export.pdf`.

CSV usa:

```text
tipo;apu;clasificacion;categoria;recurso;unidad;cantidad;desperdicio;rendimiento;precio_unitario_usd;subtotal_usd
```

PDF incluye índice y una página nueva por APU con componentes, fórmulas resumidas y precio oficial. La selección admite 1–100 IDs únicos y publicados.

## Seguridad de archivos

- Texto tabular con prefijos `=`, `+`, `-` o `@` recibe apóstrofo.
- Filename ASCII: `[A-Z0-9_-]`, extensión fija y longitud limitada.
- `Content-Disposition` contiene fallback ASCII y variante UTF-8.
- El frontend usa el filename del header; no inventa uno diferente.
- Un error no devuelve archivo parcial ni registra exportación exitosa.
- XLSX, CSV y PDF deben producir el mismo total en centavos al verificarse.

## Interfaz

Un grupo “Exportar” ofrece Excel, CSV y PDF con una frase de uso:

- Excel: edición y trazabilidad técnica.
- CSV: análisis o intercambio tabular.
- PDF: impresión y entrega.

Durante la generación los botones muestran progreso y evitan dobles descargas. En borrador están deshabilitados con una explicación. El nombre descargado procede de `Content-Disposition`.

## README

Orden definitivo:

1. Descripción y alcance local.
2. Inicio en dos pasos con `INICIAR-DEMO.bat`.
3. Ruta de trabajo del arquitecto.
4. Excel, CSV y PDF.
5. Reglas exactas de cálculo.
6. Estructura modular del repositorio.
7. Seguridad local y advertencia antes de Internet.
8. Copias de seguridad y recuperación.
9. Desarrollo y comandos de verificación.
10. Apéndice con ER, clases, casos de uso y secuencias.

El README será índice y guía rápida. La explicación extensa vive en:

- `docs/USER_GUIDE.md` — procedimientos y campos.
- `docs/SECURITY.md` — amenaza, controles, respaldo y lista previa a Internet.
- `docs/EXPORTS.md` — contrato por hoja/columna/página, redondeo y auditoría.

Los documentos no duplican fórmulas o contratos con variantes diferentes; enlazan una única definición canónica.

## Pruebas de aceptación

- CSV se abre con parser estándar, BOM y separador correctos.
- Prefijos de fórmula quedan neutralizados.
- PDF abre, tiene páginas, texto extraíble y totales correctos.
- XLSX/CSV/PDF coinciden en totales para el mismo registro.
- Exportar crea auditoría con formato, filename y SHA-256.
- El navegador descarga el nombre del backend.
- Borradores no generan documentos oficiales.
- README y tres guías cubren inicio, flujo, estructura, seguridad, validación, respaldo y formatos sin contradicciones.

