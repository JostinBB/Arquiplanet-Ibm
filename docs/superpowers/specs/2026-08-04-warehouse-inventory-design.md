# Arquiplanet Costos: almacén, bodegas e inventario

**Fecha:** 2026-08-04

**Estado:** aprobado por el usuario — opción A

**Rama de partida:** `codex/simple-ux-normalized-data`

## 1. Objetivo

Añadir un módulo de almacén que permita consultar existencias generales, por obra y por bodega sin confundir el banco de precios con el inventario físico. La experiencia debe seguir siendo simple para una persona de arquitectura: nombres visibles, acciones concretas y ningún código técnico obligatorio.

## 2. Decisión aprobada

Cada recurso tendrá exactamente uno de estos comportamientos:

- `stockable` — **almacenable**: materiales y consumibles que entran, se transfieren y se consumen.
- `returnable` — **retornable**: herramientas o equipos propios que se entregan y deben volver.
- `non_stock` — **no almacenable**: mano de obra, transporte, alquileres, subcontratos, permisos y servicios.

Valores iniciales sugeridos por categoría:

| Categoría | Comportamiento inicial |
|---|---|
| material | almacenable |
| labor | no almacenable |
| transport | no almacenable |
| equipment | el usuario elige propio/retornable o alquilado/no almacenable |
| auxiliary | el usuario elige almacenable o no almacenable |

Cambiar el comportamiento queda bloqueado cuando el recurso ya tiene movimientos publicados, porque alteraría el historial.

## 3. Límites del incremento

Incluye:

- Bodega general y bodegas vinculadas a proyectos.
- Entradas, transferencias, consumos, devoluciones y ajustes justificados.
- Documentos borrador y publicación inmutable.
- Consulta de saldo general, por obra, por bodega y por recurso.
- Cantidades exactas y protección contra saldo negativo.
- Responsable, fecha, referencia y trazabilidad de cada movimiento.
- Relación opcional del consumo con una partida de presupuesto.
- Auditoría de creación, publicación y reversión.

No incluye en esta primera entrega:

- Compras, órdenes de compra, cuentas por pagar o recepción automática de facturas.
- Equipos individualizados por número de serie.
- Mantenimiento preventivo, depreciación o GPS.
- Reservas de inventario.
- FIFO, LIFO o valoración contable oficial. El costo capturado en cada línea se conserva como evidencia, pero la vista principal controla cantidades.

## 4. Flujo de usuario

1. Crear una bodega general o una bodega de obra.
2. Registrar una entrada para un recurso almacenable o retornable.
3. Revisar el documento y publicarlo.
4. Transferir material de la bodega general a una obra.
5. Registrar consumo contra la obra y, si corresponde, contra una partida.
6. Devolver herramientas o materiales sobrantes.
7. Consultar existencias y el historial completo.

La pantalla principal se denomina **Almacén** y tiene tres vistas: **Existencias**, **Movimientos** y **Bodegas**. Los formularios usan verbos de obra: “Registrar entrada”, “Enviar a obra”, “Registrar consumo” y “Registrar devolución”.

## 5. Modelo normalizado

### `resources`

Se añade `inventory_policy VARCHAR(20) NOT NULL` con `CHECK` para `stockable`, `returnable` y `non_stock`.

### `warehouses`

- `id UUID` PK.
- `display_number INTEGER` para el rótulo humano.
- `name VARCHAR(255)`.
- `canton_id UUID` y `parish_id UUID NULL`.
- `address TEXT NULL`.
- `archived_at TIMESTAMPTZ NULL`.
- `row_version INTEGER`.
- timestamps.

Una bodega es un lugar físico estable y puede atender a varias obras. El nombre es único dentro de su ubicación.

### `warehouse_projects`

- `warehouse_id UUID` FK con `ON DELETE CASCADE`.
- `project_id UUID` FK con `ON DELETE CASCADE`.
- `is_default BOOLEAN`.
- PK compuesta por `warehouse_id + project_id`.

Un proyecto puede consultar varias bodegas, pero solo una puede ser su bodega predeterminada. La bodega central puede asociarse con varios proyectos.

### `inventory_documents`

- `id UUID` PK.
- `display_number INTEGER`.
- `document_type VARCHAR(30)` — `receipt`, `transfer`, `consumption`, `return`, `adjustment_in`, `adjustment_out` o `reversal`.
- `status VARCHAR(20)` — `draft`, `posted` o `reversed`.
- `project_id UUID NULL` FK a `projects` con `ON DELETE SET NULL`.
- `occurred_on DATE`.
- `reference VARCHAR(255) NULL`.
- `responsible VARCHAR(255)`.
- `reason TEXT NULL`.
- `reverses_document_id UUID NULL` FK a la misma tabla.
- `posted_at TIMESTAMPTZ NULL`.
- `row_version INTEGER`.
- timestamps.

