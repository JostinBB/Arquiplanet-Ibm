# Arquiplanet Costos: cronograma y Last Planner

**Fecha:** 2026-08-04

**Estado:** flujo y alcance B aprobados por el usuario

**Rama de partida:** `codex/simple-ux-normalized-data`

## 1. Objetivo

Convertir un presupuesto publicado en un cronograma de obra consultable y controlable dentro del mismo monolito modular. El usuario elige las partidas que le convienen, ajusta rendimientos y dependencias, guarda una línea base, registra avance y gestiona el plan de seis semanas con restricciones y PPC.

## 2. Arquitectura aprobada

Se añade un módulo `schedules` al backend y al frontend existentes. No se despliega un segundo ERP y no se duplica el presupuesto. El flujo es:

```text
Proyecto activo
  → presupuesto publicado
  → partidas seleccionadas
  → actividades y duraciones
  → dependencias y camino crítico
  → línea base
  → avance real
  → plan de seis semanas, restricciones y PPC
```

OpenConstructionERP se usa como referencia funcional permitida por el usuario, pero Arquiplanet mantiene una implementación propia adaptada a Ecuador, con 3FN, claves foráneas reales, fechas `DATE`, centavos enteros y `Decimal`. No se copian sus campos JSON duplicados, rendimientos globales ni operaciones con `float`. Si se incorpora posteriormente código literal cubierto por la licencia comercial, se registrará su versión y aviso en `THIRD_PARTY_NOTICES.md`.

## 3. Límites del incremento

Incluye:

- Calendario laboral configurable con valor inicial Cuenca, Azuay.
- Cronograma generado como borrador desde partidas seleccionadas de un presupuesto publicado.
- Actividades jerárquicas, hitos y tabla Gantt.
- Dependencias FS, SS, FF y SF con desfase.
- Detección de ciclos y cálculo de camino crítico.
- Duración calculada desde cantidad, rendimiento diario y número de cuadrillas.
- Línea base inmutable.
- Avance histórico append-only.
- Ventana de seis semanas.
- Restricciones, compromisos semanales, causas de incumplimiento y PPC.

No incluye:

- BIM 4D, IFC o Revit.
- Nivelación automática de recursos.
- Takt, Monte Carlo o análisis contractual de retrasos.
- Nómina, asignación individual de trabajadores o mantenimiento de equipos.
- Curvas de valor ganado financiero avanzadas.

## 4. Modelo normalizado

### Calendario

- `work_calendars`: proyecto, nombre, horas por día y zona `America/Guayaquil`.
- `work_calendar_weekdays`: un registro por día de semana con indicador laborable.
- `work_calendar_exceptions`: fecha, tipo laborable/no laborable y descripción.

No se codifican feriados ecuatorianos permanentes en el algoritmo. Se siembran valores explícitos y el usuario puede revisar excepciones por proyecto.

### Cronograma

- `schedules`: presupuesto publicado, calendario, nombre, fecha inicial y estado. El proyecto se obtiene del presupuesto y no se duplica.
- `schedule_activities`: jerarquía WBS, nombre, tipo actividad/hito, fechas, duración, cantidad planificada, rendimiento diario, cuadrillas, origen de duración, progreso y estado.
- `schedule_activity_budget_items`: relación N:M normalizada entre actividades y partidas con cantidad asignada.
- `schedule_dependencies`: predecesora, sucesora, tipo FS/SS/FF/SF y desfase entero en días laborables.

Una dependencia no se almacena también en JSON. Toda referencia cruzada usa FK.

### Línea base y avance

- `schedule_baselines`: cronograma, número, nombre, motivo y fecha de creación.
- `schedule_baseline_activities`: copia inmutable de actividad, inicio, fin, duración y cantidad planificada.
- `schedule_progress_entries`: actividad, fecha, cantidad acumulada, porcentaje acumulado, observación y `supersedes_entry_id` opcional.

El último registro válido por actividad es el estado vigente. Una corrección crea otro registro; no altera el anterior.

### Last Planner

- `schedule_constraints`: actividad, tipo, descripción, responsable, fecha requerida, estado y fecha de liberación.
- `weekly_plans`: cronograma, lunes inicial, estado `draft` o `locked` y observaciones.
- `weekly_commitments`: plan, actividad, cantidad comprometida, estado, causa de incumplimiento y notas.

## 5. Cálculos

Duración propuesta:

