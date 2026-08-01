# Biblioteca, clasificación y cálculo de APUs

**Fecha:** 2026-08-01  
**Estado:** aprobado para planificación  
**Fuente funcional:** `PRESUPUESTO (1) - completo (1).xlsx`

## 1. Objetivo

Ampliar Arquiplanet Costos para que recursos, precios, APUs y presupuestos formen un flujo único, ordenado y reutilizable. El sistema debe reproducir la estructura de cálculo del Excel de referencia, conservar todos los importes oficiales como centavos enteros y permitir que el usuario copie únicamente los APUs generales o de otros proyectos que le resulten útiles.

## 2. Alcance funcional

La entrega incluye:

- códigos internos automáticos para recursos, APUs y copias;
- precios agrupados por categoría del recurso;
- ingreso directo de precios por la unidad elegida, incluido precio por kilogramo;
- clasificación de APUs y partidas en nueve capítulos de obra;
- precio unitario completo del APU, incluidos indirectos y otros indirectos;
- biblioteca general de APUs y APUs propios de cada proyecto;
- selección múltiple y copia opcional desde la biblioteca general o desde otro proyecto;
- vínculo explícito entre una partida presupuestaria y una versión publicada de APU;
- carga del presupuesto del Excel con sus capítulos y partidas;
- exportación del presupuesto completo y de APUs seleccionados;
- presentación legible de fórmulas mediante KaTeX;
- pruebas unitarias, de API, de interfaz y de exportación para los cálculos oficiales.

Las presentaciones de compra convertibles —por ejemplo, saco de 20 kg frente a saco de 50 kg— quedan fuera de esta entrega. Cuando la unidad sea `kg`, el usuario registrará directamente el precio por kilogramo. Esto evita imponer conversiones que el usuario no solicitó.

## 3. Catálogo de clasificaciones

El backend mantendrá las siguientes claves estables y la interfaz mostrará sus nombres en español:

| Clave | Nombre | Prefijo APU |
|---|---|---|
| `preliminares` | OBRAS PRELIMINARES | `PRE` |
| `drenes_subdrenes` | DRENES Y SUBDRENES | `DRE` |
| `hidrosanitarias` | OBRAS HIDROSANITARIAS | `HID` |
| `cimentacion` | CIMENTACIÓN | `CIM` |
| `estructura_metalica` | ESTRUCTURA METÁLICA | `MET` |
| `mamposteria` | MAMPOSTERÍA | `MAM` |
| `acabados` | ACABADOS | `ACA` |
| `electrico` | SISTEMA ELÉCTRICO | `ELE` |
| `exteriores` | EXTERIORES | `EXT` |

Todo APU tendrá una clasificación. Las secciones de presupuesto usarán las mismas claves, evitando nombres libres incompatibles. Los nombres visibles conservarán mayúsculas y tildes; las claves persistidas no dependerán del texto visible.

## 4. Recursos, unidades y precios

### 4.1 Unidades

El usuario selecciona la unidad real del precio. Si selecciona `kg`, `m`, `m²`, `m³`, `h` o cualquier otra unidad, el importe ingresado representa el precio de exactamente una unidad. No hay conversión automática de empaques.

### 4.2 Códigos automáticos

El formulario no exigirá escribir códigos. El backend asignará códigos consecutivos por espacio de nombres usando un contador bloqueado transaccionalmente:

- `MAT-0001` para materiales;
- `MO-0001` para mano de obra;
- `EQ-0001` para equipos;
- `TR-0001` para transporte;
- `AUX-0001` para auxiliares;
- `APU-PRE-0001`, `APU-CIM-0001`, etc., para APUs.

Los códigos seguirán guardados, auditados y exportados. En la interfaz serán información secundaria y no un dato obligatorio de creación. Los códigos importados `XLS-*` se conservarán para no romper trazabilidad.

### 4.3 Registro de precios

