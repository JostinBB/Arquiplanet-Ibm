# Arquiplanet Costos: ejecución real y analítica de obra

**Fecha:** 2026-08-08

**Estado:** diseño conversacional aprobado; pendiente revisión de esta versión escrita

**Rama de partida:** `codex/simple-ux-normalized-data`

## 1. Objetivo

Ampliar el cronograma existente para que un arquitecto pueda planificar con calendarios laborales, registrar lo que realmente ocurrió en obra, comparar línea base, pronóstico vigente y ejecución real, y consultar costo, plazo y productividad sin depender de hojas de cálculo externas.

La experiencia debe ahorrar tiempo: una obra elegida se recuerda, cada pantalla presenta una acción principal, los identificadores técnicos permanecen ocultos y toda métrica incluye una explicación en lenguaje sencillo. La implementación conserva el monolito modular y crea dos dominios explícitos:

- `execution`: hechos diarios de la obra y costos reales no procedentes de inventario.
- `analytics`: lectura y cálculo explicable sobre planificación, ejecución, inventario y presupuesto.

## 2. Fundamento funcional

El diseño sigue estas referencias primarias:

- El Reglamento General de la contratación pública ecuatoriana exige que la metodología y el cronograma de ejecución se sustenten antes del inicio de obra, y que los APU correspondan con las especificaciones técnicas: <https://portal.compraspublicas.gob.ec/sercop/wp-content/uploads/downloads/2026/04/REGLAMENTO-DE-LA-LEY-ORGANICA-DEL-SISTEMA-NACIONAL-DE-CONTRATATCION-PUBLICA..pdf>.
- El GAD de Cuenca solicita APU por rubro y cronograma valorado por etapas en procesos de obra: <https://www.cuenca.gob.ec/sites/default/files/compras/IPP-%20CHBE-001-2024-R.pdf>.
- Oracle Primavera distingue fechas planificadas, reales y restantes, y conserva la lógica de dependencias para pronosticar: <https://docs.oracle.com/cd/F25600_01/English/User_Guides/p6_pro_user/activity_dates.htm>.
- Microsoft Project conserva la línea base para comparar inicio y fin planificados con fechas reales: <https://support.microsoft.com/en-us/project/baseline-start-fields>.
- Lean Construction Institute separa el trabajo que se debe, puede, promete, ejecuta y aprende; PPC mide compromisos terminados en la fecha prometida: <https://leanconstruction.org/lean-topics/last-planner-system/>.
- GAO recomienda actualizar el cronograma con progreso real y lógica, mantener una línea base controlada y vigilar camino crítico, holgura y fecha pronosticada: <https://www.gao.gov/assets/gao-16-89g.pdf>.
- PMI define valor planificado, valor ganado, costo real, SPI y CPI como medidas diferenciadas y auditables: <https://www.pmi.org/learning/library/evm-data-analysis-executive-action-8520>.
- NIST advierte que la productividad de construcción debe medirse de manera significativa en los niveles de tarea y proyecto antes de extrapolar modelos: <https://www.nist.gov/publications/metrics-and-tools-measuring-construction-productivity-technical-and-empirical>.

Estas referencias guían el producto; no se copia código ni una interfaz de terceros.

## 3. Alcance

### Incluye

- Calendario mensual y semanal de actividades.
- Calendario predeterminado de obra y excepción opcional por actividad.
- Línea base inmutable, pronóstico vigente y ejecución real en el mismo Gantt.
- Fecha de corte explícita.
- Parte diario borrador/publicado con clima, responsable, jornada y novedades.
- Cantidad ejecutada, horas, cuadrilla, equipos, inicio/fin real y duración restante.
- Costos reales de mano de obra, equipo, transporte, subcontrato e imprevistos.
- Material real tomado del libro de inventario publicado, sin duplicación.
- Plan de seis semanas, restricciones, compromisos, PPC y causas de incumplimiento existentes.
- Curvas S de valor planificado, valor ganado y costo real.
- Productividad planificada contra real.
- SPI, CPI, variaciones, ETC, EAC y fecha final pronosticada.
- Alertas de atraso, sobrecosto, bajo rendimiento, consumo anormal y trabajo fuera de calendario.
- Comparación entre obras cuando exista información comparable.
- Explicaciones de uso dentro de la interfaz y en `README.md`.