$$D_{días}=\left\lceil\frac{Q_{planificada}}{R_{diario}\times N_{cuadrillas}}\right\rceil$$

- $Q$, $R$ y cantidades comprometidas usan `Decimal`/`NUMERIC(18,6)`.
- $N_{cuadrillas}$ es entero positivo.
- $D$ es entero en días laborables.
- Si falta rendimiento, la actividad queda **Falta duración**. No se inventa una duración desde el costo.
- Un hito tiene duración cero.

El algoritmo CPM calcula inicio/fin temprano, inicio/fin tardío y holgura usando el calendario de trabajo. Una actividad es crítica cuando su holgura total es cero. Se rechaza cualquier dependencia que cree un ciclo.

PPC semanal:

$$PPC=\operatorname{round}_{2}\left(100\times\frac{C_{completados}}{C_{completados}+C_{no\ completados}}\right)$$

Compromisos retirados antes de bloquear el plan no entran en el denominador. Después del bloqueo no se eliminan; se marcan completados o no completados y, en este último caso, se exige una causa.

## 6. API

- `GET/POST /api/v1/work-calendars`
- `PATCH /api/v1/work-calendars/{calendar_id}`
- `POST /api/v1/work-calendars/{calendar_id}/exceptions`
- `GET/POST /api/v1/schedules`
- `GET /api/v1/schedules/{schedule_id}`
- `POST /api/v1/schedules/from-budget`
- `POST/PATCH /api/v1/schedules/{schedule_id}/activities`
- `POST/DELETE /api/v1/schedules/{schedule_id}/dependencies`
- `POST /api/v1/schedules/{schedule_id}/recalculate`
- `POST /api/v1/schedules/{schedule_id}/baselines`
- `POST /api/v1/schedules/{schedule_id}/progress`
- `GET/POST /api/v1/schedules/{schedule_id}/constraints`
- `GET/POST /api/v1/schedules/{schedule_id}/weekly-plans`
- `POST /api/v1/schedules/{schedule_id}/weekly-plans/{plan_id}/lock`
- `PATCH /api/v1/schedules/{schedule_id}/commitments/{commitment_id}`
- `GET /api/v1/schedules/{schedule_id}/ppc`

La generación recibe `budget_id` y una lista sin duplicados de `budget_item_ids`. Cada ID debe pertenecer al presupuesto publicado.

## 7. Experiencia de usuario

La navegación añade **Cronograma** después de Presupuestos. La pantalla tiene tres pestañas:

1. **Gantt** — tabla y línea temporal, con acciones “Generar desde presupuesto”, “Añadir dependencia” y “Guardar línea base”.
2. **Avance** — cantidad ejecutada, porcentaje y comparación con línea base.
3. **Plan de 6 semanas** — restricciones, compromisos y PPC.

La ruta avanzada de dependencias muestra FS, SS, FF, SF y desfase; el flujo rápido usa FS. No se exige arrastrar barras. Toda edición también funciona con teclado y campos explícitos.

## 8. Integridad y eliminación

- El cronograma pertenece a un proyecto con `ON DELETE CASCADE` mientras no exista una línea base o avance oficial.
- Si contiene línea base, avance o un plan semanal bloqueado, la eliminación definitiva se rechaza y se archiva junto con el proyecto.
- Actividades eliminadas en borrador borran asignaciones y dependencias en cascada.
- Línea base, avance y planes bloqueados son inmutables.
- Una partida de presupuesto usada por una asignación no se borra; los presupuestos publicados ya son inmutables.
- Restricciones y compromisos usan FKs hacia actividades; no UUID sueltos ni listas JSON.

## 9. Pruebas de aceptación

- Solo un presupuesto publicado puede generar un cronograma.
- Solo se crean actividades para las partidas elegidas por el usuario.
- Una duración exacta se redondea hacia arriba al siguiente día laboral.
- Sin rendimiento se muestra “Falta duración” y no se inventa un valor.
- Los días no laborables y excepciones cambian las fechas calculadas.
- Una dependencia cíclica devuelve `409`.
- FS, SS, FF y SF con desfase producen fechas coherentes.
- El camino crítico y holguras se recalculan de forma determinista.
- La línea base permanece sin cambios después de editar el borrador.
- El avance corregido conserva el registro anterior.
- Un compromiso no completado exige causa.
- PPC usa únicamente los compromisos válidos del plan bloqueado.
- Todas las fechas son `DATE`, las cantidades son `Decimal` y no aparece `float` en cálculos oficiales.
