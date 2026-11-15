# Seguridad local y validación estricta

**Fecha:** 2026-08-04  
**Decisión:** uso local de un solo usuario

## Propósito

Impedir que la demo exponga FastAPI o PostgreSQL a la red y rechazar entradas que puedan alterar la consistencia, agotar recursos o producir documentos inseguros. Este incremento no afirma protección para Internet y no añade autenticación.

## Frontera de confianza

El único punto accesible desde el host será Nginx en `127.0.0.1:5173`. Nginx servirá React y reenviará `/api/` a FastAPI por una red Docker interna. FastAPI y PostgreSQL no publicarán puertos. Un proceso que ya ejecute código en la misma computadora permanece fuera del modelo de protección; antes de habilitar LAN o Internet se requerirá otro diseño con autenticación y autorización.

## Controles

- Dos redes Compose: `edge` para el frontend y `internal` para frontend, backend y base; `internal` se declara privada.
- Publicación exacta `127.0.0.1:${FRONTEND_PORT}:8080`.
- CORS con orígenes locales exactos, métodos y headers en allowlist.
- Hosts confiables configurables y documentación OpenAPI deshabilitada en Docker.
- Cuerpo máximo de 1 MiB.
- CSP de mismo origen, bloqueo de frames/objetos, `nosniff`, `no-referrer`, Permissions Policy mínima y `no-store` en API.
- Mensajes `500` sin detalles internos y correlación UUID para soporte.
- Filenames saneados antes de construir `Content-Disposition`.
- Neutralización de texto con prefijos `=`, `+`, `-` y `@` en formatos tabulares.

## Contrato de validación

Todas las mutaciones usan Pydantic con `extra="forbid"`, cadenas recortadas y límites coherentes:

| Dato | Regla |
| --- | --- |
| Nombre | 1–255 caracteres no blancos |
| Descripción/notas | máximo 2.000 caracteres |
| Motivo de publicación | 3–500 caracteres |
| Fuente/proveedor | máximo 255 caracteres |
| Moneda | `USD` |
| Tasas y desperdicio | 0–1, seis decimales |
| Cantidad/coeficiente/rendimiento | >0 y ≤1.000.000.000, seis decimales |
| Dinero recibido | 0–9.000.000.000.000 centavos |
| Selección de exportación | 1–100 UUID únicos |

La API valida forma; los servicios validan existencia, pertenencia, estado y vigencia; PostgreSQL replica las reglas críticas con `CHECK`, FK y unicidades. La aplicación no usa `float` para dinero ni cantidades oficiales.

## Migración

Una migración `0006`:

1. Comprueba que los datos existentes cumplen los nuevos rangos.
2. Añade constraints de estados, cantidades, tasas, dinero, ubicación exclusiva y ajustes coherentes.
3. Sincroniza cada `code_counter` con el máximo `display_number + 1` del alcance correspondiente.
4. Conserva los catálogos compartidos y la cascada de datos propiedad del proyecto.

La migración debe probarse sobre una base PostgreSQL 16 con datos previos a `0005`, seguida por la creación de nuevos proyectos, recursos, APUs y presupuestos para demostrar que la numeración no se repite.

## Errores

- `400/422`: entrada inválida, campo y acción correctiva.
- `409`: `row_version` desactualizado.
- `413`: cuerpo superior a 1 MiB.
- `500`: mensaje genérico y correlación; el detalle solo se registra localmente.

## Pruebas de aceptación

- Desde el host no responde ningún puerto de backend ni PostgreSQL.
- El frontend y `/api/v1/health` funcionan por `127.0.0.1:5173`.
- Hosts/orígenes no permitidos son rechazados.
- Las cabeceras requeridas aparecen en HTML y API.
- Campos extra, cadenas blancas, tasas >100 %, cifras fuera de rango y selecciones masivas devuelven error.
- Una actualización PostgreSQL real continúa la numeración sin duplicados.
- Las suites actuales conservan exactitud monetaria, cascadas e inmutabilidad.