### No incluye en esta entrega

- Nómina, roles de pago o contabilidad general.
- Facturación, cuentas por pagar o conciliación bancaria.
- Telemetría automática de maquinaria.
- Nivelación automática de recursos.
- Simulación Monte Carlo o análisis contractual de retrasos.
- Entrenamiento de modelos de aprendizaje automático con una muestra insuficiente.
- BIM 4D, IFC o Revit.

La base queda preparada para añadir modelos predictivos mediante un adaptador futuro, pero esta entrega usa estadística y fórmulas deterministas que el usuario puede auditar.

## 4. Arquitectura modular

```text
projects ───────────────┐
budgets → apus ─────────┼→ schedules → execution → analytics
inventory ──────────────┘       ↑           ↑          ↑
costs (funciones puras) ────────┴───────────┴──────────┘
```

### `schedules`

Es dueño del plan:

- calendarios laborales y excepciones;
- actividades, cantidades asignadas y dependencias;
- CPM, camino crítico y holgura;
- línea base;
- pronóstico vigente;
- restricciones, plan de seis semanas y PPC.

No almacena costos realmente incurridos ni partes diarios.

### `execution`

Es dueño de los hechos de campo:

- cabecera del parte diario;
- avance diario por actividad;
- horas y cuadrillas;
- uso de equipos y novedades;
- costos reales manuales;
- publicación y corrección auditada.

No recalcula APU, presupuesto ni saldo de inventario.

### `inventory`

Continúa siendo el único dueño de entradas, consumos, devoluciones, transferencias y costos unitarios de materiales. `execution` enlaza el documento o línea que sustenta el consumo, pero no copia el movimiento.

### `analytics`

Es un módulo de lectura. Obtiene datos mediante servicios de consulta explícitos de `schedules`, `execution`, `inventory` y `budgets`, y devuelve valores calculados. No modifica esos dominios ni mantiene una segunda fuente de verdad.

### `costs`

Conserva funciones matemáticas puras para centavos y `Decimal`. No importa ORM, FastAPI ni React.

### Criterio de POO

La POO se usa solo cuando aporta identidad o un valor cohesivo:

- modelos SQLAlchemy para entidades e historial;
- modelos Pydantic para contratos HTTP;
- `dataclass(frozen=True)` para `CalendarDay`, `ActivityActualState`, `EarnedValueSnapshot`, `ForecastResult`, `CurvePoint` y `AnalyticsAlert`;
- calculadores puros para calendario, pronóstico, valor ganado y anomalías;
- servicios funcionales para transacciones y coordinación entre módulos.

No se crean jerarquías de clases, repositorios genéricos ni una interfaz de modelo predictivo antes de tener un segundo algoritmo real.

## 5. Modelo de datos

### Cambios en planificación

`schedule_activities` añade:

- `work_calendar_id` nullable: calendario específico de actividad; si es `NULL`, usa el calendario del cronograma.

Las fechas reales no se copian en la actividad. Se derivan en una consulta por lote desde partes publicados para evitar dos fuentes de verdad.

### `daily_reports`

- `id` UUID.
- `project_id` FK obligatoria.
- `schedule_id` FK obligatoria.
- `report_date` `DATE`.
- `responsible` texto obligatorio.
- `weather` catálogo: `despejado`, `nublado`, `lluvia`, `tormenta`, `otro`.
- `working_hours` `NUMERIC(18,6)` positivo.
- `general_notes` nullable.
- `status`: `draft`, `published`, `corrected`.
- `corrects_report_id` FK nullable y única.
- `published_at` nullable.
- `row_version` para concurrencia optimista.
- marcas de creación y actualización.