El precio se escribe en dólares en la interfaz y se convierte una sola vez a centavos mediante redondeo decimal `ROUND_HALF_UP`. La API y la base de datos solo almacenan `amount_cents BIGINT`. Cada precio conserva recurso, proveedor, fuente, fecha, vigencia, ubicación, impuestos y notas.

La pantalla de precios se agrupará primero por la categoría del recurso y después por recurso. Permitirá filtrar por material, mano de obra, equipo, transporte y auxiliar.

## 5. Modelo de APU

### 5.1 Alcance y procedencia

Un APU tendrá:

- `scope`: `general` o `project`;
- `project_id`: nulo para biblioteca general y obligatorio para APU de proyecto;
- `source_apu_id`: APU original cuando proviene de una copia;
- `classification`: una de las nueve claves oficiales;
- código automático, nombre, descripción y unidad de salida;
- versiones borrador y publicadas;
- tasa de indirectos, otros indirectos y precio unitario total por versión.

Los APUs importados actualmente se marcarán como `general`. Su clasificación se recuperará del capítulo del presupuesto del Excel cuando exista una referencia; los casos sin referencia se clasificarán mediante una tabla explícita de importación revisable, no mediante coincidencias silenciosas.

### 5.2 Entradas de componentes

Cada componente conservará por separado:

- categoría del recurso;
- cantidad de entrada `NUMERIC(18,6)`;
- tarifa o precio fijado en centavos;
- rendimiento `NUMERIC(18,6)` cuando aplique;
- desperdicio `NUMERIC(18,6)`, con valor inicial cero;
- coeficiente efectivo `NUMERIC(18,6)` para auditoría;
- subtotal oficial en centavos.

Para no modificar costos históricos, el coeficiente efectivo existente seguirá siendo el valor oficial de versiones ya publicadas. Al migrar componentes existentes, se inferirá la cantidad de entrada como `coeficiente / rendimiento` en equipo y mano de obra cuando el rendimiento sea válido; en materiales y transporte será igual al coeficiente. Las nuevas ediciones recalcularán el coeficiente a partir de los campos visibles.

## 6. Fórmulas oficiales

Las fórmulas siguen la estructura de la hoja `APUS`. El desperdicio se mantiene porque ya forma parte del dominio de Arquiplanet; con desperdicio cero, las fórmulas coinciden exactamente con el Excel.

### 6.1 Equipo y mano de obra

\[
q_{efectiva}=q\times r\times(1+d)
\]

\[
C=\operatorname{ROUND\_HALF\_UP}(P_{centavos}\times q_{efectiva})
\]

Donde `q` es cantidad, `r` es rendimiento, `d` es desperdicio y `P` es tarifa o jornal por hora.

### 6.2 Materiales y transporte

\[
q_{efectiva}=q\times(1+d)
\]

\[
C=\operatorname{ROUND\_HALF\_UP}(P_{centavos}\times q_{efectiva})
\]

### 6.3 Subtotales y precio unitario del APU

\[
C_D=C_E+C_MO+C_M+C_T
\]

\[
C_I=\operatorname{ROUND\_HALF\_UP}(C_D\times t_I)
\]

\[
P_{APU}=C_D+C_I+C_{OI}
\]

La tasa inicial será `0.150000`, como en el Excel, pero el usuario podrá modificarla en cada versión borrador. `C_OI` será un importe opcional en centavos. La publicación congela todos los valores y fórmulas de la versión.

### 6.4 Partidas y presupuesto

\[
C_{partida}=\operatorname{ROUND\_HALF\_UP}(P_{APU}\times q_{partida})
\]

\[
C_{capitulo}=\sum C_{partida}
\]

\[
C_{directo\ presupuesto}=\sum C_{capitulo}
\]