La forma del documento se valida en servicio y PostgreSQL: una entrada genera movimientos positivos; un consumo genera movimientos negativos; una transferencia o devolución genera pares iguales y opuestos entre bodegas distintas.

### `inventory_movements`

- `id UUID` PK.
- `document_id UUID` FK con `ON DELETE CASCADE`.
- `warehouse_id UUID` FK con `ON DELETE RESTRICT`.
- `resource_id UUID` FK con `ON DELETE RESTRICT`.
- `budget_item_id UUID NULL` FK con `ON DELETE SET NULL`.
- `quantity_delta NUMERIC(18,6)` distinto de cero.
- `unit_cost_cents BIGINT NULL` no negativo.
- `total_cost_cents BIGINT NULL` no negativo.
- `notes TEXT NULL`.
- `sort_order INTEGER`.

La unidad no se duplica en el movimiento: se obtiene de `resources.unit_id`, evitando una dependencia transitiva y manteniendo 3FN. `quantity_delta` lleva el signo; los costos permanecen no negativos. `total_cost_cents`, cuando existe, es evidencia monetaria redondeada con `ROUND_HALF_UP`; nunca se calcula con `float`.

## 6. Saldo y exactitud

No existe una tabla de “saldo actual” editable. El saldo se calcula desde movimientos pertenecientes a documentos `posted`:

$$S_{b,r}=\sum \Delta Q_{b,r}$$

donde $b$ es la bodega y $r$ el recurso. Transferencia y devolución generan un movimiento negativo en el origen y otro positivo en el destino dentro de la misma transacción.

Reglas:

- Cantidades: Python `Decimal` y PostgreSQL `NUMERIC(18,6)`.
- Dinero: entero `BIGINT` en centavos USD.
- Nunca `float`.
- La publicación bloquea la fila del documento y vuelve a comprobar el saldo.
- Ninguna salida puede producir saldo negativo.
- Un recurso `non_stock` nunca puede añadirse a una línea.
- Un documento publicado no se edita ni se elimina.
- Una corrección se registra mediante un documento de reversión y otro documento correcto.

## 7. API

- `GET /api/v1/warehouses`
- `POST /api/v1/warehouses`
- `PATCH /api/v1/warehouses/{warehouse_id}`
- `GET /api/v1/inventory/balances`
- `GET /api/v1/inventory/documents`
- `POST /api/v1/inventory/documents`
- `GET /api/v1/inventory/documents/{document_id}`
- `PATCH /api/v1/inventory/documents/{document_id}` — solo borrador.
- `POST /api/v1/inventory/documents/{document_id}/movements`
- `DELETE /api/v1/inventory/documents/{document_id}/movements/{movement_id}` — solo borrador.
- `POST /api/v1/inventory/documents/{document_id}/post`
- `POST /api/v1/inventory/documents/{document_id}/reverse`

`GET /inventory/balances` acepta filtros opcionales `project_id`, `warehouse_id` y `resource_id`. Cada respuesta incluye nombre del recurso, unidad, política, bodega, proyecto y cantidad exacta como cadena decimal.

## 8. Integridad y eliminación

- Movimientos borrador se eliminan en cascada con su documento.
- Recursos, unidades y bodegas referenciados por documentos publicados no se eliminan silenciosamente.
- El borrado definitivo de un proyecto elimina sus asociaciones de bodega y datos propios en cascada. El `project_id` informativo de documentos publicados pasa a `NULL`, conservando intactos bodega, recurso, cantidad, costo y auditoría del kardex.
- La bodega general y el banco de recursos nunca se eliminan al borrar una obra.
- Las reversiones conservan el vínculo con el documento original.

Esta conservación del kardex es intencional: eliminar un traslado publicado haría reaparecer material en la bodega de origen y falsearía el saldo.

## 9. Pruebas de aceptación

- Un material entra a la bodega general y aparece en la consulta global.
- Una transferencia reduce la bodega general y aumenta la bodega de obra en una sola transacción.
- Un consumo se refleja en la obra y puede enlazarse a una partida.
- Un retornable puede enviarse y devolverse.
- Mano de obra, alquiler y transporte son rechazados por inventario.
- Una salida mayor al saldo disponible devuelve `409` y no modifica ninguna cantidad.
- Dos publicaciones concurrentes no permiten saldo negativo.
- Un publicado es inmutable; su reversión deja ambos documentos auditables.
- Los filtros general, obra y bodega devuelven el mismo total reconciliado.
- Todas las cantidades conservan seis decimales y todo dinero permanece en centavos.