Restricciones:

- un solo parte efectivo por cronograma y fecha;
- una corrección sustituye exactamente un parte publicado;
- un parte publicado o corregido es inmutable;
- el proyecto y cronograma deben coincidir.

### `daily_activity_entries`

- `id` UUID.
- `daily_report_id` FK con cascada.
- `activity_id` FK restrictiva mientras el parte sea oficial.
- `entry_status`: `worked`, `started`, `completed`, `suspended`, `not_worked`.
- `quantity_today` `NUMERIC(18,6)` no negativo.
- `work_hours` `NUMERIC(18,6)` no negativo.
- `crew_size` entero no negativo.
- `remaining_duration_days` entero nullable y no negativo.
- `notes` nullable.

Una actividad aparece como máximo una vez en cada parte. El inicio real es la primera entrada efectiva `started` o `worked`; el fin real es la entrada efectiva `completed`. La cantidad acumulada es la suma de `quantity_today` de partes efectivos hasta la fecha de corte.

### `execution_cost_entries`

- `id` UUID.
- `daily_report_id` FK con cascada.
- `activity_id` FK obligatoria.
- `budget_item_id` FK obligatoria.
- `category`: `labor`, `equipment`, `transport`, `subcontract`, `extra`.
- `description` obligatoria.
- `quantity` `NUMERIC(18,6)` positiva.
- `unit_cost_cents` entero seguro y no negativo.
- `total_cents` entero seguro, calculado con `ROUND_HALF_UP`.
- `reference` nullable para factura, recibo u observación.

Los materiales no son una categoría manual. Su costo real procede de líneas de inventario publicadas con `budget_item_id`; las devoluciones reducen el costo efectivo con el signo del movimiento.

### Datos derivados, no tablas paralelas

`analytics` no almacena saldos, acumulados, KPI ni curvas S. Cada respuesta incluye:

- `status_date`;
- `formula_version`;
- fecha y hora de cálculo;
- identificadores de línea base y cronograma usados;
- avisos de información insuficiente.

Esto evita que un KPI materializado quede desactualizado cuando se corrige un parte o se revierte inventario.

## 6. Calendario, fechas y pronóstico

### Calendarios

- El cronograma conserva un calendario predeterminado.
- Una actividad puede seleccionar otro calendario de la misma obra.
- Las excepciones tienen prioridad sobre el día semanal.
- Un parte puede declarar trabajo en un día no laborable; exige motivo y genera una alerta, pero no se rechaza porque una obra real puede trabajar por recuperación o emergencia.
- La zona horaria es `America/Guayaquil`; las fechas de obra siguen siendo `DATE`.

### Tres capas de fechas

1. **Línea base:** copia inmutable de inicio, fin, duración, cantidad y valor presupuestado aprobados.
2. **Pronóstico vigente:** fechas recalculadas para el trabajo restante.
3. **Real:** inicio, fin y cantidades derivados de partes publicados.

La interfaz nunca llama “planificado” a las tres capas. Cada color, tabla y exportación usa nombres explícitos.

### Recálculo a la fecha de corte

Para cada actividad:

- completada: conserva inicio y fin reales;
- iniciada: conserva inicio real y calcula el trabajo restante desde el siguiente día laborable después de la fecha de corte;
- no iniciada: calcula inicio desde predecesoras y calendarios;
- suspendida: no consume días hasta una entrada posterior que reanude trabajo;
- hito: mantiene duración cero.

La duración restante usa este orden:

1. `remaining_duration_days` declarado en el último parte efectivo;
2. productividad real mediana de los últimos cinco días positivos, solo si existen al menos tres observaciones;
3. productividad planificada del APU/actividad;
4. duración manual restante proporcional;
5. estado **Falta estimación** si ninguna fuente existe.