Los ajustes adicionales del presupuesto continuarán siendo explícitos y configurables. No se aplicará automáticamente un segundo 15 % a todos los presupuestos; el usuario podrá añadirlo cuando el contrato lo requiera. El presupuesto importado del Excel sí incluirá un ajuste explícito de 15 %, porque la celda `F104` lo aplica sobre el subtotal de capítulos y es necesario conservar el total de la fuente. La interfaz mostrará este ajuste por separado para que la doble incidencia no quede oculta.

Todos los redondeos oficiales se realizan en centavos por línea y los totales suman líneas ya redondeadas. Nunca se usa `float`.

## 7. Biblioteca y copias selectivas

La pantalla de APUs tendrá tres contextos:

1. **Biblioteca general:** plantillas reutilizables sin proyecto.
2. **Proyecto actual:** APUs propios del proyecto seleccionado.
3. **Otro proyecto:** origen opcional para copiar trabajos anteriores.

El usuario podrá filtrar, seleccionar uno o varios APUs y pulsar **Copiar al proyecto**. Solo se copiarán los seleccionados. La copia incluirá la última versión publicada, sus componentes, precios congelados, clasificación y unidad; quedará como una nueva versión borrador del APU de destino para que el usuario la revise y publique. Cambiar la plantilla original nunca modificará la copia ni un presupuesto existente.

Si el origen no tiene una versión publicada, no podrá copiarse y la interfaz explicará que primero debe publicarse. Una copia repetida se permitirá, pero se distinguirá mediante código nuevo y referencia al origen.

## 8. Unión con el presupuesto del Excel

Se creará un presupuesto dentro del proyecto de demostración usando las nueve secciones del archivo. Cada fila de presupuesto se vinculará a una versión publicada de APU.

- Cuando el Excel referencia un APU detallado existente, se usará el APU importado correspondiente.
- Cuando una partida no tenga APU detallado en la hoja `APUS`, se creará un APU de referencia claramente identificado, con un recurso auxiliar de precio congelado y coeficiente uno. Esto permitirá importar el presupuesto completo sin inventar una descomposición inexistente.
- La descripción del APU de referencia indicará que solo contiene el precio ofertado del Excel y necesita descomposición técnica si se desea reutilizar como plantilla.

La cantidad, unidad y precio unitario de cada partida se conciliarán contra la hoja `PRESUPUESTO`. La suma por sección y el total se verificarán antes de considerar terminada la carga.

## 9. Interfaz

### 9.1 Recursos y precios

- código automático visible como metadato;
- selector de unidad con explicación: “El precio corresponde a 1 kg”, “1 m²”, etc.;
- importe en dólares con vista inmediata de los centavos que se guardarán;
- pestañas o filtros por categoría;
- historial de precios ordenado por vigencia.

### 9.2 APUs

- filtros por biblioteca/proyecto, clasificación, estado y texto;
- tarjetas o filas con nombre, clasificación, unidad, versión y precio unitario completo;
- selección múltiple para copiar o exportar;
- editor separado en Equipo, Mano de obra, Materiales y Transporte;
- panel de cálculo con subtotales, indirectos, otros indirectos y precio ofertado;
- fórmulas renderizadas con KaTeX junto a los campos, sin sustituir etiquetas claras en español;
- estados vacíos y errores que indiquen la acción necesaria.

### 9.3 Presupuesto

- secciones ordenadas según las nueve clasificaciones;
- selector de APU limitado a versiones publicadas del proyecto y, opcionalmente, la biblioteca general;
- al seleccionar un APU, la unidad, descripción y precio se completan desde la versión publicada;
- resumen por capítulo, tipo de costo y categoría de recurso;
- trazabilidad desde la partida hasta el APU, componentes y precios usados.

La dirección visual conservará el lenguaje actual de Arquiplanet y añadirá una jerarquía inspirada en documentos técnicos de obra: encabezados de capítulo fuertes, tablas densas pero legibles, cifras alineadas y fórmulas en paneles discretos. La interfaz será adaptable a móvil, navegable por teclado y respetará reducción de movimiento.