La mediana reduce la influencia de un día extremo y sigue siendo explicable. El resultado identifica qué regla utilizó.

Las dependencias FS, SS, FF y SF existentes se aplican al trabajo restante. Un dato real nunca se mueve hacia atrás para satisfacer una dependencia; si existe una contradicción, se conserva el hecho y se emite una alerta de lógica.

## 7. Costos y valor ganado

Todo dinero permanece como entero en centavos dentro del rango seguro del contrato. Cantidades, horas, rendimientos, porcentajes e índices usan `Decimal` y `NUMERIC`, nunca `float`.

### Plan distribuido

El valor presupuestado asignado a una actividad se distribuye linealmente entre sus días laborables de línea base. Esta distribución inicial es explícita y reproducible; no se inventa una curva distinta sin una regla aprobada por el usuario.

Para cada enlace actividad–partida:

$$BAC_{asignación}=Q_{asignada}\times PU_{partida}$$

Una partida puede dividirse entre varias actividades, pero la suma de cantidades asignadas no puede superar la cantidad de la partida. El BAC de la actividad es la suma de sus asignaciones. Una actividad manual sin partida participa en CPM y productividad, pero se identifica como **Sin valor presupuestado** y no entra en PV, EV, SPI ni CPI.

Por fecha de corte:

$$PV=\sum \text{valor presupuestado programado hasta la fecha}$$

### Valor ganado físico

Por actividad:

$$avance=\min\left(\frac{Q_{real\ acumulada}}{Q_{planificada}},1\right)$$

$$EV=\sum \operatorname{round}(avance\times BAC_{actividad})$$

Si la cantidad real supera el plan, se muestra el exceso, pero EV se limita al 100 % para no ganar dos veces el mismo alcance.

### Costo real

$$AC=AC_{materiales\ publicados}+AC_{partes\ publicados}$$

- materiales: cantidad firmada por costo unitario de la línea de inventario;
- mano de obra, equipo, transporte, subcontrato y extra: líneas del parte;
- documentos borrador no cuentan;
- una reversión o devolución modifica el acumulado con su signo contable.

Para que el material sea automático y no un precio inventado por `analytics`, la publicación de inventario completa la valoración:

- una recepción o ajuste de entrada exige costo unitario;
- una transferencia conserva el costo de la bodega de origen;
- un consumo sin costo escrito toma el costo promedio ponderado móvil publicado de esa bodega y recurso;
- el costo unitario y total usados quedan congelados en la línea publicada;
- una reversión copia y cambia el signo del costo original;
- un movimiento histórico sin información suficiente conserva costo `NULL` y produce el aviso `MATERIAL_COST_MISSING`; no se reemplaza con el último precio del banco.

El promedio ponderado usa cantidades y costos publicados anteriores al documento, con `Decimal` y redondeo monetario `ROUND_HALF_UP`. Una salida nunca cambia retroactivamente el costo de otra salida ya publicada.

### Indicadores

$$SV=EV-PV$$

$$CV=EV-AC$$

$$SPI=\frac{EV}{PV}$$

$$CPI=\frac{EV}{AC}$$

$$ETC=\frac{BAC-EV}{CPI}$$

$$EAC=AC+ETC$$

Las divisiones sin denominador positivo devuelven `null` y la interfaz muestra **Aún no hay datos suficientes**, nunca cero ni infinito. EAC se etiqueta como “pronóstico si continúa la eficiencia de costo actual”. La fecha final pronosticada procede del CPM con duración restante, no de convertir SPI directamente en días.

### Curvas S

Cada punto diario o semanal contiene:

- fecha final del periodo;
- PV acumulado;
- EV acumulado;
- AC acumulado;
- porcentaje físico acumulado.

No se suavizan datos reales. La agrupación semanal termina el domingo y respeta fechas civiles de Ecuador; el trabajo planificado sigue el calendario laboral de cada actividad.

## 8. Analítica y alertas

### Primera etapa explicable

- resumen de costo y plazo;
- curvas S;
- SPI, CPI, SV, CV, ETC y EAC;
- fecha final y días de variación frente a la línea base;
- productividad por actividad, APU, cuadrilla y obra;
- tendencia móvil basada en mediana;
- consumo de materiales frente al componente del APU;
- cumplimiento de hitos, camino crítico y PPC;
- comparación entre obras con la misma unidad y clasificación.

### Reglas iniciales de alerta

- `SPI < 0.90` con PV positivo: atraso de valor ganado;
- `CPI < 0.90` con AC positivo: baja eficiencia de costo;
- actividad crítica con fin pronosticado posterior a línea base;
- productividad real menor al 80 % de la planificada con tres o más observaciones;
- consumo acumulado de un material superior a cantidad APU con desperdicio incluido;
- trabajo fuera del calendario asignado;
- cantidad real superior al plan;
- fechas reales incompatibles con la lógica de dependencias;
- actividad sin estimación restante.

Cada alerta devuelve severidad, texto sencillo, fórmula/regla, valores comparados, fecha de corte y enlaces a la actividad y registros fuente. Los umbrales se mantienen como configuración de aplicación versionada, no como números dispersos en React.

### Ciencia de datos futura

Un modelo predictivo solo se habilitará cuando existan suficientes observaciones comparables y una validación reproducible. Deberá:

- entrenarse fuera de la transacción operacional;
- versionar conjunto de datos, características, algoritmo y métricas;
- mostrar intervalo de confianza y explicación;
- compararse contra la mediana y el pronóstico determinista;
- permanecer en modo lectura;
- poder desactivarse sin perder ninguna función principal.

## 9. API propuesta

### Ejecución

- `GET /api/v1/daily-reports?project_id=&date_from=&date_to=&status=`
- `POST /api/v1/daily-reports` con cabecera, actividades y costos en una sola transacción.
- `GET /api/v1/daily-reports/{report_id}`
- `PATCH /api/v1/daily-reports/{report_id}` solo en borrador.
- `POST /api/v1/daily-reports/{report_id}/publish`
- `POST /api/v1/daily-reports/{report_id}/correct` crea un nuevo borrador enlazado.
- `DELETE /api/v1/daily-reports/{report_id}` solo en borrador.
- `GET /api/v1/schedules/{schedule_id}/actual-state?status_date=`
- `POST /api/v1/schedules/{schedule_id}/forecast` recalcula el pronóstico a la fecha de corte.

El cuerpo atómico evita partes huérfanos o costos publicados sin su avance. La publicación bloquea proyecto, cronograma y parte en un orden estable.

### Analítica

- `GET /api/v1/analytics/projects/{project_id}/overview?status_date=&baseline_id=`
- `GET /api/v1/analytics/projects/{project_id}/s-curve?status_date=&interval=daily|weekly`
- `GET /api/v1/analytics/projects/{project_id}/productivity?status_date=&group_by=activity|apu|crew`
- `GET /api/v1/analytics/projects/{project_id}/alerts?status_date=&severity=`
- `GET /api/v1/analytics/projects/compare?project_ids=&classification=&status_date=`

Las consultas requieren una línea base para PV/SPI. Sin ella, devuelven el resto del análisis y un aviso estructurado `BASELINE_REQUIRED_FOR_PLANNED_VALUE`.

## 10. Experiencia de usuario

### Navegación

Se añaden módulos visibles:

- **Ejecución** después de Cronograma.
- **Analítica** después de Almacén.

La obra activa y la última vista elegida se recuerdan localmente. No se muestran UUID, nombres de tabla ni códigos importados.

### Cronograma

Cinco vistas:

1. **Calendario:** mes/semana, actividades y estado por día; clic en fecha abre el parte.
2. **Gantt:** línea base gris, pronóstico azul, real verde y atraso rojo; fecha de corte vertical.
3. **Avance:** cantidad, inicio/fin real y duración restante por actividad.
4. **Seis semanas:** restricciones, compromisos y PPC.
5. **Control:** acceso resumido a curva S y KPI del cronograma.

La acción principal es siempre visible. Las opciones avanzadas permanecen dentro de un bloque desplegable. Mover una actividad no altera hechos reales; recalcula únicamente el pronóstico pendiente.

### Ejecución

Flujo de un parte:

1. elegir fecha y responsable;
2. marcar las actividades trabajadas desde las programadas para ese día;
3. escribir cantidad, horas, cuadrilla y novedades;
4. añadir costos no materiales solo cuando existan;
5. revisar un resumen y publicar.

El sistema propone las actividades del calendario, copia valores comunes del último parte como ayuda y permite guardar borrador. Nunca publica automáticamente.

### Analítica

Orden de lectura:

1. frase resumen: “En fecha”, “Atrasada” o “Con sobrecosto”;
2. cuatro tarjetas: avance físico, variación final, costo final estimado y confiabilidad semanal;
3. curva S;
4. alertas priorizadas;
5. productividad y detalle de fórmulas.

Los acrónimos aparecen como texto secundario: “Eficiencia de plazo (SPI)”. Cada tarjeta incluye **Cómo se calcula** y **Ver registros usados**.

### Ayuda y ahorro de tiempo

- estados vacíos indican el siguiente paso con un botón;
- validación junto al campo y resumen de errores al inicio del formulario;
- confirmación solo para publicar, corregir o borrar;
- valores por defecto: fecha de hoy, calendario de la obra y responsable anterior;
- búsqueda por nombre, no por código;
- filtros persistentes por obra y periodo;
- guía rápida contextual en cada módulo;
- `README.md` explica el flujo completo con un ejemplo de una semana de obra.

### Accesibilidad y responsive

- navegación completa por teclado;
- botones con texto y estado visible, no solo color;
- tablas dentro de contenedor desplazable sin desbordar la página;
- gráficos con tabla equivalente y descripción accesible;
- contraste AA;
- objetivos táctiles de al menos 44 px;
- formularios de una columna en móvil;
- estados de carga con `role="status"` y errores con `role="alert"`.

## 11. Errores e integridad

- Un parte requiere responsable y al menos una actividad o novedad general justificativa.
- La fecha no puede ser anterior al inicio contractual del cronograma.
- Trabajo fuera de calendario requiere motivo y crea alerta.
- Una línea de costo requiere actividad y partida de la misma obra.
- No existe categoría manual de material.
- Cantidades, horas y costos se validan antes de mutar la sesión.
- Una cantidad real puede superar el plan; EV se limita y la interfaz advierte el exceso.
- Partes publicados son inmutables; una corrección crea un nuevo registro y conserva ambos.
- Solo la versión efectiva de una cadena de correcciones interviene en cálculos.
- El borrado de un proyecto se bloquea si tiene partes publicados; los borradores siguen la política de cascada del proyecto.
- La archivación de actividad, presupuesto o recurso no elimina evidencia oficial.
- La publicación concurrente usa locks explícitos compatibles con PostgreSQL.
- El orden global de lock es proyecto → cronograma → parte → inventario relacionado.
- `analytics` usa una transacción de lectura consistente para no combinar cortes distintos.
- Resultados insuficientes devuelven `null` y avisos; nunca valores fabricados.

## 12. Migración y compatibilidad