## 10. Exportaciones

### 10.1 Presupuesto completo

La exportación existente añadirá clasificación, precio completo del APU, indirectos y procedencia. Mantendrá hojas de Resumen, Presupuesto, APUs, Recursos y Trazabilidad, con valores oficiales y fórmulas visibles o documentadas de manera auditable.

### 10.2 APUs seleccionados

Un nuevo endpoint exportará únicamente los APUs seleccionados. El archivo contendrá:

- índice de APUs con código, clasificación, alcance, versión, unidad y precio;
- detalle de componentes por categoría;
- recursos y precios congelados;
- fórmula y desglose de costo directo, indirectos, otros indirectos y precio total;
- procedencia de cada copia.

La exportación no modificará datos y quedará registrada en auditoría.

## 11. API y persistencia

Se añadirá una migración Alembic con:

- tabla `code_counters`;
- columnas de alcance, proyecto, origen y clasificación en `apus`;
- columnas `indirect_rate`, `other_indirect_cents` y `unit_price_cents` en `apu_versions`;
- columna `input_quantity` en `apu_components`;
- columna `classification` en `budget_sections`;
- índices para alcance, proyecto, clasificación y origen;
- restricciones de dominio y no negatividad.

Los endpoints de creación aceptarán código opcional. Se añadirán endpoints para listar orígenes copiables, copiar una selección, exportar APUs seleccionados y filtrar por proyecto/clasificación/alcance. Las respuestas seguirán enviando decimales como cadenas y dinero como enteros.

## 12. Validación y errores

- cantidad, rendimiento y tasa deben tener máximo seis decimales;
- importes, desperdicios e indirectos no pueden ser negativos;
- equipo y mano de obra requieren rendimiento positivo;
- materiales y transporte no multiplican rendimiento;
- una versión publicada es inmutable;
- una partida solo acepta una versión publicada;
- una copia exige proyecto destino y APU de origen publicado;
- una clasificación desconocida devuelve error de validación;
- conflictos de versión siguen usando bloqueo optimista y `row_version`;
- cualquier inconsistencia del Excel queda reportada, nunca silenciada.

## 13. Estrategia de pruebas

La implementación seguirá TDD. Las pruebas cubrirán:

- generación concurrente y secuencial de códigos;
- conversión exacta de dólares escritos a centavos;
- fórmulas de equipo, mano de obra, materiales y transporte;
- `ROUND_HALF_UP` en límites de medio centavo;
- desperdicio cero y distinto de cero;
- 15 % predeterminado y tasa personalizada;
- suma de subtotales, otros indirectos y precio total del APU;
- conservación de costos de versiones publicadas migradas;
- selección y copia de uno o varios APUs sin copiar los no seleccionados;
- independencia entre plantilla y copia;
- clasificación y filtros;
- vínculo presupuesto–versión publicada;
- conciliación del presupuesto importado contra el Excel;
- exportación de presupuesto y APUs seleccionados;
- componentes React, navegación por teclado y estados de error;
- recorrido E2E: recurso → precio → APU → publicación → copia → presupuesto → exportación.

## 14. Criterios de aceptación

La entrega se considera completa cuando:

1. el usuario puede registrar directamente un precio por kilogramo;
2. ningún formulario exige escribir un código;
3. todos los APUs muestran clasificación y precio unitario completo;
4. las fórmulas coinciden con la estructura válida del Excel y están probadas sin `float`;
5. el usuario puede seleccionar y copiar solo los APUs deseados;
6. una copia no cambia cuando cambia su origen;
7. el presupuesto de referencia contiene las nueve secciones y sus partidas vinculadas;
8. los totales importados se concilian o muestran una diferencia explícita y explicada;
9. se pueden exportar el presupuesto y una selección de APUs;
10. todas las pruebas backend, frontend, compilación y E2E pasan;
11. backend, PostgreSQL y frontend permanecen saludables en Docker.