- Nueva migración Alembic `0008_execution_analytics` sobre `0007`.
- Los registros actuales de `schedule_progress_entries` se conservan.
- El último progreso histórico vigente anterior al primer parte actúa como cantidad de apertura de la actividad; después se suman únicamente cantidades diarias efectivas.
- La API de avance existente sigue funcionando durante esta entrega como adaptador: calcula el incremento frente al estado efectivo y crea un parte diario mínimo publicado con actor `local-admin`. No vuelve a escribir dos fuentes de avance.
- Si el cliente envía una cantidad acumulada menor, el adaptador exige `supersedes_entry_id` y crea una corrección del parte efectivo; nunca inserta una cantidad diaria negativa.
- La interfaz nueva usa directamente `execution` y siempre solicita cantidad del día, no acumulada.
- No se reescriben presupuestos, APU, inventario ni líneas base existentes.
- La migración añade índices por proyecto/fecha, cronograma/fecha, actividad/fecha y claves de costo.
- Upgrade y downgrade se prueban en SQLite para estructura y en PostgreSQL mediante Docker para comportamiento real de locks y restricciones.

## 13. Pruebas y aceptación

### Backend

- calendario de obra y override por actividad;
- feriados, fines de semana y trabajo extraordinario;
- creación atómica, edición de borrador, publicación y corrección de parte;
- fechas y cantidades reales derivadas;
- costo material desde inventario sin duplicación;
- costos manuales exactos;
- pronóstico con actividades completas, en curso, suspendidas y futuras;
- mediana de productividad y reglas de fallback;
- PV, EV, AC, SV, CV, SPI, CPI, ETC y EAC;
- curva diaria/semanal y redondeo;
- alertas y datos insuficientes;
- pertenencia entre proyectos y protección de históricos;
- carreras de publicación/corrección/borrado;
- contrato arquitectónico: `analytics` no escribe dominios fuente.

### Frontend

- flujo completo de parte diario con una acción principal;
- valores por defecto y persistencia de obra/filtros;
- calendario mes/semana;
- Gantt con tres capas y leyenda textual;
- fecha de corte y recálculo;
- curva S con tabla accesible;
- estados de carga, error, vacío y reintento;
- explicaciones de fórmulas y enlaces a registros;
- navegación por teclado y responsive móvil.

### Integración

Caso de aceptación:

1. crear una obra en Cuenca y calendario lunes a viernes;
2. publicar APU y presupuesto;
3. generar cronograma y guardar línea base;
4. publicar una entrada de material y consumirla contra una partida;
5. crear un parte con avance, mano de obra y equipo;
6. publicar el parte;
7. comprobar fechas reales y pronóstico recalculado;
8. comprobar PV, EV, AC, SPI, CPI, EAC y curva S;
9. corregir el parte y verificar historial y nuevos cálculos;
10. revisar la misma información a 390 px sin desbordamiento de página.

## 14. Documentación

`README.md` se actualizará con:

- flujo “Planificar → Ejecutar → Medir → Aprender”;
- árbol de módulos `execution` y `analytics`;
- fórmulas de productividad y valor ganado en LaTeX;
- diagrama ER de partes y costos;
- diagrama de clases con los valores inmutables de cálculo;
- casos de uso actualizados;
- secuencia de publicación de parte y recálculo;
- secuencia inventario → costo real → analítica;
- explicación de los tres calendarios visuales: línea base, pronóstico y real;
- guía rápida con ejemplo semanal;
- significado sencillo de cada KPI y cuándo aparece `N/D`;
- límites de la primera etapa estadística y condiciones para ML futuro.

## 15. Criterios de finalización

La entrega se considera terminada únicamente cuando:

- `execution` y `analytics` existen como módulos backend/frontend separados;
- la base y API cumplen las reglas anteriores;
- la interfaz permite completar el caso de aceptación sin editar códigos técnicos;
- calendario, Gantt y analítica muestran plan, pronóstico y real sin ambigüedad;
- la ayuda contextual explica cada paso y fórmula;
- pruebas backend/frontend, lint, build, migraciones y Docker están verdes;
- se verifica manualmente escritorio y móvil;
- `README.md` contiene diagramas, fórmulas y guía de uso coherentes con el código real;
- el repositorio queda limpio, versionado y publicado en la rama de trabajo.
